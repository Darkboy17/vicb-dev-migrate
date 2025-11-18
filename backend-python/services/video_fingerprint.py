import imagehash
import shutil
import cv2
import os

from services.universal_detector_service import UniversalDetector
from PIL import Image

@staticmethod
def generate_video_fingerprints(video_path: str) -> list[tuple[float, str]]:
    
    """
    Extract frames from the video (using FFmpeg helper) and compute perceptual hashes.
    Returns a list of (timestamp, hash) tuples.
    """

    # Step 1: Extract frames using FFmpeg
    frame_paths = UniversalDetector.extract_frames(video_path)

    frame_hashes = []
    try:
        for i, frame_path in enumerate(frame_paths):
            # Step 2: Open each extracted frame
            with Image.open(frame_path) as img:
                phash = imagehash.phash(img)

            # Step 3: Approximate timestamp — 1 frame per second
            timestamp = float(i)  # since fps=1

            frame_hashes.append((timestamp, str(phash)))

    finally:
        # Step 4: Clean up extracted frame files and directory
        output_dir = os.path.dirname(frame_paths[0]) if frame_paths else None
        if output_dir and os.path.exists(output_dir):
            shutil.rmtree(output_dir, ignore_errors=True)

    return frame_hashes
