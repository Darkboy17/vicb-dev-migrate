import cv2
import numpy as np
import matplotlib.pyplot as plt
from collections import Counter
from matplotlib import colors as mcolors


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


def detect_borders_auto(
        image_path,
        min_thickness=2,
        max_thickness=100,
        color_tolerance=30,
        solidity_threshold=0.9,
        max_impurity_classes=3,
        colors_to_omit=None
    ):
    """
    Detect uniform-colored borders with solidity + impurity check.
    A border is accepted only if its dominant color is solid enough,
    and the remaining impurity pixels are not too diverse.
    """

    def _get_dominant_color(region):
        """Quantize + find most common color."""
        pixels = region.reshape(-1, 3)
        pixels = (pixels // 16) * 16
        most_common = Counter(map(tuple, pixels)).most_common(1)[0][0]
        return tuple(int(c) for c in most_common)

    def _compute_solidity(region, ref_color):
        """Return solidity (ratio of ref_color pixels to all)."""
        diff = np.linalg.norm(region.astype(np.int16) - ref_color, axis=2)
        mask = diff < color_tolerance
        return np.mean(mask)

    def _impurity_check(region, dominant_color):
        """Check if impurity is too diverse to be a border."""
        pixels = region.reshape(-1, 3)
        pixels_q = (pixels // 16) * 16
        counts = Counter(map(tuple, pixels_q))

        total = sum(counts.values())
        dominant_count = counts.get(dominant_color, 0)
        other_counts = total - dominant_count

        if other_counts == 0:
            return False  # perfectly solid → fine

        distinct_others = len([c for c in counts if c != dominant_color])
        return distinct_others > max_impurity_classes  # True = too diverse → reject

    img = cv2.imread(image_path)
    if img is None:
        raise ValueError(f"Could not read image at {image_path}")
    h, w, _ = img.shape

    borders = {"top": 0, "bottom": 0, "left": 0, "right": 0}
    colors = {"top": None, "bottom": None, "left": None, "right": None}

    # --- Top ---
    ref_color = _get_dominant_color(img[0:min_thickness*2, :, :])
    for y in range(max_thickness):
        row = img[y:y+1, :, :]
        if _compute_solidity(row, ref_color) < solidity_threshold:
            break
        if _impurity_check(row, ref_color):
            break
        borders["top"] += 1
    if borders["top"] >= min_thickness:
        colors["top"] = ref_color

    # --- Bottom ---
    ref_color = _get_dominant_color(img[h-min_thickness*2:h, :, :])
    for y in range(h-1, h-max_thickness-1, -1):
        row = img[y:y+1, :, :]
        if _compute_solidity(row, ref_color) < solidity_threshold:
            break
        if _impurity_check(row, ref_color):
            break
        borders["bottom"] += 1
    if borders["bottom"] >= min_thickness:
        colors["bottom"] = ref_color

    # --- Left ---
    ref_color = _get_dominant_color(img[:, 0:min_thickness*2, :])
    for x in range(max_thickness):
        col = img[:, x:x+1, :]
        if _compute_solidity(col, ref_color) < solidity_threshold:
            break
        if _impurity_check(col, ref_color):
            break
        borders["left"] += 1
    if borders["left"] >= min_thickness:
        colors["left"] = ref_color

    # --- Right ---
    ref_color = _get_dominant_color(img[:, w-min_thickness*2:w, :])
    for x in range(w-1, w-max_thickness-1, -1):
        col = img[:, x:x+1, :]
        if _compute_solidity(col, ref_color) < solidity_threshold:
            break
        if _impurity_check(col, ref_color):
            break
        borders["right"] += 1
    if borders["right"] >= min_thickness:
        colors["right"] = ref_color

    result = {}
    for side in ["top", "bottom", "left", "right"]:
        bgr = colors[side]
        if bgr is not None:
            rgb = (bgr[2], bgr[1], bgr[0])
            result[side] = {"thickness": borders[side], "rgb": rgb}
        else:
            result[side] = {"thickness": 0, "rgb": None}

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
        
# Example usage
if __name__ == "__main__":
    img_path = "frame_0030.jpg"
    # Check if the image has a black background
    if is_black_background(img_path):
        print("The image has a black background.")
        exit(0)
    else:
        print("The image does not have a black background.")
    info = detect_borders_auto(
        img_path,
        min_thickness=1,
        max_thickness=100,
        color_tolerance=30,
        colors_to_omit=[],
        solidity_threshold=0.7  # Added solidity threshold in example usage
    )

    print("\nDetected Borders (in px and RGB values):")
    for side, data in info.items():
        print(f"{side}: {data['thickness']}px color {rgb_to_friendly_name(data['rgb']) if data['rgb'] else 'N/A'} {data['rgb']}")