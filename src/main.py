import argparse
import json
import logging
import os
import time
from pathlib import Path

## local modules
import constants as const
from modules import AreaOfInterest as aoi
from modules import MapillaryInterface as mi
from modules import Models as md
from modules import SurfaceDatabase as sd


def _load_dotenv(env_path: Path) -> None:
    """Load KEY=VALUE pairs from a .env file into os.environ (no new dependency)."""
    if not env_path.is_file():
        return
    for line in env_path.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


def run_pipeline(args, root_path):
    cg, credentials = get_config(args.configfile, root_path)
    db, aoi, mi, md = setup_pipeline(cg, credentials)
    stats = {"name": aoi.name, "run": aoi.run, "selection": aoi.selection, "passes": []}
    run_start = time.perf_counter()

    has_img_metadata = db.table_exists(f"{aoi.name}_img_metadata")
    if (not has_img_metadata) or args.query_images:
        logging.info(f"query img metadata and store in database {db.dbname}")
        stage_start = time.perf_counter()
        aoi.get_and_write_img_metadata(mi, db)
        stats["metadata_seconds"] = round(time.perf_counter() - stage_start, 1)
        stats["metadata_bytes"] = mi.bytes_downloaded
        stats["images_in_box"] = _count(db, f"{aoi.name}_img_metadata")
    else:
        logging.info(
            "Configured to not query new image metadata. Skip image metadata download."
        )

    has_road_seg_table = db.table_exists(f"{aoi.name}_way_selection")
    if (not has_road_seg_table) or args.recreate_roads:
        logging.info("Create road segments in bounding box.")
        query_path = (
            const.SQL_WAY_SELECTION if db.osm_region else const.SQL_WAY_SELECTION_CUSTOM
        )
        db.execute_sql_query(query_path, aoi.query_params)
        if aoi.tilda_scope_path:
            logging.info("Keep only ways with TILDA bike infrastructure.")
            aoi.load_tilda_scope(db, root_path)
            db.execute_sql_query(const.SQL_TILDA_SCOPE_WAYS, aoi.query_params)
    else:
        logging.info("Previous road segments found. Skip road segment creation.")

    logging.info(f"Cut lines into subsegments of length {aoi.segment_length}.")
    db.execute_sql_query(const.SQL_SEGMENT_WAYS, aoi.query_params)

    if aoi.needs_img_details:
        # the processed position can pull an image towards a line, so look a bit wider first
        logging.info("Query image details for the images near the lines.")
        stage_start = time.perf_counter()
        wide_params = {
            **aoi.query_params,
            "dist_from_road": aoi.dist_from_road + aoi.position_margin,
        }
        db.execute_sql_query(const.SQL_MATCH_IMG_ROADS, wide_params)
        stats["images_near_lines"] = _count(db, f"{aoi.name}_img_metadata")
        bytes_before = mi.bytes_downloaded
        stats["images_removed_low_quality"] = aoi.enrich_img_metadata(mi, db)
        stats["details_seconds"] = round(time.perf_counter() - stage_start, 1)
        stats["details_bytes"] = mi.bytes_downloaded - bytes_before

    logging.info("Match images to subsegments.")
    db.execute_sql_query(const.SQL_MATCH_IMG_ROADS, aoi.query_params)
    if aoi.use_pano:
        stats["panos_matched_to_lines"] = _count(
            db, f"{aoi.name}_img_metadata WHERE is_pano"
        )
    stats["images_matched_to_lines"] = _count(db, f"{aoi.name}_img_metadata")
    stats["lines"] = _count(db, f"{aoi.name}_way_selection")

    ##### classify images
    if aoi.selection == "thin":
        classify_thin(args, aoi, db, mi, md, stats)
    else:
        if args.query_images:
            logging.info("Classify images")
            classify_pass(aoi, db, mi, md, stats, 1, None)
        else:
            logging.info(
                "Only use existing image classifications. Skip classification step."
            )
        aggregate(aoi, db)

    stats["total_seconds"] = round(time.perf_counter() - run_start, 1)
    stats["image_bytes"] = (
        mi.bytes_downloaded - stats.get("metadata_bytes", 0) - stats.get("details_bytes", 0)
    )
    results_to_files(
        aoi, db, args.export_results, args.export_img_predictions, root_path
    )
    write_run_stats(aoi, db, stats, root_path)


def _count(db, table):
    return db.execute_sql_query(
        f"SELECT COUNT(*) FROM {table};", is_file=False, get_response=True
    )[0][0]


def classify_pass(aoi, db, mi, md, stats, pass_number, img_ids):
    stage_start = time.perf_counter()
    counts = aoi.classify_images(mi, db, md, img_ids)
    counts["pass"] = pass_number
    counts["seconds"] = round(time.perf_counter() - stage_start, 1)
    stats["passes"].append(counts)


def classify_thin(args, aoi, db, mi, md, stats):
    """Classify a thin sample, then only fetch more images where a rating is still missing."""
    for thin_pass in range(1, aoi.thin_max_passes + 1):
        img_ids = aoi.thin_select(db, thin_pass)
        logging.info(f"Thin pass {thin_pass}: {len(img_ids)} images selected")
        if len(img_ids) == 0:
            break
        if args.dry_run:
            stats["passes"].append({"pass": thin_pass, "requested": len(img_ids)})
            break
        classify_pass(aoi, db, mi, md, stats, thin_pass, img_ids)
        aggregate(aoi, db)
    if args.dry_run:
        # no classifications: the aggregation only lists the expected infrastructure
        db.execute_sql_query(const.SQL_PREP_MODEL_RESULT, aoi.query_params)
        aggregate(aoi, db)


def aggregate(aoi, db):
    db.execute_sql_query(const.SQL_RENAME_ROAD_TYPE_PRED, aoi.query_params)

    db.execute_sql_query(const.SQL_PREPARE_PARTITIONS, aoi.query_params)
    if aoi.tilda_scope_path:
        logging.info("Create partitions for the infrastructure expected inside the TILDA scope.")
        db.execute_sql_query(const.SQL_SEPARATE_ROAD_TYPES_TILDA, aoi.query_params)
    elif db.osm_region is not None:  # is OSM file?
        logging.info("Create partitions for each road type of a road segment.")
        db.execute_sql_query(const.SQL_SEPARATE_ROAD_TYPES, aoi.query_params)
    else:
        db.execute_sql_query(const.SQL_SEPARATE_NULL_ROAD_TYPES, aoi.query_params)
        logging.info(
            "Custom road network - create cycleway and sidewalk partitions for all null valued roads."
        )

    logging.info("Aggregate by road segment.")
    # split into three scripts for faster execution
    db.execute_sql_query(str(const.SQL_AGGREGATE_ON_ROADS).format(1), aoi.query_params)
    db.execute_sql_query(str(const.SQL_AGGREGATE_ON_ROADS).format(2), aoi.query_params)
    db.execute_sql_query(str(const.SQL_AGGREGATE_ON_ROADS).format(3), aoi.query_params)


def write_run_stats(aoi, db, stats, root_path):
    """Write what the run loaded and what it rated, to compare runs."""
    rows = db.execute_sql_query(
        f"""SELECT road_type, COUNT(*) AS expected, COUNT(type_pred) AS rated
            FROM {aoi.name}_group_predictions GROUP BY road_type ORDER BY road_type;""",
        is_file=False,
        get_response=True,
    )
    stats["ratings"] = {
        row["road_type"] or "unknown": {"expected": row["expected"], "rated": row["rated"]}
        for row in rows
    }
    stats["images_classified"] = _count(db, f"{aoi.name}_img_classifications")
    output_folder = root_path / "data" / "output"
    os.makedirs(output_folder, exist_ok=True)
    run = f"_{aoi.run}" if aoi.run else ""
    output_file = output_folder / f"{aoi.name}{run}_run_stats.json"
    output_file.write_text(json.dumps(stats, indent=2))
    logging.info(f"Run stats: {json.dumps(stats)}")


def get_config(configfile, root_path):

    global_config_path = root_path / "configs" / "00_global_config.json"
    credentials_path = root_path / "configs" / "02_credentials.json"
    if configfile is not None:
        config_path = root_path / "configs" / f"{configfile}.json"
    else:
        config_path = root_path / "configs" / "dresden_small.json"

    # Read and parse the JSON configuration file
    with open(global_config_path, "r") as config_file:
        global_cg = json.load(config_file)
    with open(config_path, "r") as config_file:
        cg = json.load(config_file)
    cg = {**global_cg, **cg}
    with open(credentials_path, "r") as cred_file:
        credentials = json.load(cred_file)

    mapillary_token = os.environ.get("MAPILLARY_ACCESS_TOKEN")
    if mapillary_token:
        credentials["mapillary_token"] = mapillary_token

    return cg, credentials


def setup_pipeline(cg, credentials):
    mi_params = {
        key: value
        for key, value in {**cg, **credentials}.items()
        if key
        in ["mapillary_token", "parallel", "parallel_batch_size"]
    }
    mapillary_interface = mi.MapillaryInterface(**mi_params)

    area_of_interest = aoi.AreaOfInterest(cg)
    model_interface = md.ModelInterface(cg)

    # only pass on provided parameters - for missing values set SurfaceDatabase defaults
    sd_params = {
        key: value
        for key, value in {**cg, **credentials}.items()
        if key
        in [
            "dbname",
            "dbuser",
            "dbpassword",
            "dbhost",
            "dbport",
            "pbf_folder",
            "osm_region",
            "road_network_path",
            "sql_custom_way_prep",
        ]
    }
    surface_database = sd.SurfaceDatabase(**sd_params)

    return surface_database, area_of_interest, mapillary_interface, model_interface


def results_to_files(
    area_of_interest,
    surface_database,
    export_results,
    export_img_predictions,
    root_path,
):
    # write results to shapefile
    if export_results or export_img_predictions:
        output_folder = root_path / "data" / "output"
        os.makedirs(output_folder, exist_ok=True)
        run = f"_{area_of_interest.run}" if area_of_interest.run else ""

    if export_results:
        output_file = output_folder / f"{area_of_interest.name}{run}_surfaceai.shp"
        logging.info(f"Write results to {output_file}.")
        area_of_interest.road_network_to_shapefile(
            surface_database, output_file, with_osm_groundtruth=False
        )
        geojson_file = output_folder / f"{area_of_interest.name}{run}_placemark.geojson"
        logging.info(f"Write Placemark GeoJSON to {geojson_file}.")
        area_of_interest.road_network_to_geojson(surface_database, geojson_file)

    if export_img_predictions:
        output_file = (
            output_folder / f"{area_of_interest.name}{run}_img_predictions.shp"
        )
        logging.info(f"Write image predictions to {output_file}.")
        area_of_interest.imgs_to_shapefile(surface_database, output_file)


if __name__ == "__main__":
    logging.basicConfig(format="%(levelname)s:%(message)s", level=logging.INFO)

    # load config
    parser = argparse.ArgumentParser(prog="surfaceAI")
    parser.add_argument(
        "-c",
        "--configfile",
        help="Name of the configuration file in the configs folder. Default. Required argument.",
    )
    parser.add_argument(
        "--recreate_roads",
        action=argparse.BooleanOptionalAction,
        default=False,
        help="If False, omit preprocessing or road segments if already present in database (to save time given multiple runs on the same area of interest).",
    )
    parser.add_argument(
        "--query_images",
        action=argparse.BooleanOptionalAction,
        default=True,
        help="If False, skip classification of newly queried images and only use existing image classifications in database.",
    )
    parser.add_argument(
        "--export_results",
        action=argparse.BooleanOptionalAction,
        default=True,
        help="Export results to Shapefile",
    )
    parser.add_argument(
        "--export_img_predictions",
        action=argparse.BooleanOptionalAction,
        default=False,
        help="Export single image predictions to Shapefile",
    )
    parser.add_argument(
        "--dry_run",
        action=argparse.BooleanOptionalAction,
        default=False,
        help="With selection 'thin': only count the images the first pass would download, classify nothing.",
    )
    args = parser.parse_args()

    root_path = Path(os.path.abspath(__file__)).parent.parent
    _load_dotenv(root_path / ".env")

    run_pipeline(args, root_path)

    # surface_database.remove_temp_tables(area_of_interest.name)
