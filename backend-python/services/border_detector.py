from concurrent.futures import ProcessPoolExecutor, as_completed
from collections import Counter
from colorsys import rgb_to_hls
import numpy as np
import webcolors
import cv2


# Top-level function for parallel processing
def _process_single_frame(args):
    """
    Unpack arguments and process a single frame.
    This function is top-level for ProcessPoolExecutor pickling.
    """
    (frame_path, idx, part_size, solidity_threshold, min_border, 
     max_thickness_ratio, color_diff_thresh, edge_strength_thresh, 
     min_thickness_pixels, inner_sample_pixels, colors_to_omit, 
     uniform_fail_thresh) = args
    
    # Replicate all the nested functions from the original method
    def rgb_to_perceptually_closest_name(requested_colour):
        """Use HSL for better perceptual color matching"""
        min_distance = float("inf")
        closest_name = None
        
        # Convert RGB to HSL
        r1, g1, b1 = [x/255.0 for x in requested_colour]
        h1, l1, s1 = rgb_to_hls(r1, g1, b1)
        
        # Compare to all CSS3 named colors
        for name in webcolors.names("css3"):
            r_c, g_c, b_c = webcolors.name_to_rgb(name)
            r2, g2, b2 = [x/255.0 for x in (r_c, g_c, b_c)]
            h2, l2, s2 = rgb_to_hls(r2, g2, b2)
            
            # Weighted distance in HSL space (more perceptual)
            distance = (5 * (h1 - h2)) ** 2 + (l1 - l2) ** 2 + (2 * (s1 - s2)) ** 2
            
            # Find closest
            if distance < min_distance:
                min_distance = distance
                closest_name = name
        
        return closest_name

    # For getting dominant color and solidity
    def _get_dominant_color_rgb(region, bins=16):
        """Return dominant color as RGB tuple (0..255). Region is BGR (cv2 image)."""
        
        # if empty region
        if region is None or region.size == 0:
            return None
        
        pixels = region.reshape(-1, 3)
        pixels = (pixels // bins) * bins
        counts = Counter(map(tuple, pixels))
        dominant_bgr = np.array(counts.most_common(1)[0][0], dtype=np.int32)
        dominant_rgb = dominant_bgr[::-1]
        return dominant_rgb.astype(int)

    # Calculate solidity of dominant color
    def _calculate_solidity_rgb(region, dominant_rgb, tolerance=30):
        """Compute fraction of pixels in `region` within `tolerance` of dominant RGB."""
        
        if region is None or region.size == 0 or dominant_rgb is None:
            return 0.0
        
        region_rgb = region[..., ::-1].astype(int)
        diff = np.abs(region_rgb - dominant_rgb.reshape((1, 1, 3)))
        mask = np.all(diff <= tolerance, axis=-1)
        return float(np.sum(mask)) / mask.size

    # Scan colored border from one side
    def _scan_border_any_color(img, side="left", part_size=5, solidity_threshold=0.9, min_border=0):
        """Scan strips from edge inward and return raw detected border info."""
        
        h, w = img.shape[:2]
        last_dom = None
        last_sol = 0.0

        def extract_strip(pos):
            if side == "left": return img[:, pos:pos + part_size]
            if side == "right": return img[:, pos - part_size:pos]
            if side == "top": return img[pos:pos + part_size, :]
            if side == "bottom": return img[pos - part_size:pos, :]
            raise ValueError("invalid side")

        if side == "left":
            pos = 0
            while True:
                if pos + part_size > w - min_border: break
                strip = extract_strip(pos)
                dom = _get_dominant_color_rgb(strip)
                sol = _calculate_solidity_rgb(strip, dom)
                if sol >= solidity_threshold:
                    last_dom, last_sol = dom, sol
                    pos += part_size
                else: break
            thickness, pos_index = pos, pos
        elif side == "right":
            pos = w
            while True:
                if pos - part_size < min_border: break
                strip = extract_strip(pos)
                dom = _get_dominant_color_rgb(strip)
                sol = _calculate_solidity_rgb(strip, dom)
                if sol >= solidity_threshold:
                    last_dom, last_sol = dom, sol
                    pos -= part_size
                else: break
            thickness, pos_index = w - pos, pos
        elif side == "top":
            pos = 0
            while True:
                if pos + part_size > h - min_border: break
                strip = extract_strip(pos)
                dom = _get_dominant_color_rgb(strip)
                sol = _calculate_solidity_rgb(strip, dom)
                if sol >= solidity_threshold:
                    last_dom, last_sol = dom, sol
                    pos += part_size
                else: break
            thickness, pos_index = pos, pos
        elif side == "bottom":
            pos = h
            while True:
                if pos - part_size < min_border: break
                strip = extract_strip(pos)
                dom = _get_dominant_color_rgb(strip)
                sol = _calculate_solidity_rgb(strip, dom)
                if sol >= solidity_threshold:
                    last_dom, last_sol = dom, sol
                    pos -= part_size
                else: break
            thickness, pos_index = h - pos, pos
        else:
            raise ValueError("side must be left/right/top/bottom")

        return {
            "side": side,
            "thickness": int(thickness),
            "dominant_rgb": tuple(int(x) for x in last_dom) if last_dom is not None else None,
            "solidity": round(float(last_sol), 4),
            "pos": int(pos_index)
        }

    # Evaluate if detected border is valid
    def _evaluate_border(info, img,
                        max_thickness_ratio=0.15,
                        color_diff_thresh=30.0,
                        edge_strength_thresh=10.0,
                        min_thickness_pixels=3,
                        inner_sample_pixels=30):
        """Decide whether a raw detected border is a true border or likely background."""
        h, w = img.shape[:2]
        side = info["side"]
        thickness = info["thickness"]
        dom = info["dominant_rgb"]
        solidity = info["solidity"]
        pos = info["pos"]

        result = dict(info)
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

        if side in ("left", "right"):
            ratio = thickness / float(w)
            inner_len = w
        else:
            ratio = thickness / float(h)
            inner_len = h

        sample = max(3, min(inner_sample_pixels, inner_len - thickness))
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
            else:
                start, end = max(0, pos - sample), pos
                inner_region = img[start:end, :] if end > start else None

            if inner_region is not None and inner_region.size > 0:
                inner_dom = _get_dominant_color_rgb(inner_region)

        if inner_dom is not None and dom is not None:
            color_dist = float(np.linalg.norm(np.array(dom, dtype=float) - np.array(inner_dom, dtype=float)))

        gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY).astype(np.float32)
        if side in ("left", "right"):
            sobel = cv2.Sobel(gray, cv2.CV_64F, 1, 0, ksize=3)
            roi = sobel[:, max(0, pos - 3):min(w, pos + 3)]
        else:
            sobel = cv2.Sobel(gray, cv2.CV_64F, 0, 1, ksize=3)
            roi = sobel[max(0, pos - 3):min(h, pos + 3), :]
        edge_strength = float(np.mean(np.abs(roi))) if roi.size > 0 else 0.0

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

        friendly_name = rgb_to_perceptually_closest_name(tuple(int(x) for x in dom)) if dom is not None else None
        result.update({
            "color_distance": round(color_dist, 3),
            "edge_strength": round(edge_strength, 3),
            "is_border": bool(accept),
            "reason": "; ".join(reasons),
            "final_color_rgb": tuple(int(x) for x in dom) if accept else None,
            "color_name": friendly_name if accept else None
        })
        return result

    # Fast reject for uniform color frames
    def is_uniform_color(img, threshold=0.9, bins=16):
        """Check if the image is mostly one color."""
        if img is None or img.size == 0:
            return False
        pixels = img.reshape(-1, 3)
        pixels = (pixels // bins) * bins
        counts = Counter(map(tuple, pixels))
        most_common_count = counts.most_common(1)[0][1]
        total_pixels = pixels.shape[0]
        return most_common_count / total_pixels >= threshold

    # Main processing logic for a single frame
    img = cv2.imread(frame_path)
    if img is None:
        return None

    # Fast reject: uniform color frame
    if is_uniform_color(img, threshold=uniform_fail_thresh):
        return None

    # Scan all sides
    border_info = {}
    for side in ["top", "bottom", "left", "right"]:
        raw = _scan_border_any_color(
            img, side,
            part_size=part_size,
            solidity_threshold=solidity_threshold,
            min_border=min_border
        )
        evaluated = _evaluate_border(
            raw, img,
            max_thickness_ratio=max_thickness_ratio,
            color_diff_thresh=color_diff_thresh,
            edge_strength_thresh=edge_strength_thresh,
            min_thickness_pixels=min_thickness_pixels,
            inner_sample_pixels=inner_sample_pixels
        )
        border_info[side] = evaluated

    # Build description string for detected borders
    border_descriptions = []
    for side in ["top", "bottom", "left", "right"]:
        r = border_info[side]
        if r["is_border"] and r["final_color_rgb"] is not None:
            if r["color_name"] not in colors_to_omit:
                border_descriptions.append(
                    f"{side} ({r['thickness']}px, RGB{r['final_color_rgb']}, {r['color_name']}, "
                    f"{r['solidity']:.0%} solid, dist={r.get('color_distance', 0):.1f}, "
                    f"edge={r.get('edge_strength', 0):.1f}, reason={r.get('reason', '')})"
                )

    # Only return if any borders detected
    if border_descriptions:
        description = {
            "en": f"Border detected @ {idx} secs: {', '.join(border_descriptions)}",
            "ko": f"테두리 감지됨 @ {idx} 초: {', '.join(border_descriptions)}"
        }
        return {"frame": idx, "description": description, "borders": border_info}
    
    return None


class BorderDetector:
    """
    Handles all border detection logic.
    """

    # Initialization
    def __init__(self):
        pass
    
    # Main method to detect borders with rejection logic
    def detect_borders_with_rejection(self, frame_paths,
                                      part_size=5,
                                      solidity_threshold=0.9,
                                      min_border=0,
                                      max_thickness_ratio=0.15,
                                      color_diff_thresh=30.0,
                                      edge_strength_thresh=10.0,
                                      min_thickness_pixels=3,
                                      inner_sample_pixels=30,
                                      colors_to_omit=None,
                                      uniform_fail_thresh=0.9):
        """
        Detect borders with rejection logic across multiple frames using exact script logic.
        """
        if colors_to_omit is None:
            colors_to_omit = []

        detected_borders = []
        total_frames = len(frame_paths)

        # Prepare arguments for parallel processing
        args_list = [
            (frame_path, idx, part_size, solidity_threshold, min_border,
             max_thickness_ratio, color_diff_thresh, edge_strength_thresh,
             min_thickness_pixels, inner_sample_pixels, colors_to_omit, 
             uniform_fail_thresh)
            for idx, frame_path in enumerate(frame_paths)
        ]

        # Process frames in parallel
        with ProcessPoolExecutor() as executor:
            futures = [executor.submit(_process_single_frame, args) for args in args_list]
            for future in as_completed(futures):
                result = future.result()
                if result:
                    detected_borders.append(result)

        # Calculate status and flagged ratio
        frames_with_borders = sum(
            any(side_info["is_border"] for side_info in frame["borders"].values())
            for frame in detected_borders
        )
        
        return {
            "status": "fail" if frames_with_borders > 0 else "pass",
            "reason": f"{len(detected_borders)} frames processed",
            "flagged_ratio": frames_with_borders / total_frames if total_frames > 0 else 0.0,
            "detected_borders": detected_borders,
            "ignored_colors": colors_to_omit
        }