"""Cut regular (perspective) views out of a 360° equirectangular photo."""

import math

import numpy as np
from PIL import Image

# view name -> yaw in degrees, relative to the center of the 360° photo
PANO_VIEWS = {"front": 0, "right": 90, "back": 180, "left": 270}


def is_equirectangular(img):
    """Mapillary 360° photos come as 2:1 equirectangular images."""
    width, height = img.size
    return width == 2 * height


def perspective_view(img, yaw_deg, pitch_deg=0.0, fov_deg=90.0, size=(1024, 768)):
    """Render the view of a regular camera that looks at yaw/pitch inside the 360° photo.

    yaw 0 is the center of the photo, positive turns right. Negative pitch looks down.
    """
    pano = np.asarray(img.convert("RGB"))
    pano_h, pano_w = pano.shape[:2]
    out_w, out_h = size
    focal = (out_w / 2) / math.tan(math.radians(fov_deg) / 2)

    xs, ys = np.meshgrid(
        np.arange(out_w) - (out_w - 1) / 2, np.arange(out_h) - (out_h - 1) / 2
    )
    # camera rays: x right, y down, z forward
    rays = np.stack([xs, ys, np.full_like(xs, focal)], axis=-1)
    rays /= np.linalg.norm(rays, axis=-1, keepdims=True)

    pitch, yaw = math.radians(pitch_deg), math.radians(yaw_deg)
    rot_pitch = np.array(
        [
            [1, 0, 0],
            [0, math.cos(pitch), -math.sin(pitch)],
            [0, math.sin(pitch), math.cos(pitch)],
        ]
    )
    rot_yaw = np.array(
        [
            [math.cos(yaw), 0, math.sin(yaw)],
            [0, 1, 0],
            [-math.sin(yaw), 0, math.cos(yaw)],
        ]
    )
    rays = rays @ (rot_yaw @ rot_pitch).T

    lon = np.arctan2(rays[..., 0], rays[..., 2])
    lat = np.arcsin(np.clip(rays[..., 1], -1, 1))
    px = ((lon / (2 * math.pi) + 0.5) * pano_w).astype(int) % pano_w
    py = np.clip(((lat / math.pi + 0.5) * pano_h).astype(int), 0, pano_h - 1)
    return Image.fromarray(pano[py, px])
