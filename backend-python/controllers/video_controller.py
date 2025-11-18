import json
import time
from services.firebase_auth_service import FirebaseAuthService
from flask_restx import Namespace, Resource, reqparse
from werkzeug.datastructures import FileStorage
from services.video_service import VideoService
from services.gcs_service import GCSService
from werkzeug.utils import secure_filename
from flask import request, Response, stream_with_context, make_response
from flask import Flask, send_from_directory, abort

from services.logging_service import PipelineLogger

from services.video_fingerprint import generate_video_fingerprints
from services.video_service import VideoService

import json, tempfile, queue, threading, os


# Create Flask-RESTX namespace
video_ns = Namespace('video', description='Video Upload Routes', path="/video")


# Multipart/form-data parser for Swagger UI
upload_parser = reqparse.RequestParser()

gcs_upload_parser = reqparse.RequestParser()

upload_parser.add_argument(
    'file',
    location='files',
    type=FileStorage,
    required=True,
    help='Video file to upload'
)

upload_parser.add_argument(
    'status',
    location='form',
    type=str,
    required=False,
    help='Upload status (optional)'
)

upload_parser.add_argument(
    'inspector_id',
    location='form',
    type=str,
    required=True,
    help='Inspector ID'
)

upload_parser.add_argument(
    'seller_id',
    location='form',
    type=str,
    required=True,
    help='Seller ID'
)

upload_parser.add_argument(
    'days',
    location='form',
    type=str,
    required=True,
    help='Days of past data to check against'
)

upload_parser.add_argument(
    'video_count',
    location='form',
    type=str,
    required=True,
    help='Number of recent videos to check against'
)

gcs_upload_parser.add_argument(
    'file',
    location='files',
    type=FileStorage,
    required=True,
    help='Video file to upload to GCS'
)

gcs_upload_parser.add_argument(
    'seller_id',
    location='form',
    type=str,
    required=True,
    help='Seller ID'
)

gcs_upload_parser.add_argument(
    'inspector_id',
    location='form',
    type=str,
    required=True,
    help='Inspector ID'
)

gcs_upload_parser.add_argument(
    'status',
    location='form',
    type=str,
    required=False,
    help='Upload status (optional)'
)

gcs_upload_parser.add_argument(
    'new_hashes',
    location='form',
    type=str,
    action='append',
    required=False,
    help='List of new video fingerprints (hashes)'
)

# Initialize services
gcs_service = GCSService()
auth_service = FirebaseAuthService()

pipeline_logger = PipelineLogger()

'''Endpoints for checking duplicate, uploading to GCS, video upload, detection, and conversion'''
# ===========================
# /video/check-duplicate
# ===========================
@video_ns.route("/check-duplicate")
class CheckDuplicateVideo(Resource):
    @video_ns.expect(upload_parser)
    @video_ns.response(200, 'Duplicate check complete')
    @video_ns.response(400, 'Invalid file')
    @video_ns.response(401, 'Unauthorized - Missing or invalid token')
    def post(self):
        """Check if the uploaded video already exists on the server"""

        # 🔒 Firebase token verification
        decoded_token, err, status = auth_service.verify_firebase_access_token()
        if err:
            return err, status
        
        # Extract email ID from token
        email_id = decoded_token.get("email", "unknown_user")

        uploaded_file = request.files.get('file')
        if not uploaded_file:
            return {"error": "No file provided"}, 400

        # Read binary content for duplicate detection
        content = uploaded_file.read()

        # --- Parameters ---
        inspector_id = request.form.get("inspector_id")
        seller_id = request.form.get("seller_id")
        days = request.form.get("days")
        limit_videos = request.form.get("video_count")  # align naming
        
        print("days:", days, "limit_videos:", limit_videos)

        # --- Validation & Casting ---
        if not seller_id:
            return {"error": "Missing seller_id"}, 400

        # Convert numeric parameters safely
        try:
            days = int(days) if days not in (None, '', 'null', 'undefined') else 30
            limit_videos = int(limit_videos) if limit_videos not in (None, '', 'null', 'undefined') else None
        except ValueError:
            return {"error": "Invalid parameter: days or video_count must be numeric"}, 400

        # Debug logging (optional)
        print(f"🧾 seller_id={seller_id}, inspector_id={inspector_id}, days={days}, limit_videos={limit_videos}")

        try:
            video_service = VideoService(gcs_service, email_id=email_id)

            # --- Duplicate Check Logic ---
            result = video_service.check_duplicate_video(
                content=content,
                seller_id=seller_id,
                check_days=days if limit_videos is None else None,  # mutually exclusive
                limit_videos=limit_videos
            )

            return result, 200

        except Exception as e:
            print("❌ Error in check_duplicate:", e)
            return {"error": str(e)}, 500

# ===========================
# /video/upload-to-gcs
# ==========================
@video_ns.route("/upload-to-gcs")
class UploadToGCS(Resource):
    @video_ns.expect(gcs_upload_parser)
    def post(self):
        """Upload video to GCS and stream progress via SSE"""

        # 🔒 Verify Firebase token
        decoded_token, err, status = auth_service.verify_firebase_access_token()
        if err:
            return err, status
        
        # Extract email ID from token
        email_id = decoded_token.get("email", "unknown_user")

        # ✅ Extract form data
        uploaded_file = request.files.get("file")
        seller_id = request.form.get("seller_id")
        inspector_id = request.form.get("inspector_id")
        upload_status = request.form.get("status")
        new_hashes_raw = request.form.getlist("new_hashes")
        new_hashes = [json.loads(h) for h in new_hashes_raw] if new_hashes_raw else generate_video_fingerprints(uploaded_file)

        if not uploaded_file or not seller_id or not inspector_id:
            return {"error": "Missing required fields"}, 400

        # ✅ Save to temp file
        temp = tempfile.NamedTemporaryFile(delete=False, suffix=".mp4")
        uploaded_file.save(temp.name)
        temp_path = temp.name


        @stream_with_context
        def generate_events():
            messages = []

            def progress_callback(percent, message):
                messages.append((percent, message))

            def run_upload():
                try:
                    video_service = VideoService(gcs_service, email_id=email_id)
                    result = video_service.upload_and_store_video(
                        local_path=temp_path,
                        seller_id=seller_id,
                        inspector_id=inspector_id,
                        status=upload_status,
                        new_hashes=new_hashes,
                        original_filename=uploaded_file.filename,
                        progress_callback=progress_callback,
                    )

                    clean_res = video_service.cleanup_all_temp_files()
                    if isinstance(result, dict) and isinstance(clean_res, dict):
                        result.update({"temporary_file_cleanup_results": clean_res})  # Merge cleanup results into detection results

                    messages.append((100, "✅ Upload completed successfully"))
                    messages.append(("end", json.dumps(result)))
                except Exception as e:
                    messages.append((0, f"❌ Error: {str(e)}"))

            import threading, time

            thread = threading.Thread(target=run_upload)
            thread.start()

            # Continuously send progress updates
            while thread.is_alive() or messages:
                while messages:
                    percent, msg = messages.pop(0)
                    if percent == "end":
                        yield f"event: end\ndata: {msg}\n\n"
                    else:
                        data = json.dumps({"percent": percent, "message": msg})
                        yield f"data: {data}\n\n"
                time.sleep(1)

            yield "event: close\ndata: {}\n\n"

        return Response(generate_events(), mimetype="text/event-stream")


# ===========================
# /video/upload-multiple-to-gcs
# ===========================
@video_ns.route("/upload-multiple-to-gcs")
class UploadMultipleToGCS(Resource):
    @video_ns.expect(gcs_upload_parser)
    def post(self):
        """Upload multiple videos to GCS in parallel and stream progress via SSE"""

        # 🔒 Verify Firebase token
        decoded_token, err, status = auth_service.verify_firebase_access_token()
        if err:
            return err, status

        email_id = decoded_token.get("email", "unknown_user")

        # ================================
        # Extract multiple uploads
        # ================================
        uploaded_files = request.files.getlist("files")
        seller_id = request.form.get("seller_id")
        inspector_id = request.form.get("inspector_id")
        upload_status = request.form.get("status")

        if not uploaded_files or not seller_id or not inspector_id:
            return {"error": "Missing required fields"}, 400

        # Save all files into temp folder
        temp_file_paths = []
        original_filenames = []

        for file in uploaded_files:
            temp = tempfile.NamedTemporaryFile(delete=False, suffix=".mp4")
            file.save(temp.name)
            temp_file_paths.append(temp.name)
            original_filenames.append(file.filename)

        total_files = len(temp_file_paths)

        # ================================
        # SSE Stream
        # ================================
        @stream_with_context
        def generate_events():

            messages = []

            def progress_callback(filename, percent, message):
                messages.append((filename, percent, message))

            def run_parallel_upload():
                try:
                    video_service = VideoService(gcs_service, email_id=email_id)

                    t0 = time.time()

                    # parallel upload
                    results = video_service.upload_multiple_videos_parallel(
                        videos=temp_file_paths,
                        original_filenames=original_filenames,
                        seller_id=seller_id,
                        inspector_id=inspector_id,
                        status=upload_status,
                        progress_callback=progress_callback,
                    )

                    t1 = time.time()
                    total_upload_time = t1 - t0

                    print(">>> BEFORE calling save_parallel_upload_log ← DEBUG")
                    VideoService.save_parallel_upload_log(
                        email_id=email_id,
                        filenames=original_filenames,
                        total_time_seconds=total_upload_time
                    )
                    print(">>> AFTER calling save_parallel_upload_log ← DEBUG")

                    # Cleanup temp files
                    video_service.cleanup_all_temp_files()

                    messages.append({"end": json.dumps(results)})

                except Exception as e:
                    messages.append({"error": str(e)})

            # Start worker thread
            import threading, time
            thread = threading.Thread(target=run_parallel_upload)
            thread.start()

            # Stream SSE messages
            while thread.is_alive() or messages:
                while messages:
                    msg = messages.pop(0)

                    if "end" in msg:
                        yield f"event: end\ndata: {msg['end']}\n\n"
                        continue

                    if "error" in msg:
                        yield f"event: error\ndata: {json.dumps(msg)}\n\n"
                        continue

                    yield "data: " + json.dumps(msg) + "\n\n"

                time.sleep(0.2)

            yield "event: close\ndata: {}\n\n"

        return Response(generate_events(), mimetype="text/event-stream")



# ===========================
# /video/settings-bulk-upload
# ==========================
@video_ns.route("/settings-bulk-upload")
class SettingsBulkUpload(Resource):
    @video_ns.expect(gcs_upload_parser)
    def post(self):
        """Bulk upload multiple videos to GCS and stream progress via SSE"""

        # 🔒 Verify Firebase token
        decoded_token, err, status = auth_service.verify_firebase_access_token()
        if err:
            return err, status

        email_id = decoded_token.get("email", "unknown_user")

        # Extract form data
        uploaded_files = request.files.getlist("file")
        seller_ids = request.form.getlist("seller_id")
        inspector_id = request.form.get("inspector_id")

        if not uploaded_files:
            return {"error": "Missing required fields", "fields": ["file"]}, 400
        if not seller_ids:
            return {"error": "Missing required fields", "fields": ["seller_id"]}, 400
        if not inspector_id:
            return {"error": "Missing required fields", "fields": ["inspector_id"]}, 400
        if len(uploaded_files) != len(seller_ids):
            return {"error": "Each uploaded file must have a matching seller_id"}, 400

        # Store temp files
        temp_files = []
        for file in uploaded_files:
            tmp = tempfile.NamedTemporaryFile(delete=False, suffix=".mp4")
            file.save(tmp.name)
            original_name = file.filename
            temp_files.append({
                "temp_path": tmp.name,
                "original_name": original_name
            })

        print("### SSE connection started ###")

        @stream_with_context
        def generate_events():

            messages = []

            # This is what SSE thread uses
            def push_progress(filename, percent, message):
                messages.append((filename, percent, message))

            def run_bulk_upload():
                try:
                    video_service = VideoService(gcs_service, email_id=email_id)

                    t0 = time.time()
                    total_files = len(temp_files)

                    for idx, temp_path in enumerate(temp_files):
                        filename = temp_path["original_name"]
                        seller_id = seller_ids[idx]

                        # Announce start of file
                        push_progress(filename, 0, f"📁 Starting upload for {filename}")

                        # This callback is passed to upload_and_store_video
                        def wrapped_progress_callback(fn, percent, msg, *,
                                                      idx=idx, total_files=total_files, f=filename):
                            """
                            Upload callback from video_service:
                                fn = filename passed inside upload_and_store_video (ignored)
                                percent = 0–100 inside that video
                                msg = step message

                            We map:
                                0–100% internal → 0–90% total file progress
                                Then add 10% * file-index for multi-file combined progress
                            """
                            scaled = int((percent * 0.9) + ((idx / total_files) * 10))
                            push_progress(f, scaled, msg)

                        # Perform actual upload
                        result = video_service.upload_and_store_video(
                            local_path=temp_path['temp_path'],
                            seller_id=seller_id,
                            inspector_id=inspector_id,
                            status="passed",
                            new_hashes=generate_video_fingerprints(temp_path['temp_path']),
                            progress_callback=wrapped_progress_callback,
                            original_filename=filename
                        )

                        # 100% done for that file
                        push_progress(filename, 100, f"✅ Completed upload for {filename}")
                        messages.append(("file_end", json.dumps(result), filename))

                    # Finished all files → log
                    total_upload_time = time.time() - t0
                    VideoService.save_serial_upload_log(
                        email_id=email_id,
                        filenames=[(f['original_name']) for f in temp_files],
                        total_time_seconds=total_upload_time
                    )

                    # Cleanup temp files
                    clean_res = video_service.cleanup_all_temp_files()
                    messages.append(("end", json.dumps({"cleanup_results": clean_res}), None))

                except Exception as e:
                    messages.append((None, 0, f"❌ Error: {str(e)}"))

            # Background thread
            thread = threading.Thread(target=run_bulk_upload)
            thread.start()

            # Stream messages live
            while thread.is_alive() or messages:
                while messages:
                    filename, percent, msg = messages.pop(0)

                    if percent == "end":
                        yield f"event: end\ndata: {msg}\n\n"
                    elif percent == "file_end":
                        yield f"event: file_end\ndata: {msg}\n\n"
                    else:
                        data = json.dumps({
                            "percent": percent,
                            "message": msg,
                            "file": filename,
                        })
                        yield f"data: {data}\n\n"

                time.sleep(0.2)

            yield "event: close\ndata: {}\n\n"

        return Response(generate_events(), mimetype="text/event-stream")

              

# ===========================
# /video/upload
# ===========================
@video_ns.route("/upload")
class UploadVideo(Resource):
    @video_ns.expect(upload_parser)
    @video_ns.response(200, 'Upload successful')
    @video_ns.response(400, 'Invalid file')
    @video_ns.response(401, 'Unauthorized - Missing or invalid token')
    def post(self):
        """Upload a video file for processing and inspection"""

        #  Used for protecting the endpoint
        decoded_token, err, status = auth_service.verify_firebase_access_token()
        if err:
            return err, status  # Stop if token invalid

        # Extract email ID from token
        email_id = decoded_token.get("email", "unknown_user")


        uploaded_file = request.files.get('file')
        if not uploaded_file:
            return {"error": "No file provided"}, 400

        filename = uploaded_file.filename
        content = uploaded_file.read()

        try:
            video_service = VideoService(gcs_service, email_id=email_id)
            result = video_service.inspect(content, filename)
            return result, 200
        except Exception as e:
            return {"error": str(e)}, 500


# ===========================
# /video/detect
# ===========================
@video_ns.route("/detect")
class VideoDetect(Resource):
    @video_ns.expect(upload_parser)
    @video_ns.response(200, 'Logo detection completed')
    @video_ns.response(400, 'Invalid file')
    @video_ns.response(401, 'Unauthorized - Missing or invalid token')
    def post(self):
        """Detect logos, characters, and other elements in the uploaded video"""
        
         #  Used for protecting the endpoint
        decoded_token, err, status = auth_service.verify_firebase_access_token()
        if err:
            return err, status  # Stop if token invalid
        
        # Extract email ID from token
        email_id = decoded_token.get("email", "unknown_user")


        # Get the uploaded file from the request
        uploaded_file = request.files.get('file')
       
        # Get the upload status from the form data 
        upload_status = request.form.get("status")

        # Check if the file is provided
        if not uploaded_file:
            return {"error": "No file provided"}, 400

        temp_path = None
        try:
            file_bytes = uploaded_file.read()           # Read file bytes for processing
            uploaded_file.seek(0)                       # Reset stream position after reading
            original_name = uploaded_file.filename      # Get original filename

            try:
                with tempfile.NamedTemporaryFile(delete=False, suffix=".mp4") as temp:
                    uploaded_file.save(temp.name)
                    temp_path = temp.name
            except Exception as e:
                pipeline_logger.log_exception(email_id, step="NamedTemporaryFile", exc=e)   # Log the exception for future debugging purposes
                return {"error": str(e)}, 500

            video_service = VideoService(gcs_service, email_id=email_id)
            
            # Run logo detection using the video service
            result = video_service.run_detections(
                temp_path,
                original_name=original_name,
                file_bytes=file_bytes,
                upload_status=upload_status,  # Pass the status to the service
                email_id=email_id
            )
            return result, 200
        except Exception as e:
            return {"error": str(e)}, 500

# ===========================
# /video/frames/<frame_filename>
# ===========================
# This is to serve individual frames extracted from the currently uploaded video for later review in the frontend
@video_ns.route("/frames/<string:frame_filename>")
class ServeFrame(Resource):
    @video_ns.response(200, "Frame served successfully")
    @video_ns.response(404, "Frame not found")
    @video_ns.response(401, "Unauthorized - Missing or invalid token")
    def get(self, frame_filename):
        """
        Serve a single frame image from the latest uploaded video.
        """

        # Serve the frame
        return send_from_directory("video_frames", frame_filename)



# ===========================
# /video/check-resolution (disabled)
# ===========================
#@video_ns.route("/check-resolution")
class VideoCheckResolution(Resource):
    @video_ns.expect(upload_parser)
    @video_ns.response(200, 'Checking successful')
    @video_ns.response(400, 'Invalid file')
    def post(self):
        """Check the true resolution of a video file"""

        # Get the uploaded file from the request
        uploaded_file = request.files.get('file')

        # Check if the file is provided and has a valid filename
        if not uploaded_file or uploaded_file.filename == '':
            return {"error": "No valid file provided"}, 400

        # Secure the filename and create necessary directories
        filename = secure_filename(uploaded_file.filename)
        os.makedirs("uploads", exist_ok=True)
        os.makedirs("converted", exist_ok=True)

        # Define input and output paths
        input_path = os.path.join("uploads", filename)

        # Save the uploaded file to a temporary location
        uploaded_file.save(input_path)

        return self.check_resolution(input_path)

    def check_resolution(self, video_path):
        """Check the resolution of the video at the given path"""
        
         #  Used for protecting the endpoint
        decoded_token, err, status = auth_service.verify_firebase_access_token()
        if err:
            return err, status  # Stop if token invalid
        
        # Extract email ID from token
        email_id = decoded_token.get("email", "unknown_user")
        
        try:
            video_service = VideoService(gcs_service, email_id=email_id)
            resolution, error = video_service.get_video_resolution(video_path)
            if error:
                return {"status": "Fail", "error": error}, 500

            width, height = resolution
            return {
                "status": "Success",
                "video_path": video_path,
                "resolution": f"{width}x{height}",
                "width": width,
                "height": height,
                "quality": f"{height}p"
            }, 200
        except Exception as e:
            return {"status": "Fail", "error": str(e)}, 500
    
        
# ===========================
# /video/test-sse (disabled)
# ===========================
#@video_ns.route("/test-sse")
class VideoTestSSE(Resource):
    @video_ns.response(200, 'SSE stream started')
    def get(self):
        """Stream simulated progress updates for testing Server-Sent Events (SSE)."""

        @stream_with_context
        def generate_events():
            steps = [
                (5, "Initializing"),
                (20, "Reading file"),
                (40, "Uploading to GCS"),
                (65, "Generating resized version"),
                (85, "Storing metadata"),
                (100, "✅ Saving completed successfully"),
            ]

            for percent, message in steps:
                data = json.dumps({"percent": percent, "message": message})
                yield f"data: {data}\n\n"
                time.sleep(3)  # simulate delay

            # Explicitly signal the end of the stream
            yield "event: end\ndata: {}\n\n"

        return Response(generate_events(), mimetype="text/event-stream")
