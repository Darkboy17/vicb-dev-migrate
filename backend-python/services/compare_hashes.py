import os
from imagehash import hex_to_hash
from services.gcs_service import GCSService


# Compare new video hashes against old video hashes using Hamming distance.
def compare_fingerprints(seller_id, new_hashes, old_hashes_dict, similarity_threshold=0.65, video_hashes=None):
    """
    Compare new vs old fingerprints and return best matches.
    Calculates continuous similarity for each frame and decides duplicates based on threshold.

    Args:
        seller_id: str|int
        new_hashes: list of str (new video frame hashes)
        old_hashes_dict: dict {old_video_id: [hashes]}
        similarity_threshold: float, threshold for duplicate decision

    Returns:
        is_duplicate: bool
        match_ratio: float (average similarity across all new frames)
        matched_pairs: list of dicts:
            [{"new_frame_index": i, "old_video_id": vid, "old_frame_index": j,
              "similarity": s, "old_video_url": url}, ...]
    """
    if not old_hashes_dict:
        return False, 0.0, []

    matched_pairs = []
    total_frames = len(new_hashes)
    best_similarities = []  # store best similarity per new frame

    for new_idx, new_hash in enumerate(new_hashes):
        best_similarity = 0.0
        best_pair = None

        for old_video_id, old_hashes in old_hashes_dict.items():
            for old_idx, old_hash in enumerate(old_hashes):
                # Using hex_to_hash from your reference for exact similarity
                distance = hex_to_hash(new_hash) - hex_to_hash(old_hash)
                similarity = 1 - (distance / 64)
                
                if similarity > best_similarity:
                    from services.video_service import VideoService # Lazy import to avoid circular dependency
                    best_similarity = similarity
                    normalize_similarity = VideoService.normalize_similarity(round(similarity, 3))
                    threshold = VideoService.normalize_similarity(0.76) # Normalized threshold for 0.76 similarity ~ 31.428571428571427
                    best_pair = {
                        "new_frame_index": new_idx,
                        "old_video_id": old_video_id,
                        "old_frame_index": old_idx,
                        "old_video_url": fetch_frame_urls_from_GCS(seller_id, old_video_id, video_hashes[old_video_id], old_idx),    # This is still error-prone, needs checking immediately.
                        "new_video_url": f"http://localhost:7000/api/video/frames/frame_{new_idx+1:04d}.jpg",
                        "similarity": round((normalize_similarity), 2) if normalize_similarity > threshold else 0.0
                    }

        best_similarities.append(best_similarity)
        if best_pair:
            matched_pairs.append(best_pair)

    # Match ratio = average similarity across all new frames
    match_ratio = sum(best_similarities) / total_frames if total_frames else 0.0
    is_duplicate = match_ratio >= similarity_threshold

    return is_duplicate, match_ratio, matched_pairs






def hamming_distance(hash1_hex, hash2_hex):
    """
    Calculate the Hamming distance between two image hashes in hexadecimal format.
    """
    hash1 = hex_to_hash(hash1_hex)
    hash2 = hex_to_hash(hash2_hex)
    return (hash1 - hash2)


def fetch_frame_urls_from_GCS(seller_id, old_video_id, video_hash, old_idx):
    """
    Return the GCS URL of a single frame from a previous video.
    """
    frame_filename = f"frame_{old_idx+1:04d}.jpg"
    frame_path = f"{seller_id}/{old_video_id}/{video_hash}/frames/{frame_filename}"
    return GCSService.get_public_gcs_url("video_inspection_conveyor_belt_dev", frame_path)
