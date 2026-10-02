-- First pass: one photo per subsegment, from the newest sequence that touches the line.
-- Subsegments that sequence misses are filled from the next newest sequence that covers them.
DROP TABLE IF EXISTS {name}_img_download;
CREATE TABLE {name}_img_download (img_id VARCHAR PRIMARY KEY, pass INT);

WITH SeqRank AS (
    SELECT way_id, sequence_id, MAX(captured_at) AS newest
    FROM {name}_img_metadata
    GROUP BY way_id, sequence_id
), WaySegments AS (
    SELECT id AS way_id, COUNT(*) AS n_segments
    FROM {name}_segmented_ways
    GROUP BY id
), WayPhotos AS (
    SELECT way_id, COUNT(*) AS n_imgs, COUNT(DISTINCT segment_id) AS n_photo_segments
    FROM {name}_img_metadata
    GROUP BY way_id
), RateableWays AS (
    -- a line with too few photos or covered subsegments can never pass the aggregation rules
    SELECT wp.way_id
    FROM WayPhotos wp
    JOIN WaySegments ws ON ws.way_id = wp.way_id
    WHERE wp.n_imgs >= 3 AND wp.n_photo_segments >= ws.n_segments * (2.0 / 3.0)
), Ranked AS (
    SELECT m.img_id,
        ROW_NUMBER() OVER (
            PARTITION BY m.segment_id
            ORDER BY sr.newest DESC, m.sequence_id, m.dist ASC
        ) AS rn
    FROM {name}_img_metadata m
    JOIN RateableWays rw ON rw.way_id = m.way_id
    JOIN SeqRank sr ON sr.way_id = m.way_id AND sr.sequence_id = m.sequence_id
)
INSERT INTO {name}_img_download (img_id, pass)
SELECT img_id, 1 FROM Ranked WHERE rn = 1;
