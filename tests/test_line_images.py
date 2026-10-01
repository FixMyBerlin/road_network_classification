from modules.line_images import (
    pick_line_images,
    sample_targets,
    smoothness_match,
    surface_match,
)


def test_long_line_uses_quarter_marks():
    assert sample_targets(531) == [("25", 0.25), ("50", 0.5), ("75", 0.75)]


def test_medium_line_insets_five_meters():
    assert sample_targets(16) == [("25", 5 / 16), ("50", 0.5), ("75", 1 - 5 / 16)]


def test_pick_is_distinct_and_nearest():
    images = [
        {"img_id": "a", "frac": 0.1},
        {"img_id": "b", "frac": 0.4},
        {"img_id": "c", "frac": 0.8},
    ]
    picks = pick_line_images(images, 100)
    assert [img["img_id"] for _, img in picks] == ["a", "b", "c"]


def test_surface_and_smoothness_match():
    assert surface_match("unpaved", "ground", "unpaved") == "osm_finer"
    assert surface_match("asphalt", "asphalt", "asphalt") == "same"
    assert surface_match("asphalt", None, None) == "osm_missing"
    assert smoothness_match("intermediate", "intermediate") == "same"
    assert smoothness_match("good", "horrible") == "differs"
    assert smoothness_match("very_bad", "horrible") == "same"
