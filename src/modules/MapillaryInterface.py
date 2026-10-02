import concurrent.futures
import io
import logging
import os
import sys
import time
from itertools import repeat
from pathlib import Path

import requests
from PIL import Image
from requests.exceptions import ConnectTimeout
from tqdm import tqdm
from vt2geojson.tools import vt_bytes_to_geojson

# local modules
src_dir = Path(os.path.abspath(__file__)).parent.parent
sys.path.append(str(src_dir))
import constants as const


SERVER_ERROR_RETRIES = 3
DETAIL_FIELDS = "id,quality_score,computed_geometry,computed_compass_angle"
DETAIL_BATCH_SIZE = 50


class MapillaryInterface:
    """Interface for Mapillary API to query image metadata and download images."""

    def __init__(self, mapillary_token, parallel=True, parallel_batch_size=10):
        """Initializes a MapillaryInterface object.
                    Zoom level is defined in constants.py.


        Args:
            mapillary_token (str): Mapillary API token
            parallel (bool, optional): Download images in parallel. Defaults to False.
            parallel_batch_size (int, optional): Number of images to download in parallel. Defaults to 10.
        """
        self.token = mapillary_token
        self.parallel = parallel
        self.parallel_batch_size = parallel_batch_size
        self.bytes_downloaded = 0

    def query_mapillary(
        self, request_url, request_params, request_timeout=10, max_retries=10
    ):
        retries = 0
        while retries < max_retries:
            try:
                response = requests.get(
                    request_url,
                    params=request_params,
                    timeout=request_timeout,
                )
                if response.status_code >= 500 and retries < SERVER_ERROR_RETRIES:
                    # Mapillary answers sporadically with 500; a second try usually works
                    retries += 1
                    time.sleep(2 * retries)
                    continue
                if response.status_code != 200:
                    logging.info(response.status_code)
                    logging.info(response.reason)
                    # logging.info(f"image_id: {img_id}")
                    return None
                else:
                    self.bytes_downloaded += len(response.content)
                    return response
            except ConnectTimeout:
                retries += 1
                wait_time = (2 ** (retries - 1)) * 60
                logging.info(
                    f"Connection timed out. Retrying in {wait_time/60} minutes..."
                )
                time.sleep(wait_time)
            except requests.exceptions.RequestException as e:
                logging.warning(f"Request failed: {e}")
                return None
        return None

    def metadata_in_tile(self, tile):
        """Get metadata for all images within a tile from mapillary (based on https://graph.mapillary.com/:image_id endpoint)
        Args:
            tile(mercantile.Tile): mercantile tile

        Returns:
            tuple(list, list(list))): Metadata of all images within tile, including coordinates, as tuple: first element is list with column names ("header"). Second element is a list of list, each list representing one image.
        """
        header = [
            "img_id",
            "sequence_id",
            "captured_at",
            "compass_angle",
            "is_pano",
            "creator_id",
            "lon",
            "lat",
        ]

        output = list()
        response = self.query_mapillary(
            const.MAPILLARY_TILE_URL.format(
                const.TILE_COVERAGE, int(tile.z), int(tile.x), int(tile.y)
            ),
            {"access_token": self.token},
        )
        if response is None:
            return (header, None)
        else:
            try:
                data = vt_bytes_to_geojson(
                    response.content, tile.x, tile.y, tile.z, layer=const.TILE_LAYER
                )
                # a feature is a point/image
                for feature in data["features"]:
                    output.append(
                        [
                            feature["properties"]["id"],
                            feature["properties"]["sequence_id"],
                            feature["properties"]["captured_at"],
                            feature["properties"]["compass_angle"],
                            feature["properties"]["is_pano"],
                            feature["properties"]["creator_id"],
                            feature["geometry"]["coordinates"][0],
                            feature["geometry"]["coordinates"][1],
                        ]
                    )
                return (header, output)
            except Exception as e:
                logging.warning(f"Invalid response for header {header} with error:\n{e}")
                return (header, None)

    def query_img(self, img_id, img_size):
        response = self.query_mapillary(
            const.MAPILLARY_GRAPH_URL.format(int(img_id)),
            {
                "fields": img_size,
                "access_token": self.token,
            },
        )
        if response is not None:
            try:
                data = response.json()
                if img_size in data:
                    response = self.query_mapillary(data[img_size], {})
                    if response is not None:
                        return Image.open(io.BytesIO(response.content))
                else:
                    logging.info(f"no image size {img_size} for image {img_id}")
            except Exception as e:
                logging.warning(f"Invalid response for image {img_id} with error:\n{e}")
        return None

    def _query_img_details_batch(self, img_ids):
        response = self.query_mapillary(
            const.MAPILLARY_GRAPH_URL.format(""),
            {
                "ids": ",".join(str(img_id) for img_id in img_ids),
                "fields": DETAIL_FIELDS,
                "access_token": self.token,
            },
            request_timeout=60,
        )
        if response is None:
            return []
        rows = []
        for img_id, data in response.json().items():
            lon, lat = (data.get("computed_geometry") or {}).get(
                "coordinates", (None, None)
            )
            rows.append(
                [
                    img_id,
                    data.get("quality_score"),
                    lon,
                    lat,
                    data.get("computed_compass_angle"),
                ]
            )
        return rows

    def query_img_details(self, img_ids):
        """Quality score, processed position and processed compass angle, which the tiles lack.

        Returns:
            tuple(list, list(list)): header and one row per image that Mapillary answered for.
        """
        header = ["img_id", "quality_score", "lon", "lat", "computed_compass_angle"]
        batches = [
            img_ids[i : i + DETAIL_BATCH_SIZE]
            for i in range(0, len(img_ids), DETAIL_BATCH_SIZE)
        ]
        rows = []
        with concurrent.futures.ThreadPoolExecutor(max_workers=4) as executor:
            for batch_rows in tqdm(
                executor.map(self._query_img_details_batch, batches),
                total=len(batches),
                desc=f"Query details of {len(img_ids)} images",
            ):
                rows.extend(batch_rows)
        return header, rows

    def query_imgs(self, img_ids, img_size):
        """Query img content urls for given Mapillary img ids

        Args:
            img_ids (list): img ids to query urls for
            img_size (str): Size of image to download (e.g. thumb_1024_url, thumb_2048_url, thumb_original_url)

        Returns:
            list: img_urls
        """
        imgs = []

        if self.parallel:
            # only download batch_size at a time (otherwise we get connectionErrors with Mapillary)
            if (self.parallel_batch_size is None) or (
                self.parallel_batch_size > len(img_ids)
            ):
                parallel_batch_size = len(img_ids)
            else:
                parallel_batch_size = self.parallel_batch_size

            for i in range(0, len(img_ids), parallel_batch_size):
                with concurrent.futures.ThreadPoolExecutor() as executor:
                    j = min(i + parallel_batch_size, len(img_ids))

                    batch_imgs = list(
                        executor.map(self.query_img, img_ids[i:j], repeat(img_size))
                    )
                    imgs.extend(batch_imgs)

        else:
            for i in tqdm(range(0, len(img_ids))):
                img_id = img_ids[i]
                img = self.query_img(img_id, img_size)
                imgs.append(img)

        #imgs = [item for item in imgs if item is not None]
        return imgs
