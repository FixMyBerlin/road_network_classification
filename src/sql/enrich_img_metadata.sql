-- Add what only the Mapillary API knows to the images near the lines.
UPDATE {name}_img_metadata m
SET quality_score = d.quality_score,
    computed_compass_angle = d.computed_compass_angle
FROM img_details_cache d
WHERE d.img_id = m.img_id;

-- the processed position replaces the original GPS position
UPDATE {name}_img_metadata m
SET geom = ST_Transform(ST_SetSRID(ST_MakePoint(d.lon, d.lat), 4326), ST_SRID(m.geom))
FROM img_details_cache d
WHERE d.img_id = m.img_id AND d.lon IS NOT NULL AND {use_computed_position};

-- dark, blurred or blocked photos
DELETE FROM {name}_img_metadata WHERE quality_score < {min_quality_score};
