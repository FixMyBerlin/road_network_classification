"""Pick Mapillary images spread along a predicted road line."""

QUALITY_TO_SMOOTHNESS = {
    1: "excellent",
    2: "good",
    3: "intermediate",
    4: "bad",
    5: "very_bad",
}

SMOOTHNESS_ALIASES = {
    "very_good": "excellent",
    "horrible": "very_bad",
    "very_horrible": "very_bad",
    "impassable": "very_bad",
}


def smoothness_from_quality(quali_pred):
    if quali_pred is None:
        return None
    rounded = int(round(float(quali_pred)))
    rounded = min(5, max(1, rounded))
    return QUALITY_TO_SMOOTHNESS[rounded]


def normalize_smoothness(value):
    if value is None:
        return None
    return SMOOTHNESS_ALIASES.get(value, value)


def surface_match(pred, osm_surface, osm_surface_clean):
    if not osm_surface:
        return "osm_missing"
    if osm_surface == pred:
        return "same"
    if osm_surface_clean == pred:
        return "osm_finer"
    return "differs"


def smoothness_match(pred_smoothness, osm_smoothness):
    osm = normalize_smoothness(osm_smoothness)
    if not osm:
        return "osm_missing"
    if osm == pred_smoothness:
        return "same"
    return "differs"


def sample_targets(length_m):
    """Positions along the line, as fractions from the start.

    On a line of at least 20 m, 25/50/75% are more than 5 m apart.
    On a shorter line that is still longer than 15 m, sample 5 m in from
    each end plus the midpoint. Otherwise use the middle only.
    """
    if length_m is None:
        return [("50", 0.5)]
    length_m = float(length_m)
    if length_m >= 20:
        return [("25", 0.25), ("50", 0.5), ("75", 0.75)]
    if length_m >= 15:
        inset = 5.0 / length_m
        return [("25", inset), ("50", 0.5), ("75", 1.0 - inset)]
    return [("50", 0.5)]


def pick_line_images(images, length_m):
    """Pick distinct images nearest the sample positions.

    images: list of dicts with img_id and frac (0 at the start, 1 at the end).
    Returns a list of (label, image) in position order.
    """
    if not images:
        return []
    targets = sample_targets(length_m)
    used = set()
    picks = []
    for label, target in targets:
        remaining = [img for img in images if img["img_id"] not in used]
        if not remaining:
            break
        chosen = min(
            remaining, key=lambda img: (abs(img["frac"] - target), str(img["img_id"]))
        )
        used.add(chosen["img_id"])
        picks.append((label, chosen))
    return picks


def mapillary_url(img_id):
    return f"https://www.mapillary.com/app/?pKey={img_id}&focus=photo"
