import concurrent.futures
import subprocess
import imagehash
import platform
import tempfile
import hashlib
import inspect
import ffmpeg
import shutil
import math
import json
import time
import os
import re

from concurrent.futures import ThreadPoolExecutor, as_completed
from services.universal_detector_service import UniversalDetector
from services.video_fingerprint import generate_video_fingerprints
from services.compare_hashes import compare_fingerprints
from services.db_connection import get_db_connection
from services.logging_service import PipelineLogger
from services.border_detector import BorderDetector
from services.gcs_service import GCSService
from typing import List, Dict, Tuple
from google.cloud import vision
from dotenv import load_dotenv
from datetime import datetime
from zoneinfo import ZoneInfo
from pathlib import Path


# VideoService class handles video inspection, resizing, and detection
class VideoService:
    LOG_FILE = "parallel_video_uploading_time.json"

    # Initializes the VideoService with a GCSService instance
    def __init__(self, gcs_service: GCSService, email_id: str = "unknown"):

        # Initialize GCS service
        self.gcs_service = gcs_service

        # Initialize UniversalDetector for detection tasks
        self.universal_detector = UniversalDetector()

        # Initialize BorderDetector separately for border detection
        self.border_detector = BorderDetector()

        # Initialize Google Vision client
        self.vision_client = vision.ImageAnnotatorClient()
        
        self.pipeline_logger = PipelineLogger()
        
        self.email_id = email_id
        
        # Automatically decorate all pipeline functions for error logging
        self._register_all_pipeline_functions()

        
    # Dynamically register pipeline functions for error logging
    def _register_all_pipeline_functions(self):
        """Automatically decorate all callable methods except private or special ones."""
        for name, func in inspect.getmembers(self, predicate=callable):
            if not name.startswith("_"):  # skip internal methods
                wrapped = self.pipeline_logger.log_pipeline_errors(self.email_id)(func)
                setattr(self, name, wrapped)

    
    # Inspects video and returns metadata without uploading
    def inspect(self, file_bytes: bytes, original_name: str) -> Tuple[str, Dict]:
        """
        Inspect video and return (temp_path, metadata).
        The video is not uploaded to storage at this stage.
        """
        
        try:
            safe_filename = original_name.replace(" ", "_")
            with tempfile.NamedTemporaryFile(delete=False, suffix=safe_filename) as temp_file:
                temp_file.write(file_bytes)
                temp_file_path = temp_file.name
        except Exception as e:
            raise e

        try:
            metadata = self.inspect_video(temp_file_path)

            if metadata["status"] != "Pass":
                return metadata

            return {
                **metadata,
                "status": "Pass",
            }

        except Exception as e:
            raise e


    # Inspects video and returns metadata, resizing if necessary
    def inspect_video(self, file_path: str):

        # Run ffprobe and extract metadata
        cmd = [
            # Ensure ffprobe is installed and in PATH
            "ffprobe",
            # Suppress unnecessary output
            "-v", "error",
            # Select the first video stream
            "-select_streams", "v:0",
            # Show specific entries
            "-show_entries",
            # Specify entries to show
            "format=duration,size:stream=width,height,avg_frame_rate",
            # Output format as JSON
            "-of", "json",
            # Input video file path
            file_path
        ]

        try:

            # use subprocess to run ffprobe command and get probe data
            result = subprocess.run(
                cmd, capture_output=True, text=True, check=True)
            probe_data = json.loads(result.stdout)

            # Extract metadata from probe data
            fmt = probe_data["format"]
            stream = probe_data["streams"][0]

            # Validate and extract metadata
            duration = float(fmt["duration"])
            size = int(fmt["size"])
            width = int(stream["width"])
            height = int(stream["height"])
            avg_frame_rate = stream["avg_frame_rate"]

            # Calculate frame rate
            if '/' in avg_frame_rate:
                num, den = map(float, avg_frame_rate.split('/'))
                frame_rate = num / den if den != 0 else 0
            else:
                frame_rate = float(avg_frame_rate)

            # Get the aspect ratio
            aspect_ratio = width / height

            # Supported (width, height) combinations
            supported_resolutions = [
                (1080, 1920),  # Full HD vertical
                (1440, 2560),  # QHD vertical
                (2160, 3840)   # 4K vertical
            ]

            # Check if audio issues exist
            audio_check = self.detect_audio_issues(file_path)

            # Check if the video meets the criteria
            is_pass = (
                10 <= duration <= 60 and
                size <= 200 * 1024 * 1024 and   # size should be less than or equal to 200MB max
                (width, height) in supported_resolutions and
                abs(aspect_ratio - (9 / 16)) < 0.01 and
                frame_rate >= 30 and audio_check["status"] == "Pass"
            )

            return {
                "audio": audio_check,
                "duration": math.floor(duration),
                "resolution": f"{width}x{height}",
                "frameRate": f"{frame_rate}",
                "aspectRatio": f"{aspect_ratio:.2f}",
                "sizeInMB": f"{(size / (1024 * 1024)):.2f}",
                "status": "Pass" if is_pass else "Fail",
            }

        except Exception as e:
            return {"error": str(e), "status": "Fail"}


    # Gets the true resolution of the video using ffmpeg
    def get_video_resolution(self, video_path: str):
        """Returns the true resolution (width, height) of the given video using ffmpeg."""
        try:
            cmd = [
                "ffprobe",
                "-v", "error",
                "-select_streams", "v:0",
                "-show_entries", "stream=width,height",
                "-of", "json",
                video_path,
            ]
            result = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)

            if result.returncode != 0:
                return None, result.stderr

            info = json.loads(result.stdout)
            width = info["streams"][0]["width"]
            height = info["streams"][0]["height"]

            return (width, height), None
        except Exception as e:
            return None, str(e)


    # Detects audio issues such as no audio or long silent segments
    def detect_audio_issues(self, video_path: str, silence_threshold="-40dB", silence_duration=3.0):
        """
        Detects if a video has no audio or contains long silent segments using FFmpeg.
        Returns only pass/fail with reason.
        """

        # Step 1: Check if audio stream exists
        probe_cmd = [
            "ffprobe", "-v", "error", "-select_streams", "a",
            "-show_entries", "stream=index", "-of", "json", video_path
        ]
        probe_result = subprocess.run(
            probe_cmd, capture_output=True, text=True, encoding="utf-8")
        probe_json = json.loads(probe_result.stdout or "{}")

        if "streams" not in probe_json or not probe_json["streams"]:
            return {
                "status": "Fail",
                "reason": "Video contains no audio track."
            }

        # Step 2: Use FFmpeg silencedetect to find silent segments
        silence_cmd = [
            "ffmpeg", "-i", video_path, "-af",
            f"silencedetect=noise={silence_threshold}:d={silence_duration}",
            "-f", "null", "-"
        ]
        silence_result = subprocess.run(
            silence_cmd, stderr=subprocess.PIPE, text=True, encoding="utf-8")

        # Parse FFmpeg output for silence detection
        if "silence_start" in silence_result.stderr:
            return {
                "status": "Fail",
                "reason": "Video contains long silent segments."
            }

        # Otherwise, passed
        return {
            "status": "Pass",
            "reason": "Video contains valid audio without long silent segments."
        }


    # Resizes the file size of the video to fit within 20MB
    def resize_video_size(self, input_path: str, output_path: str):

        target_size_mb = 20  # Target size in MB

        try:
            # Step 1: Get video duration in seconds
            probe = ffmpeg.probe(input_path)
            duration = float(probe['format']['duration'])

            # Step 2: Calculate target bitrate (in kilobits per second)
            # 1 MB = 8192 kilobits
            target_bitrate_kbps = (target_size_mb * 8192) / duration

            # Step 3: Prepare ffmpeg parameters
            # Cap maxrate and bufsize to help with bitrate control
            maxrate = f"{int(target_bitrate_kbps)}k"
            bufsize = f"{int(target_bitrate_kbps * 2)}k"
            video_bitrate = f"{int(target_bitrate_kbps)}k"

            # Step 4: Resize and encode
            (
                ffmpeg
                .input(input_path)
                .output(
                    output_path,
                    vf='scale=1080:1920',                # Resize to vertical format
                    vcodec='libx264',                    # H.264 for max compatibility
                    preset='fast',
                    video_bitrate=video_bitrate,
                    maxrate=maxrate,
                    bufsize=bufsize,
                    movflags='+faststart',
                    acodec='aac',                        # Ensure audio codec is supported
                    strict='experimental',
                    format='mov' if output_path.endswith(
                        '.mov') else 'mp4'  # Ensure .mov format plays
                )
                .overwrite_output()
                .run()
            )

        except ffmpeg.Error as e:
            print('FFmpeg error:', e.stderr.decode())
            raise
        except Exception as e:
            print('Unexpected error:', str(e))
            raise


    # Test detection speed for any of the detectors
    def test_detection_speed(self, video_path: str, original_name: str, file_bytes: bytes, upload_status: str) -> Dict:
        """Optimized detection pipeline (only border detection)"""
        
        # Start total processing timer
        start_total = time.time()
        
        # Extract frames with GPU acceleration
        frames = self.universal_detector.extract_frames(video_path)

        # Prepare detection_results as a dict, not a list
        detection_results = {
            "results": [
                {
                    "borders": None,
                    "duplicate_footage": [],
                    "keyword_restrictions": []
                }
            ]
        }

        # Run black border detection here, after collecting results
        black_border_process_start = time.time()
        
        # Initialize UniversalDetector (you can pass custom thresholds if needed)
        result = self.border_detector.detect_borders_with_rejection(frames,
                                                     part_size=1,
                                                     solidity_threshold=0.95,  # strict per-strip uniformity
                                                     max_thickness_ratio=0.10,
                                                     color_diff_thresh=140.0,
                                                     edge_strength_thresh=65.0,
                                                     min_thickness_pixels=1,
                                                     inner_sample_pixels=30)

        print("Black border detection result:", result)
        black_border_process_end = time.time()
        print(f"Black border detection processing time: {black_border_process_end - black_border_process_start:.2f} seconds")

        # Save into results
        detection_results["results"][0]["borders"] = result

        # End total processing timer
        end_total = time.time()
        m, s = divmod(end_total - start_total, 60)
        detection_results["total_processing_time"] = f"{int(m)}m {int(s)}s"
        
        return detection_results


    def format_time(self, seconds: float):
        """Format seconds to 'Xm Ys'"""
        m, s = divmod(seconds, 60)
        return f"{int(m)}m {int(s)}s"


    @staticmethod
    def record_step(processing_times, name, start, end):
        duration = end - start
        processing_times[name] = VideoService.format_time(duration)


    # Runs the full detection pipeline with parallel processing
    def run_detections(self, video_path: str, original_name: str, file_bytes: bytes, upload_status: str, email_id: str) -> dict:
        """Optimized detection pipeline with modular logging"""

        # Start total timer
        start_total = time.time()
        processing_times = {}

        # Step 1: Extract frames
        t0 = time.time()
        frames = self.universal_detector.extract_frames(video_path)
        self.record_step(processing_times, "frame_extraction", t0, time.time())

        # Step 2: Parallel detection
        t0 = time.time()
        detection_results = self.universal_detector.detect_all(frames)
        self.record_step(processing_times, "parallel_detection", t0, time.time())

        # Step 3: Duplicate footage detection
        t0 = time.time()
        duplicate_footage_detection_results = self.universal_detector.detect_duplicate_segments(frames)
        self.record_step(processing_times, "duplicate_footage_detection", t0, time.time())
        detection_results["results"][0]["duplicate_footage"] = duplicate_footage_detection_results

        # Step 4: Black border detection
        t0 = time.time()
        result = self.border_detector.detect_borders_with_rejection(
            frames,
            part_size=3,
            solidity_threshold=0.99,
            max_thickness_ratio=0.10,
            color_diff_thresh=140.0,
            edge_strength_thresh=65.0,
            min_thickness_pixels=1,
            inner_sample_pixels=30
        )
        self.record_step(processing_times, "black_border_detection", t0, time.time())
        detection_results["results"][0]["borders"] = result

        # Step 5: Keyword restriction detection
        t0 = time.time()
        keyword_restrictions = self.universal_detector.detect_restricted_keywords_from_video_with_gemini(video_path)
        self.record_step(processing_times, "keyword_restriction_detection", t0, time.time())
        detection_results["results"][0]["keyword_restrictions"] = keyword_restrictions
        
        # Total pipeline time
        total_end = time.time()
        total_duration = total_end - start_total
        processing_times["total_pipeline_time"] = self.format_time(total_duration)

        detection_results["total_processing_time"] = self.format_time(total_duration)

        # Step 6: Post-processing
        t0 = time.time()
        output = self._process_detection_results(detection_results, original_name, file_bytes, video_path, upload_status)
        self.record_step(processing_times, "post_processing", t0, time.time())

        # Log processing times
        log_url = self.save_processing_log(email_id, original_name, processing_times, os.environ.get('GCS_PROCESSING_LOGS_BUCKET_NAME'))
        if log_url:
            detection_results["log_url"] = log_url

        return output


    def demo_func(self):
        result = 10 / 0  # Example: this will raise ZeroDivisionError
        return result


    def demo_func2(self):
        result = [][2]  # Example: this will raise IndexError
        return result


    # Saves processing log to local JSON and uploads to GCS
    def save_processing_log(self, email_id: str, filename: str, processing_times: dict, bucket_name: str) -> str:
        """Create or update per-user processing log (with email) and upload to GCS"""

        safe_email = re.sub(r'[^a-zA-Z0-9._-]', '_', email_id)
        log_dir = os.path.join(os.getcwd(), "logs", safe_email)
        os.makedirs(log_dir, exist_ok=True)

        log_file = os.path.join(log_dir, "processing_time.json")

        # Prepare new log entry with email_id
        log_entry = {
            "email_id": email_id,
            "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "filename": filename,
            "processing_times": processing_times,
        }

        # Read or create JSON log
        if os.path.exists(log_file):
            with open(log_file, "r+", encoding="utf-8") as f:
                try:
                    data = json.load(f)
                    if not isinstance(data, dict):
                        data = {}
                except json.JSONDecodeError:
                    data = {}


                # Ensure user key exists
                if email_id not in data:
                    data[email_id] = []

                # Check if filename already exists for that user
                existing = next((x for x in data[email_id] if x.get("filename") == filename), None)
                if existing:
                    existing.update({
                        "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                        "processing_times": processing_times,
                    })
                else:
                    data[email_id].append({
                        "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                        "filename": filename,
                        "processing_times": processing_times,
                    })


                # Write updated data back to file
                f.seek(0)
                json.dump(data, f, indent=4, ensure_ascii=False)
                f.truncate()
        else:
            with open(log_file, "w", encoding="utf-8") as f:
                json.dump({email_id: [  # initialize dict with one email key
                    {
                        "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                        "filename": filename,
                        "processing_times": processing_times,
                    }
                ]}, f, indent=4, ensure_ascii=False)


        # ---- Upload to GCS ----
        try:
            gcs_service = GCSService(bucket_name=bucket_name)
            gcs_destination = f"logs/{safe_email}/processing_time.json"
            signed_url = gcs_service.upload_file(log_file, gcs_destination)
            print(f"✅ Uploaded log to GCS: {signed_url}")
            return signed_url
        except Exception as e:
            print(f"⚠️ GCS upload failed: {e}")
            return None 


    @staticmethod
    def save_serial_upload_log(email_id, filenames, total_time_seconds):
        """
        Save per-user serial upload processing time log:
        /logs/{safe_email}/serial_upload_processing_time.json
        """

        print(">>> save_serial_upload_log CALLED")

        try:
            # Convert email into safe folder name
            safe_email = re.sub(r'[^a-zA-Z0-9._-]', '_', email_id)

            # Build directories
            base_log_dir = os.path.join(os.getcwd(), "logs", safe_email)
            os.makedirs(base_log_dir, exist_ok=True)

            log_file_path = os.path.join(base_log_dir, "serial_upload_processing_time.json")

            print(f">>> Writing log file to: {log_file_path}")

            # Create file if not exists
            if not os.path.exists(log_file_path):
                print(">>> Log file not found. Creating new JSON.")
                with open(log_file_path, "w", encoding="utf-8") as f:
                    json.dump({}, f, indent=4)

            # Load JSON
            with open(log_file_path, "r", encoding="utf-8") as f:
                try:
                    data = json.load(f)
                    if not isinstance(data, dict):
                        data = {}
                except json.JSONDecodeError:
                    data = {}

            # Ensure user key exists
            if email_id not in data:
                data[email_id] = []

            # Format time (MM SS)
            minutes = int(total_time_seconds // 60)
            seconds = int(total_time_seconds % 60)
            formatted_time = f"{minutes}m {seconds}s"

            # Build log entry
            entry = {
                "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                "filenames": filenames,
                "overall_uploading_time": formatted_time
            }

            # Store log entry
            data[email_id].append(entry)

            # Save back to file
            with open(log_file_path, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=4, ensure_ascii=False)

            print(">>> ✔ Log entry written successfully!")
            
            # Upload to GCS
            try:
                gcs = GCSService(bucket_name=os.getenv('GCS_PROCESSING_LOGS_BUCKET_NAME'))
                dest = f"logs/{safe_email}/serial_video_uploading_time.json"
                signed_url = gcs.upload_file(log_file_path, dest)
                print(f"✅ Serial upload log saved to GCS: {signed_url}")
                return signed_url
            except Exception as e:
                print(f"⚠️ GCS upload failed: {e}")
                return None

        except Exception as e:
            import traceback
            print("❌ ERROR inside save_parallel_upload_log_2:")
            print(str(e))
            print(traceback.format_exc())
    
    
    @staticmethod
    def save_parallel_upload_log(email_id, filenames, total_time_seconds):
        """
        Save per-user parallel upload processing time log:
        /logs/{safe_email}/parallel_upload_processing_time.json
        """

        print(">>> save_parallel_upload_log CALLED")

        try:
            # Convert email into safe folder name
            safe_email = re.sub(r'[^a-zA-Z0-9._-]', '_', email_id)

            # Build directories
            base_log_dir = os.path.join(os.getcwd(), "logs", safe_email)
            os.makedirs(base_log_dir, exist_ok=True)

            log_file_path = os.path.join(base_log_dir, "parallel_upload_processing_time.json")

            print(f">>> Writing log file to: {log_file_path}")

            # Create file if not exists
            if not os.path.exists(log_file_path):
                print(">>> Log file not found. Creating new JSON.")
                with open(log_file_path, "w", encoding="utf-8") as f:
                    json.dump({}, f, indent=4)

            # Load JSON
            with open(log_file_path, "r", encoding="utf-8") as f:
                try:
                    data = json.load(f)
                    if not isinstance(data, dict):
                        data = {}
                except json.JSONDecodeError:
                    data = {}

            # Ensure user key exists
            if email_id not in data:
                data[email_id] = []

            # Format time (MM SS)
            minutes = int(total_time_seconds // 60)
            seconds = int(total_time_seconds % 60)
            formatted_time = f"{minutes}m {seconds}s"

            # Build log entry
            entry = {
                "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                "filenames": filenames,
                "overall_uploading_time": formatted_time
            }

            # Store log entry
            data[email_id].append(entry)

            # Save back to file
            with open(log_file_path, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=4, ensure_ascii=False)

            print(">>> ✔ Log entry written successfully!")
            
            # Upload to GCS
            try:
                gcs = GCSService(bucket_name=os.getenv('GCS_PROCESSING_LOGS_BUCKET_NAME'))
                dest = f"logs/{safe_email}/parallel_video_uploading_time.json"
                signed_url = gcs.upload_file(log_file_path, dest)
                print(f"✅ Parallel upload log saved to GCS: {signed_url}")
                return signed_url
            except Exception as e:
                print(f"⚠️ GCS upload failed: {e}")
                return None

        except Exception as e:
            import traceback
            print("❌ ERROR inside save_parallel_upload_log_2:")
            print(str(e))
            print(traceback.format_exc())
    
    
    # Processes detection results with parallel policy analysis
    def _process_detection_results(self, detection_results: List, original_name: str, file_bytes: bytes, temp_video_path: str, upload_status: str) -> Dict:
        """Process results with parallel policy analysis"""
        with concurrent.futures.ThreadPoolExecutor(
            max_workers=self.universal_detector.num_workers
        ) as executor:

            """Parallel policy analysis"""

            # Submit tasks for each detection type using the executor
            logo_future = executor.submit(
                self.universal_detector.analyze_logo_policy,
                self._extract_detections(detection_results, 'logos')
            )

            char_future = executor.submit(
                self.universal_detector.analyze_character_policy,
                self._extract_detections(detection_results, 'characters')
            )

            text_future = executor.submit(
                self.universal_detector.analyze_text_policy,
                self._extract_detections(detection_results, 'texts')
            )

            qr_future = executor.submit(
                self.universal_detector.analyze_qr_policy,
                self._extract_detections(detection_results, 'qr_codes')
            )

            mosaic_future = executor.submit(
                self.universal_detector.analyze_mosaic_policy,
                self._extract_detections(detection_results, 'mosaics_or_blurs')
            )

            parcel_future = executor.submit(
                self.universal_detector.analyze_parcel_policy,
                self._extract_detections(detection_results, 'parcel_labels')
            )

            # Parallel policy analysis for keyword restrictions is not needed as it only invovles detecting restricted keywords from the video using Gemini

            static_results = executor.submit(
                self.universal_detector.analyze_static_image_policy,
                self._extract_detections(detection_results, 'static_images')
            )

            watermark_future = executor.submit(
                self.universal_detector.analyze_watermark_policy,
                self._extract_detections(detection_results, 'watermarks')
            )

            minor_future = executor.submit(
                self.universal_detector.analyze_minor_policy,
                self._extract_detections(detection_results, 'minors_detected')
            )

            # Collect results
            logo_result = logo_future.result()
            char_result = char_future.result()
            text_result = text_future.result()
            qr_result = qr_future.result()
            mosaic_result = mosaic_future.result()
            parcel_result = parcel_future.result()
            static_result = static_results.result()
            watermark_result = watermark_future.result()
            minor_result = minor_future.result()

            # Upload only if no detections found
            no_detections = not any([
                logo_result["banned_logos_found"],
                char_result["banned_characters_found"],
                text_result["banned_text_found"],
                qr_result["detected_qr_codes"],
                mosaic_result["detected_mosaics"],
                parcel_result["detected_labels"],
                minor_result["detected_minors"],
                watermark_result["detected_watermarks"],
                static_result["detected_static_images"],
                detection_results["results"][0]["keyword_restrictions"],
                detection_results["results"][0]["duplicate_footage"],
                detection_results["results"][0].get("borders", {}).get("detected_borders", False)
            ])

            # print("No detections  condition:",
            #       "banned_logos_found", logo_result["banned_logos_found"],
            #       "banned_characters_found", char_result["banned_characters_found"],
            #       "banned_text_found", text_result["banned_text_found"],
            #       "detected_qr_codes", qr_result["detected_qr_codes"],
            #       "detected_mosaics", mosaic_result["detected_mosaics"],
            #       "detected_labels", parcel_result["detected_labels"],
            #       "detected_minors", minor_result["detected_minors"],
            #       "detected_watermarks", watermark_result["detected_watermarks"],
            #       "detected_static_images", static_result["detected_static_images"],
            #       "keyword_restrictions", detection_results["results"][0]["keyword_restrictions"],
            #       "duplicate_footage", detection_results["results"][0]["duplicate_footage"],
            #       "black_borders", detection_results["results"][0]["black_borders"]
            #       )

            total_detections = (
                len(logo_result["banned_logos_found"]) +
                len(char_result["banned_characters_found"]) +
                len(text_result["banned_text_found"]) +
                len(qr_result["detected_qr_codes"]) +
                len(mosaic_result["detected_mosaics"]) +
                len(parcel_result["detected_labels"]) +
                len(minor_result["detected_minors"]) +
                self.count_banned_watermarks(watermark_result["detected_watermarks"]) +
                len(static_result["detected_static_images"]) +
                len(detection_results["results"][0]["keyword_restrictions"]) +
                (1 if len(detection_results["results"][0]["duplicate_footage"]) > 0 else 0) +
                len(detection_results["results"][0].get("borders", {}).get("detected_borders", []))
            )

        

        return {
            "detected_logos": logo_result["detected_logos"],
            "detected_characters": char_result["detected_characters"],
            "detected_texts": text_result["detected_texts"],
            "detected_qr_codes": qr_result["detected_qr_codes"],
            "detected_mosaics": mosaic_result["detected_mosaics"],
            "detected_parcel_labels": parcel_result["detected_labels"],
            "detected_static_images": static_result["detected_static_images"],
            "policy_results": {
                "detections": False if no_detections else True,
                "total_detections": total_detections,
                "logos": logo_result,
                "characters": char_result,
                "texts": text_result,
                "qr_codes": qr_result,
                "mosaics_or_blurs": mosaic_result,
                "parcel_labels": parcel_result,
                "duplicate_footage": detection_results["results"][0]["duplicate_footage"],
                "minors_detected": minor_result,
                "watermarks": watermark_result,
                "static_images": static_result,
                "keyword_restrictions": detection_results["results"][0]["keyword_restrictions"],
                "borders": detection_results["results"][0].get("borders", {})
            },
            "processing_metadata": {
                "frames_processed": len(detection_results.get("results", [])),
                "frames_failed": detection_results.get("failed_frames", 0),
                "total_processing_time": detection_results.get("total_processing_time", "N/A"),
            }
        }


    # Helper to extract specific detection types from results
    def _extract_detections(self, results: Dict, detection_type: str) -> List[Dict]:

        items = []

        # Iterate through results and extract detections of the specified type
        for frame in results.get("results", []):
            if isinstance(frame.get("result"), dict):
                items.extend([
                    {
                        "source": frame.get("source", "unknown"),
                        "timestamp": frame.get("timestamp", "0s"),
                        "detection": item
                    }
                    for item in frame["result"].get(detection_type, [])
                ])
        return items


    # Hashes a byte buffer using SHA-256
    def hash_buffer(self, buffer: bytes) -> str:
        return hashlib.sha256(buffer).hexdigest()
    
    
    # Cleans up temporary frame files from the system's temp directory
    def cleanup_all_temp_files(self, temp_dir: str = None) -> dict:
        """
        More aggressive cleanup - removes all files in temp directory.
        WARNING: This will delete ALL temporary files, not just frame files.
        """
        try:
            target_dir = Path(temp_dir) if temp_dir else Path(tempfile.gettempdir())
            
            if not target_dir.exists():
                return {"status": "skipped", "reason": "Directory does not exist"}
            
            deleted_files = 0
            deleted_dirs = 0
            
            # Delete all files and directories in temp folder
            for item in target_dir.iterdir():
                try:
                    if item.is_file():
                        item.unlink()
                        deleted_files += 1
                    elif item.is_dir():
                        shutil.rmtree(item)
                        deleted_dirs += 1
                except (PermissionError, OSError) as e:
                    print(f"Warning: Could not delete {item}: {e}")
            
            return {
                "status": "success",
                "deleted_files": deleted_files,
                "deleted_dirs": deleted_dirs,
                "platform": platform.system()
            }
            
        except Exception as e:
            return {"status": "error", "error": str(e)}


    # Counts the number of watermarks from banned software
    def count_banned_watermarks(self, detected_watermarks: List[Dict]) -> int:
        """
        Count the number of watermarks that come from banned software.
        
        Args:
            detected_watermarks: List of watermark detection objects
            
        Returns:
            int: Number of watermarks from banned software
        """
        if not detected_watermarks:
            return 0
        
        banned_count = 0
        
        for watermark in detected_watermarks:
            # Check if the watermark has the expected structure
            if (watermark.get('detection') and 
                watermark['detection'].get('software')):
                
                software_name = watermark['detection']['software'].lower()
                
                # Check if this software is in the banned list (case-insensitive)
                if software_name in [banned.lower() for banned in self.universal_detector.banned_softwares]:
                    banned_count += 1
        
        return banned_count


    # Inserts video metadata into the MySQL database
    def insert_video_metadata(self, seller_id, video_hash, path, status, inspector_id):
        conn = get_db_connection()
        cursor = conn.cursor()

        # ✅ Step 1: Check if the video_hash already exists
        check_query = """
            SELECT id FROM inspected_videos
            WHERE video_hash = %s AND seller_id = %s
            LIMIT 1
        """
        cursor.execute(check_query, (video_hash, seller_id))
        result = cursor.fetchone()

        if result:
            # Duplicate found → return existing video_id
            existing_video_id = result[0]
            conn.close()
            return existing_video_id

        # ✅ Step 2: Insert new metadata if not duplicate
        insert_query = """
            INSERT INTO inspected_videos (seller_id, video_hash, video_bucket_path, status, inspector_id, created_at)
            VALUES (%s, %s, %s, %s, %s, %s)
        """
        cursor.execute(insert_query, (seller_id, video_hash, path, status, inspector_id, datetime.now()))
        conn.commit()

        new_video_id = cursor.lastrowid
        conn.close()

        return new_video_id


    # Updates video metadata in the MySQL database
    def update_video_metadata(self, video_id, path=None, status=None):
        conn = get_db_connection()
        cursor = conn.cursor()

        fields = []
        values = []

        if path is not None:
            fields.append("video_bucket_path = %s")
            values.append(path)
        if status is not None:
            fields.append("status = %s")
            values.append(status)

        if not fields:
            conn.close()
            return False  # nothing to update

        query = f"""
        UPDATE inspected_videos
        SET {', '.join(fields)}
        WHERE id = %s
        """
        values.append(video_id)

        cursor.execute(query, tuple(values))
        conn.commit()
        conn.close()
        return True


    # Inserts video frame fingerprints into the MySQL database
    def insert_video_fingerprints(self, video_id, frame_hashes):
        conn = get_db_connection()
        cursor = conn.cursor()
        query = """
        INSERT INTO video_frame_fingerprints (video_id, frame_hash, frame_timestamp)
        VALUES (%s, %s, %s)
        """
        cursor.executemany(query, [(video_id, h, t) for t, h in frame_hashes])
        conn.commit()
        conn.close()


    # Fetches previous video frame hashes for a seller within a time window
    def fetch_previous_hashes(self, seller_id, days=30, limit_videos=None):
        """
        Fetch previous frame hashes for a seller.

        Returns:
            (all_hashes_dict, video_dates, video_hashes)
            where:
            - all_hashes_dict: {video_id: [frame_hash1, frame_hash2, ...]}
            - video_dates: {video_id: created_at}
            - video_hashes: {video_id: video_hash_string}
        """
        conn = get_db_connection()
        cursor = conn.cursor()

        if limit_videos is not None:
            print("Fetching hashes from the most recent", limit_videos, "videos")
            query = """
            SELECT T1.id AS video_id, T1.created_at, T1.video_hash, T2.frame_hash
            FROM inspected_videos AS T1
            JOIN video_frame_fingerprints AS T2 ON T1.id = T2.video_id
            WHERE T1.seller_id = %s
            ORDER BY T1.created_at DESC
            LIMIT %s
            """
            cursor.execute(query, (seller_id, limit_videos))
        else:
            print("Fetching hashes from the past", days, "days")
            query = """
            SELECT T1.id AS video_id, T1.created_at, T1.video_hash, T2.frame_hash
            FROM inspected_videos AS T1
            JOIN video_frame_fingerprints AS T2 ON T1.id = T2.video_id
            WHERE T1.seller_id = %s AND T1.created_at >= (NOW() - INTERVAL %s DAY)
            """
            cursor.execute(query, (seller_id, days))

        rows = cursor.fetchall()
        conn.close()

        all_hashes_dict = {}
        video_dates = {}
        video_hashes = {}

        for video_id, created_at, video_hash, frame_hash in rows:
            if video_id not in all_hashes_dict:
                all_hashes_dict[video_id] = []
                video_dates[video_id] = created_at
                video_hashes[video_id] = video_hash  # ⬅️ NEW

            all_hashes_dict[video_id].append(frame_hash)

        return all_hashes_dict, video_dates, video_hashes


    # Main method to inspect video for duplicates
    def check_duplicate_video(self, content, seller_id, check_days=30, limit_videos=None):
        
        with tempfile.NamedTemporaryFile(delete=False, suffix=".mp4") as tmp:
            tmp.write(content)
            tmp.flush()
            video_path = tmp.name
            
        print("Extracting new fingerprints...")
        new_hashes = generate_video_fingerprints(video_path)
        
        with open(video_path, "rb") as f:
            file_bytes = f.read()
            file_hash = self.hash_buffer(file_bytes)

        FRAMES_DIR = "video_frames"
        # Ensure the folder exists
        os.makedirs(FRAMES_DIR, exist_ok=True)

        uploaded_video_frames = self.universal_detector.extract_frames(video_path)

        # delete previous frames in FRAMES_DIR
        for filename in os.listdir(FRAMES_DIR):
            file_path = os.path.join(FRAMES_DIR, filename)
            try:
                if os.path.isfile(file_path) or os.path.islink(file_path):
                    os.unlink(file_path)
                elif os.path.isdir(file_path):
                    shutil.rmtree(file_path)
            except Exception as e:
                print(f'Failed to delete {file_path}. Reason: {e}')
        
        # For each extracted frame
        for frame_path in uploaded_video_frames:
            dest_path = os.path.join(FRAMES_DIR, os.path.basename(frame_path))
            shutil.copy(frame_path, dest_path)
            

        print("Fetching previous fingerprints from DB...")
        old_hashes, video_dates, video_hashes = self.fetch_previous_hashes(seller_id, days=check_days, limit_videos=limit_videos)

        print("old_hashes:", old_hashes)
        print("new_hashes:", new_hashes)


        print("Comparing fingerprints...")
        is_duplicate, match_ratio, matched_pairs = compare_fingerprints(
            seller_id,
            [h for _, h in new_hashes],
            old_hashes,
            similarity_threshold=0.65,
            video_hashes=video_hashes
        )

        print("Match ratio:", match_ratio)

        duplicate = is_duplicate and match_ratio > 0.65
        status = "failed" if duplicate else "passed"
        print(f"Duplicate detected: {duplicate} (status: {status})")

        if duplicate:
            # Handle both string or datetime
            dates = [
                d if isinstance(d, datetime) else datetime.fromisoformat(str(d))
                for d in video_dates.values()
            ]

            # pick the date of the most recent old video
            recent_date = max(dates)
            
            # convert from UTC to Korean time
            recent_date_kst = recent_date.astimezone(ZoneInfo("Asia/Seoul"))
            formatted_date = recent_date_kst.strftime("%Y-%m-%d %H:%M:%S")

            description = f"The video is a duplicate and {self.normalize_similarity(match_ratio):.2f}% of frames matched a video uploaded on {self.format_friendly_date(formatted_date)} (KST)."
        else:
            description = f"This looks like a freshly uploaded video."


        return {
            "status": status,
            "description": description,
            "hash_count": len(new_hashes),
            "new_hashes": new_hashes,
            "matched_pairs": matched_pairs,
        }
    
    
    # Uploads video to GCS and stores metadata + fingerprints if passed
    def upload_and_store_video(
        self,
        local_path,
        seller_id,
        inspector_id,
        status,
        new_hashes=None,
        progress_callback=None,
        original_filename=None
    ):
        """
        Uploads original + resized video (if >20MB) to Google Cloud Storage,
        extracts and uploads frames, stores metadata and fingerprints if status=='passed',
        and returns upload info with frame URLs. Prevents duplicate uploads based on file hash.
        """
        try:
            total_steps = 10
            current_step = 1

            def log_progress(message):
                nonlocal current_step
                percent = round((current_step / total_steps) * 100)
                file_name = original_filename
                print(f"[{percent}%] Step {current_step}/{total_steps}: {message}")
                if progress_callback:
                    progress_callback(file_name, percent, message)
                current_step += 1

            # Step 1: Read video bytes and calculate hash
            log_progress("Reading video bytes and calculating hash...")
            with open(local_path, "rb") as f:
                file_bytes = f.read()
        
            original_size_mb = round(len(file_bytes) / 1_000_000, 2)
            file_hash = self.hash_buffer(file_bytes)
            
            print("File Hash: ", file_hash)
            
            # Step 2: Insert metadata first to get video_id
            log_progress("Inserting temporary video metadata...")
            video_id = self.insert_video_metadata(
                seller_id=seller_id,
                video_hash=file_hash,
                path=None,   # You can update later
                status=status,
                inspector_id=inspector_id
            )
            print(f"→ Created temporary record for video_id={video_id}")

            # Step 3: Check for duplicates in GCS
            log_progress("Checking for duplicate uploads in GCS...")
            folder_path = f"{seller_id}/{video_id}/{file_hash}"

            # list all blobs under this hash folder
            existing_files = self.gcs_service.list_all_files(prefix=folder_path)

            if existing_files:
                print(f"⚠️ Duplicate detected for hash: {file_hash}")
                return {
                    "status": "duplicate",
                    "hash": file_hash,
                    "message": f"This video has already been uploaded previously."
                }

            # Step 4: Generate GCS destination paths
            log_progress("Generating GCS destination paths...")
            if original_filename:
                base_name, ext = os.path.splitext(original_filename)
            else:
                base_name, ext = os.path.splitext(os.path.basename(local_path))
            ext = ext.lower() or ".mp4"

            original_dest = f"{folder_path}/{base_name}_original{ext}"
            resized_dest = f"{folder_path}/{base_name}_resized{ext}"

            # Step 5: Upload the original video
            log_progress("Uploading original video to GCS...")
            original_url = self.gcs_service.upload_file(local_path, original_dest)
            print(f"    → Uploaded original video to: {original_url}")

            # Step 6: Update metadata with final URL and status
            log_progress("Updating video metadata...")
            self.update_video_metadata(video_id, original_url.split('?')[0], status=status)


            # Step 7: Conditionally resize and upload
            if original_size_mb > 20:
                log_progress("Video size >20MB, resizing before upload...")
                import uuid
                resized_path = os.path.join(
                    tempfile.gettempdir(),
                    f"resized-{uuid.uuid4().hex}.mp4"
)
                self.resize_video_size(local_path, resized_path)
                print("    → Video resized successfully.")
                resized_url = self.gcs_service.upload_file(resized_path, resized_dest)
                print(f"    → Uploaded resized video to: {resized_url}")
                os.remove(resized_path)
            else:
                log_progress("Video under 20MB, skipping resize.")
                resized_url = "Original under 20MB, no resize needed."

            # Step 8: Extract and upload frames
            log_progress("Extracting frames from video...")
            frame_paths = self.universal_detector.extract_frames(local_path)
            print(f"    → Extracted {len(frame_paths)} frames.")

            frame_urls = []
            if video_id:  # only upload frames if metadata is stored
                frames_folder_path = f"{folder_path}/frames"
                log_progress("Uploading frames to GCS...")
                for frame_path in frame_paths:
                    frame_filename = os.path.basename(frame_path)
                    gcs_frame_path = f"{frames_folder_path}/{frame_filename}"
                    frame_url = self.gcs_service.upload_file(frame_path, gcs_frame_path)
                    frame_urls.append(frame_url)
                print(f"    → Uploaded {len(frame_urls)} frames to: {frames_folder_path}")
            else:
                print("→ Skipping frame upload since video metadata was not stored.")

            # Step 9: Store fingerprints if provided
            if video_id and new_hashes:
                log_progress(f"Storing {len(new_hashes)} video fingerprints...")
                self.insert_video_fingerprints(video_id, new_hashes)
                print("→ Fingerprints stored successfully.")

            # Step 10: Finalize response
            log_progress("Finalizing upload response...")
            result = {
                "status": "success",
                "video_id": video_id,
                "upload_info": {
                    "originalUrl": original_url,
                    "resizedUrl": resized_url,
                    "hash": file_hash,
                    "originalSizeMB": original_size_mb,
                    "frames": frame_urls,
                },
                "message": "Uploaded and metadata stored successfully" if status == "passed"
                        else "Uploaded successfully (metadata not stored)"
            }
            log_progress("Upload Completed")
            print("[100%] ✅ All steps completed successfully.")
            return result

        except Exception as e:
            print(f"[ERROR] ❌ {str(e)}")
            raise Exception(f"Failed to upload/store video: {str(e)}")


    # Uploads multiple videos in parallel using ThreadPoolExecutor
    def upload_multiple_videos_parallel(
        self, videos, max_workers=None, progress_callback=None, seller_id=None, inspector_id=None, status=None, new_hashes=None, original_filenames=None
    ):
        """
        Upload many videos simultaneously.
        
        Args:
            videos = [
                {
                    "local_path": "...",
                    "seller_id": "...",
                    "inspector_id": "...",
                    "status": "...",
                    "new_hashes": [...],
                    "original_filename": "file1.mp4",
                    "progress_callback": lambda percent, msg: ...
                },
                ...
            ]
            max_workers = number of simultaneous uploads.

        Returns:
            list of results in the same order as input
        """
        
        if max_workers is None:
            import multiprocessing
            max_workers = multiprocessing.cpu_count() * 2  
        results = [None] * len(videos)

        with ThreadPoolExecutor(max_workers=max_workers) as executor:
            future_map = {}

            for i, video in enumerate(videos):
                filename = original_filenames[i]
                fut = executor.submit(
                    self.upload_and_store_video,
                    local_path=video,
                    seller_id=seller_id,
                    inspector_id=inspector_id,
                    status=status,
                    new_hashes=new_hashes,
                    progress_callback=progress_callback,
                    original_filename=filename
                )
                future_map[fut] = i

            # Collect results
            for fut in as_completed(future_map):
                idx = future_map[fut]
                try:
                    results[idx] = fut.result()
                except Exception as e:
                    results[idx] = {"status": "error", "error": str(e)}

        return results

    
    # Normalizes similarity score to a 0-100 scale with clamping
    @staticmethod
    def normalize_similarity(match_ratio, min_base=0.65, max_base=1.0):
            """
            Linearly map match_ratio ∈ [min_base, max_base] → [0, 100].
            Values below min_base become 0, above max_base become 100.
            """
            normalized = (match_ratio - min_base) / (max_base - min_base)
            normalized = max(0.0, min(1.0, normalized))  # Clamp to [0,1]
            return normalized * 100
        
        
    # Formats a date into a user-friendly string
    def format_friendly_date(self, date_value):
        """Convert a datetime or string into a user-friendly format."""
        try:
            # If it's a string, parse it
            if isinstance(date_value, str):
                try:
                    dt = datetime.fromisoformat(date_value)
                except ValueError:
                    # Fallback for MySQL DATETIME format
                    dt = datetime.strptime(date_value, "%Y-%m-%d %H:%M:%S")
            else:
                dt = date_value

            # Format to user-friendly style
            return dt.strftime("%b %d, %Y at %I:%M %p")  # e.g. "Oct 31, 2025 at 04:26 PM"

        except Exception as e:
            print(f"⚠️ Date formatting failed: {e}")
            return str(date_value)