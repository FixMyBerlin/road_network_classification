-- 360° photos to download, with the bearing of their line, to cut views along the line
SELECT m.img_id, m.computed_compass_angle,
    degrees(ST_Azimuth(
        ST_Transform(ST_StartPoint(seg.geom), 4326)::geography,
        ST_Transform(ST_EndPoint(seg.geom), 4326)::geography
    )) AS line_azimuth
FROM {name}_img_metadata m
JOIN {name}_segmented_ways seg ON seg.segment_id = m.segment_id
WHERE m.is_pano;
