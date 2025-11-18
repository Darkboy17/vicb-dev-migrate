import google.generativeai as genai
import concurrent.futures
import multiprocessing
import numpy as np
import tempfile
import webcolors
import ffmpeg
import json
import time
import cv2
import re
import os
import io

from concurrent.futures import ProcessPoolExecutor, as_completed
from services.settings_service import SettingsService
from services.border_detector import BorderDetector
from matplotlib import colors as mcolors
from collections import Counter
from google.cloud import vision
from colorsys import rgb_to_hls
from dotenv import load_dotenv
from typing import List, Dict
from functools import partial
from PIL import Image


# Load environment variables from .env file
load_dotenv()


# A class that detects various elements in video frames using both Google Gemini and Vision APIs.
class UniversalDetector:


    # Initializes the detector with necessary clients and configurations.
    def __init__(self):

        # Initialize Google Gemini and Vision API clients
        self.vision_client = vision.ImageAnnotatorClient()
        genai.configure(api_key=os.getenv("GEMINI_API_KEY"))
        self.model = genai.GenerativeModel("gemini-2.5-flash")
        
        self.border_detector = BorderDetector()
        
        # Initialize settings service to fetch banned brands and softwares
        self.settings_service = SettingsService()

        # Set the number of workers for parallel processing
        self.num_workers = max(1, multiprocessing.cpu_count())

        # Print the number of processors used for parallel processing
        print("Processors used:", self.num_workers)

        # Define the coverage threshold for text detection
        # e.g., 15% text coverage triggers fail
        self.coverage_threshold = 0.15

        # Define a mapping of characters to their brands
        self.banned_characters = {
            "mickey mouse": "Disney",
            "minnie mouse": "Disney",
            "donald duck": "Disney",
            "goofy": "Disney",
            "elsa": "Disney",
            "anna": "Disney",
            "olaf": "Disney",
            "buzz lightyear": "Disney",
            "woody": "Disney",
            "lightning mcqueen": "Disney",
            "cinnamoroll": "Sanrio",
            "kuromi": "Sanrio",
            "pompompurin": "Sanrio",
            "hangyodon": "Sanrio",
            "hello kitty": "Sanrio",
            "pochacco": "Sanrio",
            "chococat": "Sanrio",
            "Badtz-Maru": "Sanrio",
            "Minna no Tabo": "Sanrio",
            "gudetama": "Sanrio",
            "my melody": "Sanrio",
            "pochacco": "Sanrio",
            "keroppi": "Sanrio",
            "doraemon": "Shogakukan",
            "pikachu": "Pokemon",
            "ash ketchum": "Pokemon",
            "naruto": "Shonen Jump",
            "luffy": "One Piece",
            "spongebob": "Nickelodeon",
        }

        # List of banned brands (Initial fetch)
        self.banned_brands = self.fetch_banned_brands()
        
         # Register for real-time updates
        self.settings_service.add_brands_listener(self._on_brands_updated)
        self.settings_service.start_realtime_updates()
        
        # List of banned editing softwares
        self.banned_softwares = self.fetch_banned_softwares()
        
        # Register for real-time updates if needed
        self.settings_service.add_softwares_listener(self._on_softwares_updated)
        self.settings_service.start_realtime_updates()


    # Callback when banned brands are updated
    def _on_brands_updated(self, new_brands: List[str]):
        """Callback when banned brands are updated"""
        print(f"Banned brands updated: {new_brands}")
        self.banned_brands = new_brands
      
      
    # Callback when banned softwares are updated
    def _on_softwares_updated(self, new_softwares: List[str]):
        """Callback when banned softwares are updated"""
        print(f"Banned softwares updated: {new_softwares}")
        self.banned_softwares = new_softwares
        
        
    # Cleanup when the detector is destroyed  
    def __del__(self):
        """Cleanup when detector is destroyed"""
        self.settings_service.remove_brands_listener(self._on_brands_updated)
        self.settings_service.stop_realtime_updates()
        
        
    # Fetch the list of banned brands from firebase
    def fetch_banned_brands(self) -> List[str]:
        return self.settings_service.get_banned_brands()


    # Fetch the list of banned editing softwares from firebase
    def fetch_banned_softwares(self) -> List[str]:
        return self.settings_service.get_banned_softwares()


    # Extract frames from the video at a rate of 1 frame per second.
    @staticmethod
    def extract_frames(video_path: str) -> List[str]:
        """Extract frames from a video file at a rate of 1 frame per second."""

        # Create a temporary directory to store extracted frames
        output_dir = tempfile.mkdtemp()

        try:
            # Use FFmpeg to extract frames at 1 frame per second
            (
                ffmpeg
                .input(video_path)                  # input video file
                # extract 1 frame per second
                .filter('fps', fps=1)
                .output(
                    f'{output_dir}/frame_%04d.jpg',  # output pattern
                    vframes=100,                    # optional: limit total frames
                    format='image2',                # force image format
                    # best tradeoff between speed and accuracy
                    **{'q:v': '4'}
                )
                .global_args('-loglevel', 'error')  # suppress FFmpeg logs
                .run(overwrite_output=True)         # overwrite existing files
            )
        # Handle FFmpeg errors
        except ffmpeg.Error as e:
            print(
                f"[ERROR] FFmpeg stderr:\n{e.stderr.decode() if e.stderr else e}")
            raise RuntimeError("FFmpeg frame extraction failed")

        # Validate that files are real JPEGs
        valid_frames = []
        for f in sorted(os.listdir(output_dir)):
            if f.endswith('.jpg'):
                path = os.path.join(output_dir, f)
                try:
                    with Image.open(path) as img:
                        img.load()
                    valid_frames.append(path)
                except Exception as e:
                    print(f"[INVALID IMAGE] {path}: {e}")
                    os.remove(path)

        # If no valid frames were extracted, raise an error
        if not valid_frames:
            raise RuntimeError("All extracted frames are invalid")

        return valid_frames


    # Extract audio from the video file as WAV bytes.
    def extract_audio_from_video(self, video_path: str, sample_rate: int = 16000) -> str:
        """
        Extract audio from a video file using ffmpeg-python.
        Returns the path to a temporary WAV file.
        """
        tmp_audio = tempfile.NamedTemporaryFile(suffix=".wav", delete=False)
        tmp_audio.close()  # let ffmpeg write to it

        try:
            (
                ffmpeg
                .input(video_path)
                .output(
                    tmp_audio.name,
                    format="wav",         # ensure wav output
                    acodec="pcm_s16le",   # uncompressed PCM
                    ar=sample_rate,       # sample rate
                    ac=1                  # mono
                )
                .global_args("-loglevel", "error")  # keep logs clean
                .run(overwrite_output=True)
            )
        except ffmpeg.Error as e:
            print(f"[WARN] Failed to extract audio from {video_path}: {e.stderr.decode() if e.stderr else e}")
            return None

        return tmp_audio.name


    # Enhance the image using FFmpeg to upscale and sharpen it.
    def enhance_image_with_ffmpeg(self, input_path: str) -> str:

        # replace the file extension to create an enhanced output path
        enhanced_path = input_path.replace(".jpg", "_enhanced.jpg")

        # Use FFmpeg to enhance the image: upscale and sharpen
        (
            ffmpeg
            .input(input_path)                  # input image file
            .filter("scale", "iw*2", "ih*2")    # 2x resolution
            .filter("unsharp", 5, 5, 1.0)       # basic sharpening
            .filter("hqdn3d")                   # optional denoising
            .output(enhanced_path)              # output enhanced image
            .overwrite_output()                 # overwrite existing files
            .run(quiet=True)                    # suppress FFmpeg logs
        )

        return enhanced_path


    # Detect all elements in the provided frames using multi-core processing.
    def detect_all(self, frame_paths: List[str]) -> Dict[str, List[Dict]]:
        """Process frames in parallel with multi-core support"""

        # Detect video type based on motion analysis which will be used to decide if static image detection prompt is needed
        video_type = self.detect_video_type(frame_paths)
        
        print("Video type detected:", video_type)

        # Process frames in parallel batches
        with concurrent.futures.ThreadPoolExecutor(max_workers=self.num_workers) as executor:

            # Calculate batch size based on number of workers
            futures = []
            batch_size = max(1, len(frame_paths) // self.num_workers)

            # Submit batches of frames for processing
            for i in range(0, len(frame_paths), batch_size):
                batch = frame_paths[i:i + batch_size]
                futures.append(executor.submit(
                    self._process_frame_batch,  # the method to process each batch
                    batch,                      # the current batch of frames
                    # start index for this batch (used for logging or tracking purposes
                    i,
                    video_type
                ))

            # Collect results as they complete
            results = []
            for future in concurrent.futures.as_completed(futures):
                try:
                    results.extend(future.result())
                except Exception as e:
                    print(f"Error processing batch: {str(e)}")

        return {
            "results": results,
            "frames_processed": len(results),
            "frames_failed": len(frame_paths) - len(results)
        }


    # Process a batch of frames, detecting elements using Gemini and Vision APIs.
    def _process_frame_batch(self, frame_paths: List[str], start_idx: int, video_type: str) -> List[Dict]:
        """Process a batch of frames with optimized API calls"""
        batch_results = []

        for idx, frame_path in enumerate(frame_paths, start=start_idx):
            try:
                # First try with Gemini
                gemini_result = self.detect_all_with_gemini([frame_path], idx, video_type)


                # If Gemini returns empty or missing results, fallback to Vision API
                if self._needs_vision_fallback(gemini_result['result']):
                    vision_result = self.detect_with_vision([frame_path], idx)
                    batch_results.append(vision_result)
                else:
                    batch_results.append(gemini_result)

            except Exception as e:
                print(f"Error processing frame {idx}: {str(e)}")

        return batch_results


    # Detect all elements in the provided frames using Google Gemini.
    def detect_all_with_gemini(self, frame_paths: List[str], idx: int, video_type: str) -> Dict:

        # Start processing timer for this batch
        start_time = time.time()

        # Prepare the prompt for Gemini
        prompt_1 = """
        You are an expert visual content analyst. I will send you an image, and you must respond in **valid raw JSON only** — no markdown, no explanation, no commentary.
        """
        
        prompt_2 = """
        Your task is to analyze the image and return a single JSON object with the following fields:
        - `characters`: Fictional or well-known characters
        - `logos`: Branded logos
        - `texts`: Visible text and brand mentions
        - `qr_codes`: QR codes present in the image
        - `mosaics_or_blurs`: Mosaic/blurred/masked regions (like censorship)
        - `parcel_labels`: Parcel or shipping labels
        - `watermarks`: Editing software watermarks (e.g., CapCut, Vrew)
        - `keyword_restriction`: Restricted keywords found in subtitles or voice-over in the video
        """

        prompt_3 = """
        Here are detailed instructions for each category:

        1. **Characters**
        Identify any fictional, animated, or celebrity characters from popular:
        - Movies
        - Cartoons
        - Anime
        - TV shows
        - Video games

        If found, return:
        "characters": [
        {
            "character": "Character Name",
            "brand": "Brand Name",
            "description": {
                "en": "Where and how the character appears in the image",
                "ko": "translation of the english description found in the key 'en' "
            }
        }
        ]

        If no characters are recognized, return:
        "characters": []

        2. **Logos**
        Identify logos in the frame and cross-check with the following banned brands:
        {self.banned_brands}

        If found in the list, return:
        "logos": [
        {
            "brand": "Brand Name",
            "description": {
                "en": "Where the logo is seen and any context",
                "ko": "translation of the english description found in the key 'en' "
            }
        }
        ]

        If none are found, return:
        "logos": []

        3. Texts
        Extract any clearly visible or stylized text from the video, such as:
        - Subtitles
        - Posters, packaging, or labels
        - On-screen UI or objects

        Analyze the extracted text and identify any brand names or abbreviations that may appear.

        Then:
        - Check if any mentioned brands match entries in the banned brand list {self.banned_brands}.
        - If a banned brand is found, return a description of where or how that brand name appears in the scene in the following format:
        {
            "texts": {
                "text": "The visible extracted text from the video",
                },
                "brand_mentions": ["Brand1", "Brand2"],
                "description": {
                    "en": "A brief explanation of the detected brand_mentions (e.g., 'Brand name XYZ is printed on a t-shirt worn by a person in the center of the frame.')",
                    "ko": "Korean translation of the English description"
                }
            }
        }

        If no text is detected, return:
        {
            "texts": {
                "text": "",
                "description": "",
                "brand_mentions": []
            }
        }

        4. **QR Codes**
        - Detect only QR codes in the image.
        - QR codes are typically square-shaped with small black-and-white pixel patterns.
        - They may appear on packaging, shipping labels, posters, documents, or product surfaces.

        If found, return:
        "qr_codes": [
        {
            "description": {
                "en": "QR code detected on product box near bottom right",
                "ko": "translation of the english description found in the key 'en' "
            }
            
        }
        ]

        If none are found:
        "qr_codes": []

        5. **Mosaics or Blurred/Masked Regions**
        Detect any obvious visual obfuscation:
        - Censored faces
        - Blurred or pixelated text
        - Masked license plates or areas

        If found, return:
        "mosaics_or_blurs": [
        {
            "description": {
                "en": "Face blurred in top-left corner",
                "ko": "translation of the english description found in the key 'en' "
            }
        }
        ]

        If none are found:
        "mosaics_or_blurs": []

        6. **Parcel or Shipping Labels**
        Detect only shipping or delivery labels and QR codes.

        - Ignore standard retail barcodes (e.g., UPC, EAN, or product barcodes on packaging). Do not capture them under any circumstance.

        - Parcel/shipping labels are usually white stickers or rectangles on cardboard boxes, envelopes, or packages, containing printed black text, QR codes, tracking numbers, or addresses.

        - They may be rectangular, square, or circular, but they typically have a clear printed design with courier/shipping information.

        - QR codes can appear on the label itself or separately but should always be captured.

        If found, return:
        "parcel_labels": [
            {
                "description": {
                    "en": "Shipping label with QR code on cardboard box at center",
                    "ko": "translation of the english description found in the key 'en'"
                }
            }
        ]
        

        If none are found:
        "parcel_labels": []

        7. **Watermarks**
        Detect watermarks from editing software and cross-check with the {self.banned_software} list.

        Watermarks are typically small semi-transparent or opaque text/logos placed at corners or edges of the video.

        Common examples include:

        "Made with CapCut" (often bottom right/left)
        "Vrew" logo or text watermark (top right or bottom right)
        "Filmora" watermark
        "KineMaster" watermark
        "InShot" watermark
        "Adobe Premiere" watermark
        "Final Cut Pro" watermark
        "DaVinci Resolve" watermark
        "Made with CapCut" (often bottom right/left)
        "Vrew" logo or text watermark (top right or bottom right)
        "Filmora" watermark
        "KineMaster" watermark
        "InShot" watermark
        "Adobe Premiere" watermark
        "Final Cut Pro" watermark
        "DaVinci Resolve" watermark

        They may be white, gray, or brand-colored text/logos.

        **Detection Logic:**
        - First, detect any watermarks in the video
        - Cross-check detected watermarks against the {self.banned_software} list
        - Only return watermarks that match entries in the {self.banned_software} list
        - If a detected watermark is NOT in {self.banned_software} list, ignore it
        - If no watermarks found OR no matches with {self.banned_software}, return empty array

        **If banned watermark found, return:**
        "watermarks": [
            {
                "software": "Software Name",
                "description": {
                    "en": "description of where/how the watermark appears in the image",
                    "ko": "translation of the english description found in the key 'en'"
                }
            }
        ]

        **If no banned watermarks found:**
        "watermarks": []

        **Note:** The detection must only fail if watermarks from banned software are detected. Watermarks from non-banned software should be ignored.
        """

        static_image_prompt = """
        8. **Static Image Content**
        Detect static poster-like or non-moving stills such as:

        - Posters

        - Cartoon comic strips

        - Portrait-like stills

        - Any artwork or static frame lasting 2-5 seconds
        
        If static, return:
        "static_images": [
            {
                "type": "Poster / Comic Strip / Portrait / Artwork / Other",
                "description": {
                "en": "Description of the static image (poster, still, or artwork) and where it appears",
                "ko": "translation of the english description found in the key 'en'"
                }
            }
        ]

        
        If no static image is detected, return:
        "static_images": []
        """
        
        # Adjust prompt based on video type for static image detection in videos
        if video_type.get("type") == "static":
            output_prompt = """

                Return all six fields combined as a single JSON object in this structure:
                {
                    "characters": [...],
                    "logos": [...],
                    "texts": {...},
                    "qr_codes": [...],
                    "mosaics_or_blurs": [...],
                    "parcel_labels": [...],
                    "static_images": [...],
                    "watermarks": [...],
                    "minors_detected": [...]
                }

                Remember:
                - The response must be raw JSON only.
                - Do not include markdown, explanation, or formatting.
                - Field values must exactly match the format and structure shown above.
                """
            final_prompt = prompt_1 + prompt_2 + """
                    - `static_image_content`: Detect if the image represents static content such as posters, portraits, cartoon strips, or slides with no real motion.""" + static_image_prompt + prompt_3 + output_prompt
            
        else:
            output_prompt = """

                Return all six fields combined as a single JSON object in this structure:
                {
                    "characters": [...],
                    "logos": [...],
                    "texts": {...},
                    "qr_codes": [...],
                    "mosaics_or_blurs": [...],
                    "parcel_labels": [...],
                    "watermarks": [...],
                    "minors_detected": [...]
                }

                Remember:
                - The response must be raw JSON only.
                - Do not include markdown, explanation, or formatting.
                - Field values must exactly match the format and structure shown above.
                """
            final_prompt = prompt_1 + prompt_2  + prompt_3 + output_prompt

        # Initialize accumulators for all fields
        all_characters = []
        all_logos = []
        all_texts = []
        all_qr_codes = []
        all_mosaics = []
        all_parcels = []
        all_static_images = []
        all_keyword_restrictions = []
        all_watermarks = []
        all_minors = []

        # Process each frame path
        for frame_path in frame_paths:

            try:
                # Enhance the image using FFmpeg
                enhanced_path = self.enhance_image_with_ffmpeg(frame_path)

                # Load enhanced image and convert to bytes
                with Image.open(enhanced_path) as frame:
                    buffer = io.BytesIO()
                    frame.save(buffer, format="JPEG")
                    img_bytes = buffer.getvalue()

                # Send the image and prompt to Gemini for analysis
                response = self.model.generate_content([
                    final_prompt,
                    {"mime_type": "image/jpeg", "data": img_bytes}
                ])

                # Parse the response
                output_text = getattr(
                    response, "text", None) or response.parts[0].text
                parsed = self.parse_gemini_output(output_text)

                # Append all categories
                all_characters.extend(parsed.get("characters", []))
                all_logos.extend(parsed.get("logos", []))
                all_texts.append(parsed.get("texts", {
                    "text": "", "description": "", "brand_mentions": []
                }))

                # Append QR codes, mosaics, parcel labels and keyword restrictions
                all_qr_codes.extend(parsed.get("qr_codes", []))
                all_mosaics.extend(parsed.get("mosaics_or_blurs", []))
                all_parcels.extend(parsed.get("parcel_labels", [])),
                all_watermarks.extend(parsed.get("watermarks", []))
                all_static_images.extend(parsed.get("static_images", []))
                all_keyword_restrictions.extend(
                    parsed.get("keyword_restrictions", []))
                all_minors.extend(parsed.get("minors_detected", []))

            except Exception as e:
                print(f"Error processing frame {frame_path}: {str(e)}")
                continue

        # Get the processing time for this batch in minutes and seconds
        processing_time = time.time() - start_time
        mins, secs = divmod(int(processing_time), 60)

        return {
            "source": "gemini",
            "timestamp": f"{idx}s",
            "processing_time": f"{mins}m {secs}s",
            "result": {
                "characters": all_characters,
                "logos": all_logos,
                "texts": all_texts,
                "qr_codes": all_qr_codes,
                "mosaics_or_blurs": all_mosaics,
                "parcel_labels": all_parcels,
                "minors_detected": all_minors,
                "watermarks": all_watermarks,
                "static_images": all_static_images,
                "keyword_restrictions": all_keyword_restrictions
            }
        }


    # Detect the type of video: static, normal, or time-lapse.
    def detect_video_type(self, frame_paths, motion_threshold=0.005, consecutive_required=3, ratio_threshold=0.3, variance_threshold=0.002) -> Dict:
        """
        Detect whether a video is static, normal, or time-lapse.
        Uses both motion ratio and variance of motion magnitude to avoid false positives.

        Args:
            frame_paths (List[str]): paths to extracted video frames
            motion_threshold (float): fraction of edge pixels that must change between frames
            consecutive_required (int): number of consecutive frames with motion required
            ratio_threshold (float): fraction of motion segments needed to call time-lapse
            variance_threshold (float): variance threshold to distinguish normal vs time-lapse

        Returns:
            dict: summary of detection
        """
        if len(frame_paths) < 2:
            return {"type": "unknown", "reason": "Not enough frames", "flagged_ratio": 0.0}

        total_frames = len(frame_paths)
        motion_segments = 0
        consecutive_motion = 0
        motion_magnitudes = []

        # preload first frame
        prev = cv2.imread(frame_paths[0])
        prev_gray = cv2.cvtColor(prev, cv2.COLOR_BGR2GRAY)

        for i in range(1, total_frames):
            curr = cv2.imread(frame_paths[i])
            if curr is None:
                continue
            curr_gray = cv2.cvtColor(curr, cv2.COLOR_BGR2GRAY)

            # difference & edge filter
            diff = cv2.absdiff(prev_gray, curr_gray)
            _, thresh = cv2.threshold(diff, 25, 255, cv2.THRESH_BINARY)
            edges = cv2.Canny(thresh, 50, 150)

            # calculate % of changed edge pixels
            change_ratio = np.sum(edges > 0) / (edges.size + 1e-6)
            motion_magnitudes.append(change_ratio)

            if change_ratio > motion_threshold:
                consecutive_motion += 1
                if consecutive_motion >= consecutive_required:
                    motion_segments += 1
            else:
                consecutive_motion = 0

            prev_gray = curr_gray

        ratio = motion_segments / max(total_frames, 1)
        variance = np.var(motion_magnitudes)

        # classification logic
        if ratio < ratio_threshold and variance < variance_threshold:
            video_type = "static"
        elif ratio > ratio_threshold and variance > variance_threshold:
            video_type = "time-lapse"
        else:
            video_type = "normal"

        return {
            "type": video_type,
            "reason": f"{motion_segments}/{total_frames} motion segments detected ({ratio:.0%}), variance={variance:.6f}",
            "flagged_ratio": ratio,
            "motion_variance": variance
        }


    # Detect if colored borders are continuously present across video frames (not using this for now)
    def detect_colored_borders(
        self, 
        frame_paths: List[str], 
        threshold: float = 0.2, 
        colors_to_omit: List[tuple] = None,   # now expects RGB tuples, e.g. [(255,255,255)]
        min_border_thickness: int = 1,
        max_border_size: int = 100,
        min_solidity: float = 0.85   # If it is at least 85% solid, consider it a border
    ) -> dict:
        """
        Detect continuous colored borders using detect_borders_auto logic.
        
        Args:
            frame_paths (List[str]): Paths to frames extracted from video.
            threshold (float): Ratio of frames with borders needed to fail.
            colors_to_omit (List[tuple]): List of RGB tuples to exclude from detection.
            min_border_thickness (int): Minimum border size (px) to accept as a border.
            max_border_size (int): Maximum border size (px) to detect.
            min_solidity (float): Minimum solidity ratio (0-1) for a border to be considered valid.
        
        Returns:
            dict: Detection summary with detailed border descriptions
        """
        
        def is_black_background(image_path, black_threshold=30, coverage_threshold=0.8):
            """
            Check if an image has a black background by analyzing edge pixels.
            Returns True if the image appears to have a black background.
            """
            img = cv2.imread(image_path)
            if img is None:
                return False
                
            h, w, _ = img.shape
            
            # Check all four edges for black pixels
            edge_pixels = []
            
            # Top edge
            edge_pixels.extend(img[0, :, :].reshape(-1, 3))
            # Bottom edge
            edge_pixels.extend(img[h-1, :, :].reshape(-1, 3))
            # Left edge
            edge_pixels.extend(img[:, 0, :].reshape(-1, 3))
            # Right edge
            edge_pixels.extend(img[:, w-1, :].reshape(-1, 3))
            
            edge_pixels = np.array(edge_pixels)
            
            # Count pixels that are black (all channels below threshold)
            black_pixels = np.sum(np.all(edge_pixels < black_threshold, axis=1))
            black_ratio = black_pixels / len(edge_pixels)
            
            return black_ratio >= coverage_threshold

        def detect_borders_auto(
                image_path,
                min_thickness=1,
                max_thickness=100,
                color_tolerance=30,
                colors_to_omit=None,
                min_solidity=0.7
            ):
            """
            Detect uniform-colored borders and return them with RGB values.
            Omit any borders whose RGB color is in colors_to_omit list.
            
            max_thickness is a strict cap: 
            - If border continues beyond max_thickness, it's discarded (not a border).
            """

            def _get_dominant_color_and_solidity(region):
                """
                Find the dominant (most common) color in a region and how solid it is.
                Returns (dominant_color, ratio_of_pixels_matching_it).
                """
                pixels = region.reshape(-1, 3)
                pixels = (pixels // 16) * 16  # quantize for robustness
                counts = Counter(map(tuple, pixels))
                most_common_color, count = counts.most_common(1)[0]
                ratio = count / len(pixels)  # fraction of pixels in this dominant color
                return tuple(int(c) for c in most_common_color), ratio

            def similar_to_border_color(region, ref_color):
                diff = np.linalg.norm(region.astype(np.int16) - ref_color, axis=2)
                ratio = np.mean(diff < color_tolerance)
                return ratio > 0.9

            def is_color_similar_to_omitted(rgb_color, omit_list, tolerance=1):
                if omit_list is None:
                    return False
                for omit_color in omit_list:
                    diff = sum((c1 - c2) ** 2 for c1, c2 in zip(rgb_color, omit_color)) ** 0.5
                    if diff < tolerance:
                        return True
                return False
            

            img = cv2.imread(image_path)
            if img is None:
                raise ValueError(f"Could not read image at {image_path}")
            h, w, _ = img.shape

            borders = {"top": 0, "bottom": 0, "left": 0, "right": 0}
            colors = {"top": None, "bottom": None, "left": None, "right": None}
            solidities = {"top": 0.0, "bottom": 0.0, "left": 0.0, "right": 0.0}

            # --- Top border ---
            ref_color, solidity = _get_dominant_color_and_solidity(img[0:min_thickness*2, :, :])
            border_len = 0
            for y in range(max_thickness + 1):  # include the cap
                row = img[y:y+1, :, :]
                if not similar_to_border_color(row, ref_color):
                    break
                border_len += 1
            if border_len > max_thickness:
                borders["top"] = 0
            elif border_len >= min_thickness and solidity >= min_solidity:  # Added solidity check
                borders["top"] = border_len
                colors["top"] = ref_color
                solidities["top"] = solidity
            else:
                borders["top"] = 0

            # --- Bottom border ---
            ref_color, solidity = _get_dominant_color_and_solidity(img[h-min_thickness*2:h, :, :])
            border_len = 0
            for y in range(h-1, h-max_thickness-2, -1):
                row = img[y:y+1, :, :]
                if not similar_to_border_color(row, ref_color):
                    break
                border_len += 1
            if border_len > max_thickness:
                borders["bottom"] = 0
            elif border_len >= min_thickness and solidity >= min_solidity:  # Added solidity check
                borders["bottom"] = border_len
                colors["bottom"] = ref_color
                solidities["bottom"] = solidity
            else:
                borders["bottom"] = 0

            # --- Left border ---
            ref_color, solidity = _get_dominant_color_and_solidity(img[:, 0:min_thickness*2, :])
            border_len = 0
            for x in range(max_thickness + 1):
                col = img[:, x:x+1, :]
                if not similar_to_border_color(col, ref_color):
                    break
                border_len += 1
            if border_len > max_thickness:
                borders["left"] = 0
            elif border_len >= min_thickness and solidity >= min_solidity:  # Added solidity check
                borders["left"] = border_len
                colors["left"] = ref_color
                solidities["left"] = solidity
            else:
                borders["left"] = 0

            # --- Right border ---
            ref_color, solidity = _get_dominant_color_and_solidity(img[:, w-min_thickness*2:w, :])
            border_len = 0
            for x in range(w-1, w-max_thickness-2, -1):
                col = img[:, x:x+1, :]
                if not similar_to_border_color(col, ref_color):
                    break
                border_len += 1
            if border_len > max_thickness:
                borders["right"] = 0
            elif border_len >= min_thickness and solidity >= min_solidity:  # Added solidity check
                borders["right"] = border_len
                colors["right"] = ref_color
                solidities["right"] = solidity
            else:
                borders["right"] = 0

            # --- Build result ---
            result = {}
            for side in ["top", "bottom", "left", "right"]:
                bgr = colors[side]
                if bgr is not None:
                    rgb = (bgr[2], bgr[1], bgr[0])  # BGR → RGB
                    if is_color_similar_to_omitted(rgb, colors_to_omit):
                        result[side] = {"thickness": 0, "rgb": None, "solidity": 0.0}
                    else:
                        result[side] = {"thickness": borders[side], "rgb": rgb, "solidity": solidities[side]}
                else:
                    result[side] = {"thickness": 0, "rgb": None, "solidity": 0.0}

            return result

        # matplotlib includes hundreds of named colors
        ALL_COLORS = {name: mcolors.to_rgb(name) for name in mcolors.CSS4_COLORS}
        def rgb_to_friendly_name(rgb):
            
            r, g, b = [x/255.0 for x in rgb]
            min_diff = float("inf")
            closest = None
            for name, (cr, cg, cb) in ALL_COLORS.items():
                diff = (r-cr)**2 + (g-cg)**2 + (b-cb)**2
                if diff < min_diff:
                    min_diff = diff
                    closest = name
            return closest
       
        colors_to_omit = colors_to_omit or []

        detected_borders = []
        total_frames = len(frame_paths)

        for idx, frame_path in enumerate(frame_paths):
            try:
                border_info = detect_borders_auto(
                    frame_path,
                    min_thickness=min_border_thickness,
                    max_thickness=max_border_size,
                    color_tolerance=30,  # in simple words, how close colors must be to count as same
                    colors_to_omit=colors_to_omit,
                    min_solidity=min_solidity
                )
            except Exception:
                continue

            if not any(border_info[side]["thickness"] > 0 for side in border_info) or is_black_background(frame_path):
                continue

            # --- Build description ---
            border_descriptions = []
            for side in ["top", "bottom", "left", "right"]:
                thickness = border_info[side]["thickness"]
                rgb = border_info[side]["rgb"]
                solidity = border_info[side]["solidity"]
                if thickness > 0 and rgb is not None:
                    color_name = rgb_to_friendly_name(rgb)
                    border_descriptions.append(
                        f"{side} ({thickness}px, RGB{rgb}, {color_name}, {solidity:.0%} solid)"
                    )

            if border_descriptions:
                description = {"en": f"Border detected @ {idx} secs: {', '.join(border_descriptions)}",
                               "ko": f"테두리 감지됨 @ {idx} 초: {', '.join(border_descriptions)}"}
            else:
                description = {"en": f"No borders detected",
                               "ko": f"테두리 감지되지 않음"}

            detected_borders.append({
                "frame": idx,
                "description": description,
                "borders": border_info
            })

        ratio = len(detected_borders) / max(total_frames, 1)
        status = "Fail" if ratio >= threshold else "Pass"

        return {
            "status": status,
            "reason": f"{len(detected_borders)}/{total_frames} frames with borders (ignoring {colors_to_omit}) → {ratio:.0%}",
            "flagged_ratio": float(ratio),
            "detected_borders": detected_borders,
            "ignored_colors": colors_to_omit
        }


    # Detect restricted keywords from both audio and visible text in the video using Gemini.
    def detect_restricted_keywords_from_video_with_gemini(self, video_path: str) -> Dict:
        """
        Use Gemini to detect restricted keywords from both the audio and any visible text in the video.
        """
        audio_bytes = None

        # 1. Extract audio safely
        try:
            audio_path = self.extract_audio_from_video(video_path)
            if audio_path and os.path.exists(audio_path):
                with open(audio_path, "rb") as f:
                    audio_bytes = f.read()
            else:
                print(f"[INFO] No audio stream detected in {video_path}")
        except Exception as e:
            print(f"[WARN] Failed to extract audio from {video_path}: {e}")
            audio_bytes = None

        # 2. Prepare prompt
        keyword_prompt = """
            You are given a video's audio (voice-over narration, spoken content) 
            and visual frames. Analyze both.

            Task: Detect restricted keywords in EITHER the audio (speech converted to text) 
            OR in the on-screen text/subtitles within the video.

            - Restricted keywords: "병행수입", "정품", "링크".
            - Must fail if these appear anywhere, even as part of another phrase or with spacing/misspellings.
            - Applies to both spoken words (from audio) and written text (visible on screen).
            - This check is strict: if the word is mentioned, even in a negative context (e.g., "정품이 아닙니다"), it still fails.
            - Output must be ONLY valid JSON.

            CRITICAL: For each detected keyword, you MUST include:
            - timestamp: The approximate time when the keyword was detected (format: "MM:SS" or "Xs" where X is seconds)
            - source: Specify whether it was found in "audio" or "visual" (on-screen text)

            If found, return:
            {
                "keyword_restrictions": [
                    {
                        "keyword": "정품",
                        "context": "정품이 아닙니다",
                        "timestamp": "00:X",  // or "Xs" - approximate time of detection
                        "source": "gemini",     // or "visual" for on-screen text
                        "description": {
                            "en": "The keyword '정품' was found in the audio (spoken content) at approximately 00:X",
                            "ko": "키워드 '정품'이 오디오(음성 콘텐츠)에서 약 00:X에 발견되었습니다"
                        }
                    }
                ]
            }

            If none are found, return:
            {
                "keyword_restrictions": []
            }

            GUIDANCE FOR TIMESTAMP AND SOURCE DETECTION:

            1. For AUDIO keywords:
            - If you have access to timestamped transcript data, use the exact timestamp
            - If not, estimate based on the context or provide an approximate time range
            - Source should be "audio"

            2. For VISUAL keywords (on-screen text):
            - If you have access to frame timestamps, use the exact timestamp
            - If not, estimate based on the context or provide an approximate time
            - Source should be "visual"
            """

        # 3. Extract frames
        frame_paths = self.extract_frames(video_path)
        frame_bytes_list = []
        for frame_path in frame_paths:
            with open(frame_path, "rb") as f:
                frame_bytes_list.append({"mime_type": "image/jpeg", "data": f.read()})

        # 4. Build request for Gemini
        request_parts = [keyword_prompt]
        if audio_bytes:  # only include audio if available
            request_parts.append({"mime_type": "audio/wav", "data": audio_bytes})
        request_parts.extend(frame_bytes_list)

        response = self.model.generate_content(request_parts)

        # 5. Parse response
        output_text = getattr(response, "text", None) or response.parts[0].text
        try:
            parsed = self.parse_gemini_output(output_text)
        except Exception:
            print(f"[ERROR] Failed to parse Gemini response:\n{output_text}")
            parsed = {"keyword_restrictions": []}

        return parsed["keyword_restrictions"]


    # Detect duplicate footage in the video using Gemini.
    def detect_duplicate_segments(self, frame_paths: List[str]) -> List[Dict]:
        """
        Detect duplicate or repeated segments in a video using Gemini.
        Input: list of frame file paths (sampled at 1 fps).
        Output: list of duplicate segment dictionaries.
        """

        dup_prompt = """
            You are given a sequence of frames sampled at 1 fps from a video.
            Each frame index corresponds to its timestamp in seconds, starting at 0s.

            Task: Detect recurring repeated segments (100 per cent identical sequences of consecutive frames that appear multiple times throughout the video).

            Rules for detection:
            - Segments must be consecutive frames that match exactly (or nearly exactly) with another segment of the same length.
            - Always treat the first occurrence as the "original" (seg1).
            - Every subsequent occurrence of the same sequence should be reported as a duplicate (seg2, seg3, etc.).
            - Segments must not overlap.
            - Timelines must be given in **seconds** from the start of the video.
            - Report **all repeated occurrences** of the first discovered repeating segment.
            - Output must be ONLY valid JSON (no explanations, no markdown, no text).

            If found, return:
            {
                "duplicate_footage": [
                    {
                        "original": { "start": X, "end": Y },
                        "repeats": [
                            { "start": A, "end": B },
                            { "start": C, "end": D },
                            ...
                        ]
                    }
                ]
            }

            If none are found, return:
            {
                "duplicate_footage": []
            }
            """

        # Build Gemini input: prompt + all frames
        dup_inputs = [dup_prompt]
        for i, frame_path in enumerate(frame_paths):
            try:
                enhanced_path = self.enhance_image_with_ffmpeg(frame_path)
                with Image.open(enhanced_path) as frame:
                    buffer = io.BytesIO()
                    frame.save(buffer, format="JPEG")
                    img_bytes = buffer.getvalue()
                dup_inputs.append(f"Frame at {i}s")
                dup_inputs.append(
                    {"mime_type": "image/jpeg", "data": img_bytes})
            except Exception as e:
                print(f"Error loading frame {frame_path}: {e}")
                continue

        # Send to Gemini
        dup_text = None
        try:
            dup_response = self.model.generate_content(dup_inputs)
            dup_text = getattr(dup_response, "text",
                               None) or dup_response.parts[0].text
            parsed = self.parse_duplicate_footage_gemini_output(dup_text)
            duplicates = parsed.get("duplicate_footage", [])

            # Group pairwise duplicates into clusters
            return duplicates
        except Exception as e:
            print(
                f"Error in duplicate detection: {e}\nRaw output:\n{dup_text}")
            return []


    # Parse Gemini's output for duplicate footage detection.
    def parse_duplicate_footage_gemini_output(self, raw_text: str) -> Dict[str, List[Dict]]:
        """
        Parse Gemini's output for duplicate footage detection.

        Args:
            raw_text (str): Raw text response from Gemini.

        Returns:
            Dict with key "duplicate_footage" -> List of dicts containing seg1 and seg2 intervals.
        """
        if not raw_text or not raw_text.strip():
            return {"duplicate_footage": []}

        try:
            # Try direct JSON parsing
            return json.loads(raw_text)
        except json.JSONDecodeError:
            # Clean up common Gemini quirks
            cleaned = raw_text.strip()

            # Remove markdown fences
            if cleaned.startswith("```"):
                cleaned = cleaned.strip("`")
                if cleaned.startswith("json"):
                    cleaned = cleaned[len("json"):].strip()

            # Try to extract the first JSON object in the text
            start = cleaned.find("{")
            end = cleaned.rfind("}")
            if start != -1 and end != -1 and end > start:
                snippet = cleaned[start:end+1]
                try:
                    return json.loads(snippet)
                except Exception:
                    pass

            # If still failing, return empty with debug
            print(
                f"[parse_duplicate_footage_gemini_output] Failed to parse:\n{raw_text}")
            return {"duplicate_footage": []}


    # Group pairwise duplicate segments into clusters.
    def group_duplicate_segments(self, duplicates):
        """
        Collapse pairwise duplicate segments into consolidated structure.

        Args:
            duplicates (List[Dict]): Pairwise duplicates in format:
                [{'seg1': {'start': 0, 'end': 2}, 'seg2': {'start': 3, 'end': 5}}, ...]

        Returns:
            List[Dict]: Each dict has "footage" (the first occurrence)
                        and "duplicatesAt" (list of repeated ranges).
        """

        # key: (start,end) of original footage, value: set of duplicate ranges
        grouped = {}

        def seg_to_str(seg):
            return f"{seg['start']}-{seg['end']}"

        for d in duplicates:
            base = seg_to_str(d['seg1'])
            dup = seg_to_str(d['seg2'])

            if base not in grouped:
                grouped[base] = set()
            grouped[base].add(dup)

        # Build final structure
        result = []
        for base, dups in grouped.items():
            result.append({
                "footage": base,
                "duplicatesAt": sorted(list(dups), key=lambda x: int(x.split("-")[0]))
            })

        return result


    # Parse the raw output from Gemini and return structured data.
    def parse_gemini_output(self, raw_output):

        try:
            # Clean the response string
            cleaned_output = raw_output.strip().replace(
                '```json', '').replace('```', '').strip()

            # Parse as JSON
            parsed = json.loads(cleaned_output)

            # Ensure texts is properly formatted
            texts = parsed.get("texts", {})
            if not isinstance(texts, dict):
                texts = {"text": "", "brand_mentions": [], "description": ""}
            texts.setdefault("text", "")
            texts.setdefault("brand_mentions", [])
            texts.setdefault("description", "")

            # Normalize detected characters (convert to lowercase for comparison)
            normalized_characters = []
            for char in parsed.get("characters", []):
                char_name = char.get("character", "").lower()
                char_brand = char.get("brand", "")
                if char_name in self.banned_characters:
                    normalized_characters.append({
                        "character": char_name,
                        "brand": char_brand,
                        "description": char.get("description", "")
                    })

            return {
                "logos": parsed.get("logos", []),
                "characters": normalized_characters,
                "texts": texts,
                "qr_codes": parsed.get("qr_codes", []),
                "mosaics_or_blurs": parsed.get("mosaics_or_blurs", []),
                "parcel_labels": parsed.get("parcel_labels", []),
                "duplicate_footage": parsed.get("duplicate_footage", []),
                "minors_detected": parsed.get("minors_detected", []),
                "watermarks": parsed.get("watermarks", []),
                "static_images": parsed.get("static_images", []),
                "keyword_restrictions": parsed.get("keyword_restrictions", [])
            }

        except json.JSONDecodeError as e:
            print(
                f"Failed to parse Gemini response. Error: {str(e)}. Raw output:")
            print(raw_output)
            return {
                "logos": [],
                "characters": [],
                "texts": {"text": "", "brand_mentions": [], "description": ""},
                "qr_codes": [],
                "mosaics_or_blurs": [],
                "parcel_labels": [],
                "duplicate_footage": [],
                "minors_detected": [],
                "static_images": [],
                "keyword_restrictions": [],
                "watermarks": []
            }


    # A method to determine if we need to fallback to Vision API based on empty or missing results.
    def _needs_vision_fallback(self, detection_result: Dict) -> bool:

        # Define a helper function to check if a value is empty
        def is_empty(value):
            if isinstance(value, list):
                return len(value) == 0
            elif isinstance(value, dict):
                # empty dict or empty fields
                return all(not v for v in value.values())
            return not value

        return (
            is_empty(detection_result.get('logos')) and
            is_empty(detection_result.get('characters')) and
            is_empty(detection_result.get('texts')) and
            is_empty(detection_result.get('qr_codes')) and
            is_empty(detection_result.get('mosaics_or_blurs')) and
            is_empty(detection_result.get('parcel_labels'))
        )


    # Detect elements in the provided frames using Google Vision API.
    def detect_with_vision(self, frame_paths: List[str], idx: int) -> Dict:

        # Start processing timer for this batch
        start_time = time.time()

        # Initialize the results structure
        vision_results = {
            'source': 'vision',
            'timestamp': f"{idx}s",
            'result': {
                'logos': [],
                'characters': [],
                'texts': []
            }
        }

        # Initialize lists for QR codes, mosaics/blurs, and parcel labels
        for frame_path in frame_paths:
            try:
                # Enhance the image using FFmpeg
                enhanced_path = self.enhance_image_with_ffmpeg(frame_path)

                # Load enhanced image
                with Image.open(enhanced_path) as img:
                    buffer = io.BytesIO()
                    img.save(buffer, format="JPEG")
                    content = buffer.getvalue()

                # Create a Vision API image object
                image = vision.Image(content=content)

                # Logo detection
                logo_response = self.vision_client.logo_detection(image=image)
                for annotation in logo_response.logo_annotations:
                    vision_results['result']['logos'].append({
                        'description': annotation.description,
                        'score': annotation.score
                    })

                # Label detection (for characters)
                label_response = self.vision_client.label_detection(
                    image=image)
                for label in label_response.label_annotations:
                    if any(char.lower() in label.description.lower()
                           for char in self.banned_characters.keys()):
                        vision_results['result']['characters'].append({
                            'description': label.description,
                            'score': label.score
                        })

                # Text detection
                text_response = self.vision_client.text_detection(image=image)
                for text in text_response.text_annotations:
                    vision_results['result']['texts'].append({
                        'description': text.description,
                        'score': getattr(text, 'score', 1.0)
                    })

                # QR Code detection using barcode hints
                # Vision API doesn't directly expose QR detection, so we are using label hints
                if any("QR code" in label.description for label in label_response.label_annotations):
                    vision_results['result']['qr_codes'].append({
                        "description": "QR code detected (inferred from Vision labels)"
                    })

                # Mosaic/blurred area detection (approximation)
                # Vision doesn't directly support this
                if any("blur" in label.description.lower() or "pixelated" in label.description.lower()
                       for label in label_response.label_annotations):
                    vision_results['result']['mosaics_or_blurs'].append({
                        "description": "Blurred or mosaic region detected (inferred from labels)"
                    })

                # Parcel/shipping label detection
                if any("label" in label.description.lower() or "shipping" in label.description.lower()
                       for label in label_response.label_annotations):
                    vision_results['result']['parcel_labels'].append({
                        "description": "Parcel/shipping label detected (inferred from labels)"
                    })

            except Exception as e:
                print(f"Vision API error on frame {frame_path}: {str(e)}")
                continue

        # Calculate processing time for this batch
        vision_results['processing_time_seconds'] = time.time() - start_time

        return vision_results


    # Analyze the results from the detection and apply policy logic.
    def analyze_qr_policy(self, qr_codes: List[Dict]) -> Dict:
        return {
            "status": "Fail" if qr_codes else "Pass",
            "reason": "QR codes detected" if qr_codes else "No QR codes",
            "detected_qr_codes": qr_codes if qr_codes else []
        }


    # Analyze the results from the detection and apply policy logic for mosaics/blurred regions.
    def analyze_mosaic_policy(self, mosaics: List[Dict]) -> Dict:
        return {
            "status": "Fail" if mosaics else "Pass",
            "reason": "Mosaic/blurred regions found" if mosaics else "No mosaic/blurred regions",
            "detected_mosaics": mosaics if mosaics else [],
        }


    # Analyze the results from the detection and apply policy logic for parcel/shipping labels.
    def analyze_parcel_policy(self, parcel_labels: List[Dict]) -> Dict:
        return {
            "status": "Fail" if parcel_labels else "Pass",
            "reason": "Parcel labels detected" if parcel_labels else "No parcel labels",
            "detected_labels": parcel_labels if parcel_labels else [],
        }


    # Analyze the results from the detection and apply policy logic for static images.
    def analyze_static_image_policy(self, static_images: List[Dict]) -> Dict:
        return {
            "status": "Fail" if static_images else "Pass",
            "reason": "Static images detected" if static_images else "No static images",
            "detected_static_images": static_images if static_images else [],
        }


    # Analyze the results from the detection and apply policy logic for keyword restrictions.
    def analyze_keyword_restriction_policy(self, keyword_restrictions: List[Dict]) -> Dict:
        return {
            "status": "Fail" if keyword_restrictions else "Pass",
            "reason": "Restricted keywords found" if keyword_restrictions else "No restricted keywords",
            "detected_keywords": keyword_restrictions if keyword_restrictions else [],
        }
    
    
    # Analyze the results from the detection and apply policy logic for minors detected.
    def analyze_minor_policy(self, minors: List[Dict]) -> Dict:
        return {
            "status": "Fail" if minors else "Pass",
            "reason": "Minors detected" if minors else "No minors detected",
            "detected_minors": minors if minors else [],
        }
     
        
    # Analyze the results from the detection and apply policy logic for watermarks.
    def analyze_watermark_policy(self, watermarks: List[Dict]) -> Dict:
        # Check if any watermarks are detected
        has_watermarks = bool(watermarks)
        
        # Cross-check with banned software list
        banned_watermarks = []
        if watermarks:
            # Extract software names from watermarks (nested under 'detection' key)
            detected_software_names = [
                watermark['detection']['software'].lower() 
                for watermark in watermarks 
                if watermark.get('detection') and watermark['detection'].get('software')
            ]
            
            # Remove duplicates and get unique software names
            unique_software_names = list(set(detected_software_names))
            
            # Check if any detected software is in the banned list (case-insensitive)
            banned_software_detected = [
                software for software in unique_software_names
                if software in [banned.lower() for banned in self.banned_softwares]
            ]
            
            # Get the actual watermark objects for banned software
            banned_watermarks = [
                watermark for watermark in watermarks
                if (watermark.get('detection') and 
                    watermark['detection'].get('software') and 
                    watermark['detection']['software'].lower() in banned_software_detected)
            ]
        
        # Determine final status
        if has_watermarks and banned_watermarks:
            banned_software_names = list(set([
                watermark['detection']['software'].lower() 
                for watermark in banned_watermarks
            ]))
            status = "Fail"
            reason = f"Watermarks detected from banned software: {', '.join(banned_software_names)}"
        elif has_watermarks:
            detected_software_names = list(set([
                watermark['detection']['software'].lower() 
                for watermark in watermarks 
                if watermark.get('detection') and watermark['detection'].get('software')
            ]))
            status = "Warning"
            reason = f"Watermarks detected but no banned software found. Detected software: {', '.join(detected_software_names)}"
        else:
            status = "Pass"
            reason = "No watermarks detected"
        
        return {
            "status": status,
            "reason": reason,
            "detected_watermarks": watermarks if watermarks else [],
            "banned_watermarks": banned_watermarks,  # This matches the structure of detected_watermarks
            "banned_software_detected": list(set([
                watermark['detection']['software'].lower() 
                for watermark in banned_watermarks
            ])) if banned_watermarks else []
        }


    # Analyze the results from the detection and apply policy logic for characters and brands.
    def analyze_character_policy(self, detected_chars: List[Dict]) -> Dict:

        # Initialize a list to hold flagged characters
        flagged = []

        # Iterate through detected characters and check against banned characters
        for char in detected_chars:
            # Get character name and brand from the correct fields
            char_name = char.get('character', '').lower()
            char_brand = char.get('brand', '').lower()

            # Check against banned characters
            for banned_char, banned_brand in self.banned_characters.items():
                if (banned_char.lower() in char_name or
                    banned_char.lower() in char_brand or
                        banned_brand.lower() in char_brand):
                    flagged.append(char)
                    break

        return {
            "status": "Fail" if detected_chars else "Pass",
            "detected_characters": detected_chars,
            "banned_characters_found": detected_chars
        }


    # Analyze the results from the detection and apply policy logic for logos.
    def analyze_logo_policy(self, detected_logos: List[Dict]) -> Dict:

        # Initialize a list to hold flagged logos
        flagged = []

        # Iterate through detected logos and check against banned brands
        for logo in detected_logos:
            logo_name = ""

            # Check if logo is a string or a dictionary
            if isinstance(logo, dict):
                if 'detection' in logo:
                    detection_data = logo['detection']
                    if isinstance(detection_data, dict) and 'brand' in detection_data:
                        logo_name = str(detection_data['brand'])
                    elif isinstance(detection_data, str):
                        logo_name = detection_data  # edge case: plain string
                elif 'description' in logo:
                    logo_name = str(logo['description'])

            logo_name = logo_name.lower()

            # Check if the logo name matches any banned brand
            for banned in self.banned_brands:
                if banned.lower() == logo_name:
                    flagged.append(logo)
                    break

        return {
            "status": "Fail" if flagged else "Pass",
            "detected_logos": detected_logos,
            "banned_logos_found": flagged
        }


    # Analyze the results from the detection and apply policy logic for text.
    def analyze_text_policy(self, detected_texts: List[Dict]) -> Dict:
        
        # Initialize a list to hold flagged texts
        flagged = []

        # Iterate through detected texts and check for banned brand mentions
        for text_entry in detected_texts:
            if not isinstance(text_entry, dict):
                continue

            # Extract detection data from the text entry
            detection = text_entry.get('detection', {})

            # Ensure detection is a dictionary
            if not isinstance(detection, dict):
                continue

            # Get text content, description, and brand mentions
            text_content = detection.get("text", "")
            description = detection.get("description", "")
            brand_mentions = detection.get("brand_mentions", [])

            # Check for banned brand mentions (deduplicated)
            matched_brands = []
            for mention in brand_mentions:
                if isinstance(mention, str) and any(
                    banned_brand.lower() == mention.lower()
                    for banned_brand in self.banned_brands
                ):
                    matched_brands.append(mention)

            # Also check raw text for banned brand names
            text_lower = text_content.lower()
            for banned_brand in self.banned_brands:
                pattern = r'\b' + re.escape(banned_brand.lower()) + r'\b'
                if re.search(pattern, text_lower):
                    matched_brands.append(banned_brand)

            # Remove duplicates
            matched_brands = list(set(matched_brands))

            # If any banned brands are mentioned, create a flagged entry
            if matched_brands:
                flagged_entry = {
                    "text": text_content,
                    "description": description,
                    "brand_mentions": matched_brands,
                    "source": text_entry.get("source", "unknown"),
                    "timestamp": text_entry.get("timestamp", "unknown"),
                }
                flagged.append(flagged_entry)

        return {
            "status": "Fail" if flagged else "Pass",
            "detected_texts": detected_texts,
            "banned_text_found": flagged,
            "coverage_threshold": self.coverage_threshold
        }


    # Analyze the results from the detection and apply policy logic for black borders.
    def analyze_black_border_policy(self, black_borders: List[Dict]) -> Dict:

        return {
            "detected_black_borders": black_borders,
        }
