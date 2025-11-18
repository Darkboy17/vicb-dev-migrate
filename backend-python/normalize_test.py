def normalize_similarity( match_ratio, min_base=0.65, max_base=1.0):
            """
            Linearly map match_ratio ∈ [min_base, max_base] → [0, 100].
            Values below min_base become 0, above max_base become 100.
            """
            normalized = (match_ratio - min_base) / (max_base - min_base)
            normalized = max(0.0, min(1.0, normalized))  # Clamp to [0,1]
            return normalized * 100
        
print(normalize_similarity(0.76))