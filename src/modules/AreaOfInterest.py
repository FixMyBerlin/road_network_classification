import json
import logging
import os
import sys
from datetime import datetime
from pathlib import Path

import mercantile
import numpy as np

# local modules
src_dir = Path(os.path.abspath(__file__)).parent.parent
sys.path.append(str(src_dir))
from tqdm import tqdm

import constants as const
from modules.line_images import (
    mapillary_url,
    pick_line_images,
    smoothness_from_quality,
    smoothness_match,
    surface_match,
)


class AreaOfInterest:
    """The area of interest, defined by a bounding box, that the surface is classified for."""

    def __init__(self, config: dict):
        """
        Initializes an AreaOfInterest instance.

        Args:
            config (dict): Configuration dictionary containing the following keys:
                - name (str): The name of the area of interest (aoi).
                - run (str): The run identifier, if different variations are tested.
                - minLon (float): The minimum longitude of the bounding box (in EPSG:4326).
                - minLat (float): The minimum latitude of the bounding box (in EPSG:4326).
                - maxLon (float): The maximum longitude of the bounding box (in EPSG:4326).
                - maxLat (float): The maximum latitude of the bounding box (in EPSG:4326).
                - proj_crs (int): Which projected CRS to use for computations.
                - img_size (str): The size of the image for Mapillary download.
                - dist_from_road (int): The distance from the road to consider for image selection.
                - min_road_length (int, optional): Minimum road length.
                - segment_length (int, optional): Length of subsegments for aggregation algorithm.
                - segments_per_group (int, optional): Number of segments per group.
                - additional_id_column (str, optional): Additional column to use as an ID for custom road networks. Defaults to None.
        """

        # TODO: verify config inputs
        self.config = config

        self.name = config.get("name")
        self.run = config.get("run", None)
        self.minLon = config.get("minLon")
        self.minLat = config.get("minLat")
        self.maxLon = config.get("maxLon")
        self.maxLat = config.get("maxLat")
        self.proj_crs = config.get("proj_crs")

        # img variables
        self.img_size = config.get("img_size", "thumb_1024_url")
        self.userid = config.get(
            "userid", False
        )  # only limited to a specific user id? TODO: implement
        self.use_pano = config.get(
            "use_pano", False
        )  # exclude panoramic images # TODO: implement inclusion
        self.dist_from_road = config.get("dist_from_road")

        # road network variables
        self.min_road_length = config.get("min_road_length")
        self.segment_length = config.get("segment_length")
        self.segments_per_group = config.get("segments_per_group", None)
        self.min_captured_at = config.get("min_captured_at", None)
        self.max_images = config.get("max_images", None)

        # customizations
        self.additional_id_column = config.get("additional_id_column", None)
        self.query_params = self._get_query_params()

    def _get_query_params(self):
        additional_id_column = (
            f"{self.additional_id_column},"
            if self.additional_id_column is not None
            else ""
        )  # add comma
        grouping_ids = f"{additional_id_column}id,part_id,group_num"
        additional_ways_id_column = (
            f"ways.{additional_id_column}" if additional_id_column != "" else ""
        )
        # if segments_per_group is None, then the eval groups are the entire length of the road segment,
        # # i.e., all subsegments have group_num 1
        group_num = (
            "0"
            if self.segments_per_group == None
            else f"segment_number / {self.segments_per_group}"
        )

        return {
            "name": self.name,
            "bbox0": self.minLon,
            "bbox1": self.minLat,
            "bbox2": self.maxLon,
            "bbox3": self.maxLat,
            "crs": self.proj_crs,
            "dist_from_road": self.dist_from_road,
            "additional_id_column": additional_id_column,
            "additional_ways_id_column": additional_ways_id_column,
            "grouping_ids": grouping_ids,
            "segment_length": self.segment_length,
            "group_num": group_num,
            "segments_per_group": self.segments_per_group,
            "min_road_length": self.min_road_length,
        }

    def get_and_write_img_metadata(self, mi, db):
        # get all relevant tile ids
        db.execute_sql_query(const.SQL_CREATE_IMG_METADATA_TABLE, self.query_params)

        tiles = list(
            mercantile.tiles(
                self.minLon, self.minLat, self.maxLon, self.maxLat, const.ZOOM
            )
        )

        for i in tqdm(range(0, len(tiles))):
            # TODO: parallellize?
            tile = tiles[i]
            header, output = mi.metadata_in_tile(tile)
            rows = np.array(output)
            if len(rows) == 0:
                continue
            rows = rows[
                (rows[:, header.index("lon")].astype(float) >= self.minLon)
                & (rows[:, header.index("lon")].astype(float) <= self.maxLon)
                & (rows[:, header.index("lat")].astype(float) >= self.minLat)
                & (rows[:, header.index("lat")].astype(float) <= self.maxLat)
            ]
            if not self.use_pano and len(rows) > 0:
                rows = rows[rows[:, header.index("is_pano")] == "False"]
            if self.userid and len(rows) > 0:
                rows = rows[rows[:, header.index("creator_id")] == self.userid]
            if len(rows) > 0:
                db.add_rows_to_table(f"{self.name}_img_metadata", header, rows)
        db.execute_sql_query(const.SQL_ADD_GEOM_COLUMN, self.query_params)

        table = f"{self.name}_img_metadata"
        if self.min_captured_at is not None:
            min_ts = datetime.fromisoformat(self.min_captured_at)
            min_ms = int(min_ts.timestamp() * 1000)
            before = db.execute_sql_query(
                f"SELECT COUNT(*) FROM {table};",
                is_file=False,
                get_response=True,
            )[0][0]
            db.execute_sql_query(
                f"DELETE FROM {table} WHERE captured_at < {min_ms};",
                is_file=False,
            )
            after = db.execute_sql_query(
                f"SELECT COUNT(*) FROM {table};",
                is_file=False,
                get_response=True,
            )[0][0]
            logging.info(
                f"min_captured_at filter ({self.min_captured_at}): {before} -> {after} images"
            )

        if self.max_images is not None:
            before = db.execute_sql_query(
                f"SELECT COUNT(*) FROM {table};",
                is_file=False,
                get_response=True,
            )[0][0]
            if before > self.max_images:
                db.execute_sql_query(
                    f"""DELETE FROM {table}
                        WHERE img_id NOT IN (
                            SELECT img_id FROM (
                                SELECT img_id FROM {table}
                                ORDER BY captured_at DESC
                                LIMIT {int(self.max_images)}
                            ) keepers
                        );""",
                    is_file=False,
                )
                after = db.execute_sql_query(
                    f"SELECT COUNT(*) FROM {table};",
                    is_file=False,
                    get_response=True,
                )[0][0]
                logging.info(
                    f"max_images cap ({self.max_images}): {before} -> {after} images"
                )
            else:
                logging.info(
                    f"max_images cap ({self.max_images}): {before} images (no trim needed)"
                )

    def classify_images(self, mi, db, md):
        img_ids = db.img_ids_from_dbtable(f"{self.name}_img_metadata")
        if db.table_exists(f"{self.name}_img_classifications"):
            existing_img_ids = db.img_ids_from_dbtable(
                f"{self.name}_img_classifications"
            )
            logging.info(f"existing classified images: {len(existing_img_ids)}")
            img_ids = list(set(img_ids) - set(existing_img_ids))

        db.execute_sql_query(const.SQL_PREP_MODEL_RESULT, self.query_params)

        missing_images_count = 0
        for i in tqdm(
            range(0, len(img_ids), md.batch_size),
            desc=f"Download and classify {len(img_ids)} images",
        ):
            j = min(i + md.batch_size, len(img_ids))

            img_data = mi.query_imgs(
                img_ids[i:j],
                self.img_size,
            )
            # filter out none here
            successful_img_ids = []
            successful_img_data = []

            for idx, img in enumerate(img_data):
                if img is not None:
                    successful_img_ids.append(img_ids[i + idx])
                    successful_img_data.append(img)

            model_output = md.batch_classifications(successful_img_data)

            # add img_id to model_output
            # start = time.time()
            value_list = [
                [img_id] + mo for img_id, mo in zip(successful_img_ids, model_output)
            ]
            header = [
                "img_id",
                "road_type_pred",
                "road_type_prob",
                "type_pred",
                "type_class_prob",
                "quality_pred",
            ]
            db.add_rows_to_table(f"{self.name}_img_classifications", header, value_list)
            # print(f"db insert {time.time() - start}")
            failed_count = len(img_ids[i:j]) - len(successful_img_data)
            if failed_count > 0:
                logging.warning(f"Failed to download {failed_count} images in batch {i // md.batch_size + 1}")
                missing_images_count += failed_count
        if missing_images_count > 0:
            logging.info(f"Failed to download {missing_images_count} images in total")

    def imgs_to_shapefile(self, db, output_path):
        query = f"""
        DROP TABLE IF EXISTS temp_imgs;
        SELECT meta.img_id, to_timestamp((meta.captured_at ) / 1000) as date, cl.road_type_pred as roadt_pred, 
        cl.road_type_prob as roadt_prob, cl.type_pred, cl.type_class_prob as type_prob, cl.quality_pred as quali_pred,
        meta.geom
		INTO TABLE temp_imgs
	    FROM {self.name}_img_metadata meta 
	    JOIN {self.name}_img_classifications cl 
	    ON meta.img_id=cl.img_id;"""
        db.execute_sql_query(query, is_file=False)
        db.table_to_shapefile("temp_imgs", output_path)
        db.execute_sql_query("DROP TABLE temp_imgs;", is_file=False)

    def road_network_to_shapefile(self, db, output_path, with_osm_groundtruth):
        db.execute_sql_query(const.SQL_CLEAN_SURFACE, self.query_params)

        columns = """gp.id, gp.part_id, gp.group_num, 
                        gp.type_pred, gp.conf_score, 
                        gp.quali_pred, 
                        gp.n_imgs, gp.min_date, gp.max_date, 
                        gp.road_type, gp.geometry"""
        if with_osm_groundtruth:
            columns += ", ws.surface_clean as osm_surf, ws.smoothness as osm_smooth"

        query = f"""
        DROP TABLE IF EXISTS temp_rn;
        SELECT {columns}
		INTO TABLE temp_rn
	    FROM {self.name}_group_predictions gp 
	    JOIN {self.name}_way_selection ws 
	    ON gp.id=ws.id;"""
        db.execute_sql_query(query, is_file=False)
        db.table_to_shapefile("temp_rn", output_path)
        db.execute_sql_query("DROP TABLE temp_rn;", is_file=False)

    def road_network_to_geojson(self, db, output_path):
        """GeoJSON for Placemark: predicted lines, OSM tags, and photos along the line."""
        db.execute_sql_query(const.SQL_CLEAN_SURFACE, self.query_params)
        name = self.name
        lines = db.execute_sql_query(
            f"""
            SELECT gp.id, gp.part_id, gp.group_num, gp.type_pred, gp.conf_score,
                   gp.quali_pred, gp.n_imgs, gp.min_date, gp.max_date, gp.road_type,
                   ST_AsGeoJSON(gp.geometry) AS geojson,
                   ST_Length(ST_LineMerge(ST_Transform(gp.geometry, 3035))) AS length_m,
                   ws.highway, ws.surface AS osm_surface, ws.smoothness AS osm_smoothness,
                   ws.surface_clean AS osm_surface_clean,
                   ways.tags->'name' AS osm_name,
                   ways.tstamp AS osm_tstamp
            FROM {name}_group_predictions gp
            JOIN {name}_way_selection ws ON gp.id = ws.id
            LEFT JOIN ways ON ways.id = gp.id
            WHERE gp.type_pred IS NOT NULL
            """,
            is_file=False,
            get_response=True,
        )
        images = db.execute_sql_query(
            f"""
            SELECT s.way_id, s.part_id, s.group_num, s.img_id, s.captured_at,
                   s.type_pred, s.quality_pred,
                   ST_LineLocatePoint(
                       ST_LineMerge(ST_Transform(gp.geometry, 3035)),
                       ST_ClosestPoint(ST_LineMerge(ST_Transform(gp.geometry, 3035)), s.geom)
                   ) AS frac
            FROM {name}_img_selection s
            JOIN {name}_group_predictions gp
              ON gp.id = s.way_id AND gp.part_id = s.part_id AND gp.group_num = s.group_num
            WHERE gp.type_pred IS NOT NULL
              AND s.type_pred = gp.type_pred
              AND s.geom IS NOT NULL
              AND GeometryType(ST_LineMerge(ST_Transform(gp.geometry, 3035))) = 'LINESTRING'
            """,
            is_file=False,
            get_response=True,
        )
        by_line = {}
        for img in images:
            if img["frac"] is None:
                continue
            key = (img["way_id"], img["part_id"], img["group_num"])
            by_line.setdefault(key, []).append(
                {
                    "img_id": img["img_id"],
                    "frac": float(img["frac"]),
                    "captured_at": img["captured_at"],
                    "quality_pred": img["quality_pred"],
                }
            )

        features = []
        for line in lines:
            key = (line["id"], line["part_id"], line["group_num"])
            pred_smooth = smoothness_from_quality(line["quali_pred"])
            props = {
                "name": f"way/{line['id']} {line['road_type'] or ''}".strip(),
                "osm_id": f"way/{line['id']}",
                "part_id": line["part_id"],
                "road_type": line["road_type"],
                "highway": line["highway"],
                "osm_name": line["osm_name"],
                "pred_surface": line["type_pred"],
                "pred_smoothness": pred_smooth,
                "quali_pred": None if line["quali_pred"] is None else round(float(line["quali_pred"]), 3),
                "conf_score": None if line["conf_score"] is None else round(float(line["conf_score"]), 3),
                "n_imgs": None if line["n_imgs"] is None else int(line["n_imgs"]),
                "min_date": _iso(line["min_date"]),
                "max_date": _iso(line["max_date"]),
                "osm_surface": line["osm_surface"],
                "osm_surface_class": line["osm_surface_clean"],
                "osm_smoothness": line["osm_smoothness"],
                "osm_tstamp": _iso(line["osm_tstamp"]),
                "surface_match": surface_match(
                    line["type_pred"], line["osm_surface"], line["osm_surface_clean"]
                ),
                "smoothness_match": smoothness_match(pred_smooth, line["osm_smoothness"]),
                "length_m": None if line["length_m"] is None else round(float(line["length_m"]), 1),
            }
            picks = pick_line_images(by_line.get(key, []), line["length_m"])
            urls = []
            for label, img in picks:
                props[f"img_{label}"] = str(img["img_id"])
                props[f"img_{label}_url"] = mapillary_url(img["img_id"])
                urls.append(f"{label}% {mapillary_url(img['img_id'])}")
            props["img_ids"] = ", ".join(str(img["img_id"]) for _, img in picks)
            props["description"] = (
                f"pred {line['type_pred']} / {pred_smooth} "
                f"(OSM {line['osm_surface'] or '—'} / {line['osm_smoothness'] or '—'}, "
                f"surface {props['surface_match']}, smoothness {props['smoothness_match']})\n"
                + "\n".join(urls)
            )
            features.append(
                {
                    "type": "Feature",
                    "id": f"way/{line['id']}/{line['part_id']}",
                    "properties": props,
                    "geometry": json.loads(line["geojson"]),
                }
            )

        collection = {"type": "FeatureCollection", "features": features}
        output_path = Path(output_path)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(json.dumps(collection, ensure_ascii=False, indent=2))
        logging.info(f"Wrote {len(features)} lines to {output_path}.")


def _iso(value):
    if value is None:
        return None
    if hasattr(value, "isoformat"):
        return value.isoformat()
    return str(value)
