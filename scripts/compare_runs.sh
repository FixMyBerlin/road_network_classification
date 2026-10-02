#!/bin/bash
# Compare the ratings of two runs in the same database, e.g. a thin run against a run over all images.
# usage: scripts/compare_runs.sh <thin name> <full name> [dbname]
set -euo pipefail
cd "$(dirname "$0")/.."
set -a; . ./.env; set +a
export PGPASSWORD=$POSTGRES_PASSWORD
THIN=$1; FULL=$2; DB=${3:-surfaceai_smoke}
psql -h localhost -p 5433 -U "$POSTGRES_USER" -d "$DB" -v ON_ERROR_STOP=1 <<SQL
\echo == ratings per infrastructure type ==
SELECT f.road_type,
    COUNT(*) AS expected,
    COUNT(f.type_pred) AS rated_full,
    COUNT(t.type_pred) AS rated_thin,
    COUNT(*) FILTER (WHERE f.type_pred IS NOT NULL AND t.type_pred IS NOT NULL) AS rated_both,
    COUNT(*) FILTER (WHERE f.type_pred = t.type_pred) AS same_surface,
    COUNT(*) FILTER (WHERE f.type_pred IS NOT NULL AND t.type_pred IS NULL) AS only_full,
    COUNT(*) FILTER (WHERE f.type_pred IS NULL AND t.type_pred IS NOT NULL) AS only_thin,
    ROUND(AVG(ABS(f.quali_pred - t.quali_pred)) FILTER (WHERE f.type_pred = t.type_pred)::numeric, 2) AS quality_mean_abs_diff,
    ROUND(MAX(ABS(f.quali_pred - t.quali_pred)) FILTER (WHERE f.type_pred = t.type_pred)::numeric, 2) AS quality_max_abs_diff,
    COUNT(*) FILTER (WHERE f.type_pred = t.type_pred AND ROUND(f.quali_pred) = ROUND(t.quali_pred)) AS same_quality_class
FROM ${FULL}_group_predictions f
JOIN ${THIN}_group_predictions t USING (id, part_id, group_num)
GROUP BY ROLLUP (f.road_type) ORDER BY 1;

\echo == images behind a rating and newest photo used (lines rated in both) ==
SELECT ROUND(AVG(f.n_imgs), 1) AS imgs_per_rating_full, ROUND(AVG(t.n_imgs), 1) AS imgs_per_rating_thin,
    ROUND(AVG(f.conf_score)::numeric, 2) AS conf_full, ROUND(AVG(t.conf_score)::numeric, 2) AS conf_thin,
    COUNT(*) FILTER (WHERE t.max_date::date = f.max_date::date) AS same_newest_photo_day, COUNT(*) AS n
FROM ${FULL}_group_predictions f
JOIN ${THIN}_group_predictions t USING (id, part_id, group_num)
WHERE f.type_pred IS NOT NULL AND t.type_pred IS NOT NULL;

\echo == differing lines ==
SELECT id, part_id, f.road_type, f.type_pred AS full_surface, t.type_pred AS thin_surface,
    ROUND(f.quali_pred::numeric, 2) AS full_quality, ROUND(t.quali_pred::numeric, 2) AS thin_quality,
    f.n_imgs AS full_imgs, t.n_imgs AS thin_imgs
FROM ${FULL}_group_predictions f
JOIN ${THIN}_group_predictions t USING (id, part_id, group_num)
WHERE f.type_pred IS DISTINCT FROM t.type_pred
ORDER BY 1, 2;
SQL
