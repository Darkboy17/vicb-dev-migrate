import os
import re
import json
import tempfile
from google.cloud import storage
from dotenv import load_dotenv
from datetime import datetime

load_dotenv()

#===========================
# ProcessingLogService for fetching and analyzing logs
#===========================
class ProcessingLogService:
    """
    Service class for fetching and analyzing processing logs stored in Google Cloud Storage.
    """

    # Initialize with GCS bucket name
    def __init__(self, bucket_name=None):
        self.bucket_name = bucket_name or os.environ.get("GCS_PROCESSING_LOGS_BUCKET_NAME")
        self.client = storage.Client()


    # Fetch logs from GCS for a specific emailID
    def fetch_logs_from_gcs(self, filename: str, email_id: str) -> list:
        """
        Fetch logs for a specific emailID from the GCS bucket.
        """
        bucket = self.client.bucket(self.bucket_name)

        # Sanitize email for safe path usage
        safe_email = re.sub(r'[^a-zA-Z0-9._-]', '_', email_id)
        folder_prefix = f"logs/{safe_email}/"
        blob_path = f"{folder_prefix}{filename}"
        blob = bucket.blob(blob_path)
        
        # Check if folder name equivalent to email exists in the bucket
        # ✅ Check if folder exists
        blobs = list(self.client.list_blobs(self.bucket_name, prefix=folder_prefix, max_results=1))
        if not blobs:
            print(f"⚠️ The email: {email_id} does not exist in the bucket yet.")
            raise ValueError(f"The email: {email_id} does not exist in the bucket yet.")


        with tempfile.NamedTemporaryFile(delete=False) as temp_file:
            blob.download_to_filename(temp_file.name)
            temp_file.seek(0)
            try:
                data = json.load(temp_file)
            except json.JSONDecodeError as e:
                print(f"⚠️ Invalid JSON format in {blob_path}: {e}")
                return []

        return data


    # Get top K processing times for a user
    def get_top_processing_times(self, email_id: str, top_k: int = 5) -> list:
        """
        Fetches user's processing log from GCS and returns top_k videos with the largest total processing time.
        """
        if top_k <= 0:
            raise ValueError("top_k must be a positive integer")
        
        # Sanitize email for safe path usage
        safe_email = re.sub(r'[^a-zA-Z0-9._-]', '_', email_id)
        
        # Construct GCS path
        folder_prefix = f"logs/{safe_email}/"
        gcs_path = f"{folder_prefix}processing_time.json"
        bucket = self.client.bucket(self.bucket_name)
        blob = bucket.blob(gcs_path)

        # Check if folder name equivalent to email exists in the bucket
        blobs = list(self.client.list_blobs(self.bucket_name, prefix=folder_prefix, max_results=1))
        if not blobs:
            print(f"⚠️ The email: {email_id} does not exist in the bucket yet.")
            raise ValueError(f"The email: {email_id} does not exist in the bucket yet.")

        # Download and parse the JSON log file
        file_content = blob.download_as_text()
        try:
            data = json.loads(file_content)
        except json.JSONDecodeError as e:
            print(f"⚠️ Invalid JSON format in GCS log: {e}")
            return []

        # Handle new hierarchical structure { "email_id": [ {...}, {...} ] }
        entries = data.get(email_id, [])

        def parse_time(time_str: str) -> int:
            """Convert 'Xm Ys' into total seconds."""
            if not time_str:
                return 0
            mins, secs = 0, 0
            parts = time_str.split()
            for p in parts:
                if p.endswith("m"):
                    mins = int(p[:-1])
                elif p.endswith("s"):
                    secs = int(p[:-1])
            return mins * 60 + secs

        processed_entries = []
        for e in entries:
            total_time_str = e.get("processing_times", {}).get("total_pipeline_time", "0m 0s")
            processed_entries.append({
                "filename": e.get("filename"),
                "timestamp": e.get("timestamp"),
                "processing_time": total_time_str,
                "total_seconds": parse_time(total_time_str)
            })

        # Sort by total processing time (descending)
        top_entries = sorted(processed_entries, key=lambda x: x["total_seconds"], reverse=True)[:top_k]

        return [
            {
                "filename": x["filename"],
                "timestamp": x["timestamp"],
                "processing_time": x["processing_time"]
            }
            for x in top_entries
        ]


    # Helper to get log path
    def _get_log_path(self, email):
        safe_email = email.replace("@", "_at_").replace(".", "_")
        return os.path.join("pipeline_error_logs/", f"{safe_email}_errors.json")


    # Fetch error logs for a specific emailID and optional date filter
    def get_errors(self, emailID, date=None):
        safe_email = emailID.replace("@", "_at_").replace(".", "_")
        log_file = os.path.join("pipeline_error_logs/", f"{safe_email}_errors.json")

        # If file doesn't exist → empty logs
        if not os.path.exists(log_file):
            print(f"No log file found for {emailID} at {log_file}")
            return []

        # Read JSON
        with open(log_file, "r", encoding="utf-8") as f:
            try:
                data = json.load(f)
            except json.JSONDecodeError:
                return []


        # Ensure structure exists
        if not isinstance(data, dict):
            return []

        logs = data.get(emailID, [])
        
        print(f"Fetched {len(logs)} log entries for {emailID}")

        if not isinstance(logs, list):
            return []

        # Filter by date (YYYY-MM-DD)
        if date:
            logs = [
                entry for entry in logs
                if isinstance(entry, dict) and entry.get("timestamp", "").startswith(date)
            ]

        return logs



#===========================
# PipelineLogger for logging errors locally
#===========================
class PipelineLogger:
    
    """    Logger class to log pipeline errors into local JSON files.    """
    
    # Directory to store error logs
    def __init__(self, log_dir="pipeline_error_logs"):
        self.log_dir = log_dir
        os.makedirs(log_dir, exist_ok=True)


    # Decorator to log errors from pipeline functions
    def log_pipeline_errors(self, email_id):
        def decorator(func):
            def wrapper(*args, **kwargs):
                try:
                    return func(*args, **kwargs)

                except Exception as e:
                    safe_email = email_id.replace("@", "_at_").replace(".", "_")
                    log_file = os.path.join(self.log_dir, f"{safe_email}_errors.json")

                    os.makedirs(self.log_dir, exist_ok=True)

                    new_entry = {
                        "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                        "function": func.__name__,
                        "error": str(e),
                    }

                    # Load file or initialize
                    if os.path.exists(log_file):
                        with open(log_file, "r", encoding="utf-8") as f:
                            try:
                                data = json.load(f)
                            except json.JSONDecodeError:
                                data = {}
                    else:
                        data = {}

                    # Ensure email key exists
                    if email_id not in data:
                        data[email_id] = []

                    # Append new error
                    data[email_id].append(new_entry)

                    # Save back
                    with open(log_file, "w", encoding="utf-8") as f:
                        json.dump(data, f, indent=4)

                    print(f"⚠️ Logged error from {func.__name__}: {e}")
                    raise
            return wrapper
        return decorator


    # Helper to save error log
    def _save_error_log(self, path, entry):
        """Append to or create local JSON error log."""
        if os.path.exists(path):
            with open(path, "r+", encoding="utf-8") as f:
                try:
                    data = json.load(f)
                except json.JSONDecodeError:
                    data = []
                data.append(entry)
                f.seek(0)
                json.dump(data, f, indent=4, ensure_ascii=False)
                f.truncate()
        else:
            with open(path, "w", encoding="utf-8") as f:
                json.dump([entry], f, indent=4, ensure_ascii=False)


    # Log an exception for a given email and function
    def log_exception(self, email_id: str, function: str, exc: Exception):
        safe_email = email_id.replace("@", "_at_").replace(".", "_")
        log_file = os.path.join(self.log_dir, f"{safe_email}_errors.json")
        os.makedirs(self.log_dir, exist_ok=True)

        log_entry = {
            "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "function": function,
            "error": str(exc),
        }

        data = []
        if os.path.exists(log_file):
            with open(log_file, "r", encoding="utf-8") as f:
                try:
                    data = json.load(f)
                except json.JSONDecodeError:
                    data = []

        data.append(log_entry)
        with open(log_file, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=4)
