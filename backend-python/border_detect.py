import cv2
import numpy as np
import matplotlib.pyplot as plt
from collections import Counter
from matplotlib import colors as mcolors
import webcolors
from colour import Color

# matplotlib includes hundreds of named colors
ALL_COLORS = {name: mcolors.to_rgb(name) for name in mcolors.CSS4_COLORS}


def rgb_to_perceptually_closest_name(requested_colour):
    """Use HSL for better perceptual color matching"""
    from colorsys import rgb_to_hls
    
    min_distance = float("inf")
    closest_name = None
    
    r1, g1, b1 = [x/255.0 for x in requested_colour]
    h1, l1, s1 = rgb_to_hls(r1, g1, b1)
    
    for name in webcolors.names("css3"):
        r_c, g_c, b_c = webcolors.name_to_rgb(name)
        r2, g2, b2 = [x/255.0 for x in (r_c, g_c, b_c)]
        h2, l2, s2 = rgb_to_hls(r2, g2, b2)
        
        # Weighted distance in HSL space (more perceptual)
        distance = (5 * (h1 - h2)) ** 2 + (l1 - l2) ** 2 + (2 * (s1 - s2)) ** 2
        
        if distance < min_distance:
            min_distance = distance
            closest_name = name
    
    return closest_name


def rgb_to_closest_name(requested_colour):
    """Use a more comprehensive color naming approach"""
    r, g, b = [x/255.0 for x in requested_colour]  # Normalize to 0-1
    c = Color(rgb=(r, g, b))
    
    # This gives you access to more color naming capabilities
    # You might need to implement your own mapping to a larger color name database
    return c
  
         
def _get_dominant_color_rgb(region, bins=16):
    """Return dominant color as RGB tuple (0..255). Region is BGR (cv2 image)."""
    if region is None or region.size == 0:
        return None
    pixels = region.reshape(-1, 3)
    pixels = (pixels // bins) * bins
    counts = Counter(map(tuple, pixels))
    dominant_bgr = np.array(counts.most_common(1)[0][0], dtype=np.int32)  # BGR
    dominant_rgb = dominant_bgr[::-1]  # convert to RGB
    return dominant_rgb.astype(int)


def _calculate_solidity_rgb(region, dominant_rgb, tolerance=30):
    """Compute fraction of pixels in `region` within `tolerance` of dominant RGB."""
    if region is None or region.size == 0 or dominant_rgb is None:
        return 0.0
    # convert region to RGB for distance calc
    region_rgb = region[..., ::-1].astype(int)
    diff = np.abs(region_rgb - dominant_rgb.reshape((1, 1, 3)))
    mask = np.all(diff <= tolerance, axis=-1)
    return float(np.sum(mask)) / mask.size


def _scan_border_any_color(img, side="left", part_size=5, solidity_threshold=0.9, min_border=0):
    """
    Scan strips from edge inward and return raw detected border info:
      - thickness (px)
      - dominant_rgb (tuple) and solidity
      - pos (index of content boundary: for left/top it's thickness, for right/bottom it's pos)
    """
    h, w = img.shape[:2]
    last_dom = None
    last_sol = 0.0

    # helper to extract strip safely
    def extract_strip(pos):
        if side == "left":
            return img[:, pos:pos + part_size]
        if side == "right":
            return img[:, pos - part_size:pos]
        if side == "top":
            return img[pos:pos + part_size, :]
        if side == "bottom":
            return img[pos - part_size:pos, :]
        raise ValueError("invalid side")

    if side == "left":
        pos = 0
        while True:
            if pos + part_size > w - min_border:
                break
            strip = extract_strip(pos)
            dom = _get_dominant_color_rgb(strip)
            sol = _calculate_solidity_rgb(strip, dom)
            if sol >= solidity_threshold:
                last_dom, last_sol = dom, sol
                pos += part_size
            else:
                break
        thickness = pos
        pos_index = pos  # content starts at pos

    elif side == "right":
        pos = w
        while True:
            if pos - part_size < min_border:
                break
            strip = extract_strip(pos)
            dom = _get_dominant_color_rgb(strip)
            sol = _calculate_solidity_rgb(strip, dom)
            if sol >= solidity_threshold:
                last_dom, last_sol = dom, sol
                pos -= part_size
            else:
                break
        thickness = w - pos
        pos_index = pos

    elif side == "top":
        pos = 0
        while True:
            if pos + part_size > h - min_border:
                break
            strip = extract_strip(pos)
            dom = _get_dominant_color_rgb(strip)
            sol = _calculate_solidity_rgb(strip, dom)
            if sol >= solidity_threshold:
                last_dom, last_sol = dom, sol
                pos += part_size
            else:
                break
        thickness = pos
        pos_index = pos

    elif side == "bottom":
        pos = h
        while True:
            if pos - part_size < min_border:
                break
            strip = extract_strip(pos)
            dom = _get_dominant_color_rgb(strip)
            sol = _calculate_solidity_rgb(strip, dom)
            if sol >= solidity_threshold:
                last_dom, last_sol = dom, sol
                pos -= part_size
            else:
                break
        thickness = h - pos
        pos_index = pos

    else:
        raise ValueError("side must be left/right/top/bottom")

    return {
        "side": side,
        "thickness": int(thickness),
        "dominant_rgb": tuple(int(x) for x in last_dom) if last_dom is not None else None,
        "solidity": round(float(last_sol), 4),
        "pos": int(pos_index)
    }


def _evaluate_border(info, img,
                     max_thickness_ratio=0.15,
                     color_diff_thresh=30.0,
                     edge_strength_thresh=10.0,
                     min_thickness_pixels=3,
                     inner_sample_pixels=30):
    """
    Decide whether a raw detected border is a true border or likely background.
    Returns updated info with:
      - is_border (bool)
      - color_distance (float)
      - edge_strength (float)
      - reason (str)
      - final_color_rgb (tuple or None)
      - color_name (friendly CSS4 name or None)
    """
    h, w = img.shape[:2]
    side = info["side"]
    thickness = info["thickness"]
    dom = info["dominant_rgb"]
    solidity = info["solidity"]
    pos = info["pos"]

    result = dict(info)  # copy

    # default rejects
    result.update({
        "is_border": False,
        "color_distance": None,
        "edge_strength": 0.0,
        "reason": "no border detected",
        "final_color_rgb": None,
        "color_name": None
    })

    if thickness <= 0 or dom is None:
        result["reason"] = "no detected uniform strip"
        return result

    # 1) thickness relative test
    if side in ("left", "right"):
        ratio = thickness / float(w)
        inner_len = w
    else:
        ratio = thickness / float(h)
        inner_len = h

    # 2) sample inner adjacent region (to compare color)
    sample = max(3, min(inner_sample_pixels, inner_len - thickness))  # ensure room to sample
    inner_dom = None
    color_dist = 0.0
    if sample > 0:
        if side == "left":
            start, end = thickness, min(w, thickness + sample)
            inner_region = img[:, start:end] if end > start else None
        elif side == "right":
            start, end = max(0, pos - sample), pos
            inner_region = img[:, start:end] if end > start else None
        elif side == "top":
            start, end = thickness, min(h, thickness + sample)
            inner_region = img[start:end, :] if end > start else None
        else:  # bottom
            start, end = max(0, pos - sample), pos
            inner_region = img[start:end, :] if end > start else None

        if inner_region is not None and inner_region.size > 0:
            inner_dom = _get_dominant_color_rgb(inner_region)

    if inner_dom is not None and dom is not None:
        color_dist = float(np.linalg.norm(np.array(dom, dtype=float) - np.array(inner_dom, dtype=float)))

    # 3) edge strength: Sobel across boundary
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY).astype(np.float32)
    if side in ("left", "right"):
        sobel = cv2.Sobel(gray, cv2.CV_64F, 1, 0, ksize=3)
        roi = sobel[:, max(0, pos - 3):min(w, pos + 3)]
    else:
        sobel = cv2.Sobel(gray, cv2.CV_64F, 0, 1, ksize=3)
        roi = sobel[max(0, pos - 3):min(h, pos + 3), :]
    edge_strength = float(np.mean(np.abs(roi))) if roi.size > 0 else 0.0

    # decide
    accept = False
    reasons = []

    if thickness <= min_thickness_pixels:
        accept = True
        reasons.append("very thin (auto-accept)")
    if ratio <= max_thickness_ratio:
        if color_dist >= color_diff_thresh:
            accept = True
            reasons.append(f"color-dist {color_dist:.1f} >= {color_diff_thresh}")
        if edge_strength >= edge_strength_thresh:
            accept = True
            reasons.append(f"edge {edge_strength:.1f} >= {edge_strength_thresh}")
        if not (color_dist >= color_diff_thresh or edge_strength >= edge_strength_thresh):
            reasons.append("small color-dist and weak edge -> looks continuous with interior")
    else:
        reasons.append(f"thickness ratio {ratio:.3f} > {max_thickness_ratio} (too thick)")

    # map RGB → friendly color name (always define it)
    friendly_name = None
    if dom is not None:
        friendly_name = rgb_to_perceptually_closest_name(tuple(int(x) for x in dom))

    result.update({
        "color_distance": round(color_dist, 3),
        "edge_strength": round(edge_strength, 3),
        "is_border": bool(accept),
        "reason": "; ".join(reasons),
        "final_color_rgb": tuple(int(x) for x in dom) if accept else None,
        "color_name": friendly_name if accept else None
    })
    return result


def detect_borders_with_rejection(img,
                                  part_size=5,
                                  solidity_threshold=0.9,
                                  min_border=0,
                                  max_thickness_ratio=0.15,
                                  color_diff_thresh=30.0,
                                  edge_strength_thresh=10.0,
                                  min_thickness_pixels=3,
                                  inner_sample_pixels=30):
    """
    Detect borders, then evaluate/possibly reject ones that are likely background.
    Returns: dict of results for each side and cropped image.
    """
    raw = {}
    for side in ["left", "right", "top", "bottom"]:
        raw[side] = _scan_border_any_color(img, side, part_size, solidity_threshold, min_border)

    results = {}
    for side, info in raw.items():
        results[side] = _evaluate_border(info, img,
                                         max_thickness_ratio=max_thickness_ratio,
                                         color_diff_thresh=color_diff_thresh,
                                         edge_strength_thresh=edge_strength_thresh,
                                         min_thickness_pixels=min_thickness_pixels,
                                         inner_sample_pixels=inner_sample_pixels)

    # compute crop box using accepted borders only; if rejected, treat thickness as 0
    h, w = img.shape[:2]
    left_th = results["left"]["final_color_rgb"] is not None and results["left"]["is_border"]
    left = results["left"]["thickness"] if left_th else 0
    right_th = results["right"]["final_color_rgb"] is not None and results["right"]["is_border"]
    right = w - results["right"]["thickness"] if right_th else w
    top_th = results["top"]["final_color_rgb"] is not None and results["top"]["is_border"]
    top = results["top"]["thickness"] if top_th else 0
    bottom_th = results["bottom"]["final_color_rgb"] is not None and results["bottom"]["is_border"]
    bottom = h - results["bottom"]["thickness"] if bottom_th else h

    # Clamp crop
    left = max(0, min(left, w - 1))
    right = max(left + 1, min(right, w))
    top = max(0, min(top, h - 1))
    bottom = max(top + 1, min(bottom, h))

    cropped = img[top:bottom, left:right].copy()
    return results, cropped


def is_uniform_color(img, threshold=0.9, bins=16):
    """
    Check if the image is mostly (threshold) one color.
    - img: BGR image (cv2)
    - threshold: fraction of pixels that must be the same color
    - bins: quantization to reduce noise (16 recommended)
    
    Returns True if the image is mostly one color, False otherwise.
    """
    if img is None or img.size == 0:
        return False

    pixels = img.reshape(-1, 3)
    pixels = (pixels // bins) * bins  # quantize to reduce unique colors
    counts = Counter(map(tuple, pixels))
    most_common_count = counts.most_common(1)[0][1]
    total_pixels = pixels.shape[0]
    
    if most_common_count / total_pixels >= threshold:
        return True
    return False


# -------------------- Usage / Visualization --------------------
if __name__ == "__main__":
    image_path = "frame_0002.jpg"
    out_path = "crop_rejected.png"
    img = cv2.imread(image_path)
    if is_uniform_color(img, threshold=0.9):
        print("Image is >90% one color → skipping border detection")
        exit(0)
    else:       
        results, cropped = detect_borders_with_rejection(img,
                                                     part_size=1,
                                                     solidity_threshold=0.95,  # strict per-strip uniformity
                                                     max_thickness_ratio=0.10,
                                                     color_diff_thresh=140.0,
                                                     edge_strength_thresh=65.0,
                                                     min_thickness_pixels=1,
                                                     inner_sample_pixels=30)

    # print results
    for side, r in results.items():
        color_name = r.get("color_name", "N/A")
        print(
            f"{side.capitalize()} -> "
            f"thickness={r.get('thickness', 0)} px, "
            f"dominant={r.get('final_color_rgb', None)} ({color_name}), "
            f"solidity={r.get('solidity', 0.0)}, "
            f"color_distance={r.get('color_distance', 0.0)}, "
            f"edge_strength={r.get('edge_strength', 0.0)}, "
            f"is_border={r.get('is_border', False)}, "
            f"reason={r.get('reason', '')}"
        )

    # visualization
    h, w = img.shape[:2]
    fig, ax = plt.subplots(1, 2, figsize=(14, 7))
    ax[0].imshow(cv2.cvtColor(img, cv2.COLOR_BGR2RGB))
    ax[0].axis("off")
    ax[0].set_title("Original (detected borders)")

    # draw lines and labels
    for side, r in results.items():
        accepted = r["is_border"]
        thickness = r["thickness"]
        color = None
        if accepted and r["final_color_rgb"] is not None:
            color = tuple(np.array(r["final_color_rgb"]) / 255.0)  # matplotlib accepts normalized RGB
        # default line colors
        line_color = 'lime' if accepted else 'red'  # green = accepted, magenta = rejected

        if side == "left":
            x = thickness if accepted else 0
            ax[0].axvline(x=x, color=line_color, linewidth=2)
            ax[0].text(x + 4, h // 2, f"L {thickness}px {r['final_color_rgb']} S={r['solidity']} {'(OK)' if accepted else '(REJ)'}",
                       color=line_color, rotation=90, va='center', fontsize=9)
        elif side == "right":
            x = w - thickness if accepted else w
            ax[0].axvline(x=x, color=line_color, linewidth=2)
            ax[0].text(x - 4, h // 2, f"R {thickness}px {r['final_color_rgb']} S={r['solidity']} {'(OK)' if accepted else '(REJ)'}",
                       color=line_color, rotation=270, va='center', fontsize=9)
        elif side == "top":
            y = thickness if accepted else 0
            ax[0].axhline(y=y, color=line_color, linewidth=2)
            ax[0].text(w // 2, y + 8, f"T {thickness}px {r['final_color_rgb']} S={r['solidity']} {'(OK)' if accepted else '(REJ)'}",
                       color=line_color, ha='center', fontsize=9)
        else:  # bottom
            y = h - thickness if accepted else h
            ax[0].axhline(y=y, color=line_color, linewidth=2)
            ax[0].text(w // 2, y - 8, f"B {thickness}px {r['final_color_rgb']} S={r['solidity']} {'(OK)' if accepted else '(REJ)'}",
                       color=line_color, ha='center', fontsize=9)

    ax[1].imshow(cv2.cvtColor(cropped, cv2.COLOR_BGR2RGB))
    ax[1].axis("off")
    ax[1].set_title(f"Cropped -> {cropped.shape[1]}×{cropped.shape[0]}")
    plt.tight_layout()
    plt.show()
    cv2.imwrite(out_path, cropped)
