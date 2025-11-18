import imagehash

def hex_to_hash(hex_str: str):
    """Convert a hex string back into an ImageHash object."""
    return imagehash.hex_to_hash(hex_str)

def compare_fingerprints(new_hashes, old_hashes, similarity_threshold=0.8):
    """
    Compare new video hashes against old video hashes using Hamming distance.
    Returns:
      (is_duplicate: bool, match_ratio: float)
    """
    total = len(new_hashes)
    if total == 0 or len(old_hashes) == 0:
        return (False, 0.0)

    similarities = []

    # Compute similarity for each new_hash against all old_hashes
    for new_hash in new_hashes:
        best_similarity = 0.0
        for old_hash in old_hashes:
            distance = hex_to_hash(new_hash) - hex_to_hash(old_hash)
            similarity = 1 - (distance / 64)
            best_similarity = max(best_similarity, similarity)
        similarities.append(best_similarity)

    # ✅ Match ratio is average similarity — independent of threshold
    match_ratio = sum(similarities) / total

    # Duplicate decision based on threshold
    is_duplicate = match_ratio >= similarity_threshold
    return (is_duplicate, match_ratio)


# ---- Paste your actual hashes here ----
old_hashes = [
    'd32aac9ccb716329', 'd32aac9ccb716329', 'd32aac9ccb716329', 'd32aac9ccb716329', 'd32aac9ccb716329', 'd32aac9ccb716329', 'd32aac9ccb716329', 'd32aac9ecb716129', 'd32aac9ccb716329', 'd32aac9ccb716329', 'd32aac9ccb716329'
]

new_hashes = [
    (0.0, 'b5c5435b2e2c3a33'), (1.0, 'b5c5435b2e2c3a33'), (2.0, 'fff74050222f3a2a'), (3.0, 'df7f60d4308b0bc8'), (4.0, 'df7f60d4308b0bc8'), (5.0, 'df7f60d4308b0bc8'), (6.0, 'a840d57d3bbd2da0'), (7.0, 'a840d53d3bbcad32'), (8.0, 'aa50d13d2bbcad32'), (9.0, 'ea40d57f3ea8a922'), (10.0, '8800d97f3fada934'), (11.0, 'a8084d76376db43e'), (12.0, 'ac097e3239f53a23'), (13.0, 'a80b7d3737e03626'), (14.0, '8b1e7b7574e1302c'), (15.0, 'c2222d3536b63eba'), (16.0, '820a3d3fb4f0dac3'), (17.0, '820a3f3f34b0fad2'), (18.0, 'a20a3d3536b69cd3'), (19.0, '8008bd3ff6f0f8c2'), (20.0, 'ca22b53d71f2d6c0')
]

n = [hash for _, hash in new_hashes]

# ---- Run comparison ----
is_dup, ratio = compare_fingerprints(n, old_hashes, similarity_threshold=0.8)
print(f"✅ Duplicate Detected: {is_dup}")
print(f"📊 Match Ratio: {ratio:.2f}")