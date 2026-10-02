import os
import sys
from pathlib import Path

from PIL import Image

root_dir = Path(os.path.abspath(__file__)).parent.parent
sys.path.append(str(root_dir))
from src.modules.AreaOfInterest import _view_rank
from src.modules.pano import is_equirectangular, perspective_view


def striped_pano():
    """Equirectangular image: left half red (behind-left to center), right half blue."""
    img = Image.new("RGB", (400, 200), (255, 0, 0))
    img.paste((0, 0, 255), (200, 0, 400, 200))
    return img


def test_is_equirectangular():
    assert is_equirectangular(Image.new("RGB", (2048, 1024)))
    assert not is_equirectangular(Image.new("RGB", (1024, 768)))


def test_perspective_view_looks_where_yaw_points():
    pano = striped_pano()
    right = perspective_view(pano, 90, size=(40, 30))
    left = perspective_view(pano, -90, size=(40, 30))
    assert right.size == (40, 30)
    assert right.getpixel((20, 15)) == (0, 0, 255)
    assert left.getpixel((20, 15)) == (255, 0, 0)


def test_view_rank_prefers_view_with_a_road():
    no_street = ["2_1_no_focus_no_street__2_1_all", 0.99, "asphalt", 0.9, 2.0]
    road = ["1_1_road__1_1_road_general", 0.6, "asphalt", 0.9, 2.0]
    surer_road = ["1_2_bicycle__1_2_lane", 0.9, "asphalt", 0.9, 2.0]
    assert max([no_street, road], key=_view_rank) == road
    assert max([road, surer_road], key=_view_rank) == surer_road
