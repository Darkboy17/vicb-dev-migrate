from google.cloud import storage
from datetime import timedelta
from dotenv import load_dotenv
import os


# Load environment variables from .env file
load_dotenv()


# A service to handle Google Cloud Storage operations
class GCSService:

    # Initialize the GCSService with required environment variables
    def __init__(self, bucket_name: str = None):

        # Load required env vars
        credentials_path = os.environ.get("GOOGLE_APPLICATION_CREDENTIALS")
        default_bucket = os.environ.get("GCS_BUCKET_NAME")

        # Validate environment variables
        if not credentials_path:
            raise EnvironmentError("GOOGLE_APPLICATION_CREDENTIALS is not set in environment variables")

        # Use provided bucket name or fallback
        self.bucket_name = bucket_name or default_bucket
        if not self.bucket_name:
            raise EnvironmentError("No GCS bucket name provided or set in environment variables")

        # Initialize GCS client
        self.storage_client = storage.Client.from_service_account_json(credentials_path)

    @staticmethod
    def get_public_gcs_url(bucket_name: str, destination: str) -> str:
        """
        Returns the full public GCS URL:
        https://storage.googleapis.com/<bucket_name>/<destination>
        """
        return f"https://storage.googleapis.com/{bucket_name.strip()}/{destination.strip()}"


    def get_gcs_url(self, gcs_path: str) -> str:
        return f"https://storage.googleapis.com/{self.bucket_name}/{gcs_path.strip()}"


    # Upload a file to Google Cloud Storage and return a signed URL
    def upload_file(self, local_path: str, destination: str) -> str:

        # Get bucket and upload the file
        bucket = self.storage_client.bucket(self.bucket_name)

        # Check if the bucket exists
        blob = bucket.blob(destination)

        # Set cache control to prevent caching issues
        blob.cache_control = "no-cache, max-age=0"
        
        # Upload the file with increased timeout
        blob.upload_from_filename(local_path, timeout=600) # Increase timeout for large files to 10 minutes
        
        # Make the blob publicly accessible
        blob.patch()

        # Return signed URL instead of public URL
        url = blob.generate_signed_url(version="v4", expiration=timedelta(hours=1))
        
        return url


    # Fetch a file from Google Cloud Storage and return its contents as text
    def get_file(self, gcs_path: str) -> str:
        """
        Fetch and return the contents of a file from GCS as text.
        Args:
            gcs_path (str): The path inside the bucket (e.g., "logs/user123/processing_time.json")
        Returns:
            str: The file's contents as text, or None if not found.
        """
        try:
            bucket = self.storage_client.bucket(self.bucket_name)
            blob = bucket.blob(gcs_path)
            if not blob.exists():
                print(f"⚠️ File not found in GCS: {gcs_path}")
                return None
            return blob.download_as_text()
        except Exception as e:
            print(f"⚠️ Failed to fetch file from GCS ({gcs_path}): {e}")
            return None
   
   
    # List and return signed URLs for all frames of a video stored in GCS     
    def list_frame_urls(self, video_hash: str) -> list[str]:
        """
        List and return signed URLs for all frames under <video_hash>/frames/ in GCS.
        
        Args:
            video_hash (str): The unique hash or folder name of the video.
            
        Returns:
            list[str]: A list of signed URLs (valid for 1 hour each).
        """
        try:
            bucket = self.storage_client.bucket(self.bucket_name)
            prefix = f"{video_hash}/frames/"  # ✅ Matches your GCS structure
            blobs = bucket.list_blobs(prefix=prefix)

            frame_urls = []
            for blob in blobs:
                # Only include image-like files
                if blob.name.lower().endswith((".jpg", ".jpeg", ".png")):
                    url = blob.generate_signed_url(version="v4", expiration=timedelta(hours=1))
                    frame_urls.append(url)

            # Try to sort frames numerically by filename (if numbered)
            frame_urls.sort(
                key=lambda x: int(os.path.basename(x).split("_")[-1].split(".")[0])
                if "_" in os.path.basename(x)
                else 0
            )

            return frame_urls

        except Exception as e:
            print(f"⚠️ Failed to list frame URLs for {video_hash}: {e}")
            return []

    @staticmethod
    def list_files(bucket_name, folder_path):
        """
        Returns list of all objects under folder_path in the bucket.
        """
        client = storage.Client()
        bucket = client.bucket(bucket_name)
        blobs = list(bucket.list_blobs(prefix=folder_path))
        return [blob.name for blob in blobs]

    def list_all_files(self, prefix):
        """List all files in a bucket that start with a given prefix."""
        from google.cloud import storage
        blobs = self.storage_client.list_blobs(self.bucket_name, prefix=prefix)
        return [blob.name for blob in blobs]


    @staticmethod
    def get_public_object_url(object_path, bucket_name):
        """
        Converts GCS object path to public HTTPS URL.
        """
        return f"https://storage.googleapis.com/{bucket_name}/{object_path}"
