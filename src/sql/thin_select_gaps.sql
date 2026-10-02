-- Follow-up pass: only for expected infrastructure that still has no usable rating.
-- One more photo per open subsegment, preferring sequences that already showed this infrastructure.
CREATE TEMP TABLE thin_unfinished AS
SELECT DISTINCT gp.id AS way_id, gp.part_id, 0::bigint AS newer_than
FROM {name}_group_predictions gp
WHERE gp.type_pred IS NULL
    -- a rating from few photos or with low agreement is not trusted yet
    OR gp.n_imgs < {thin_min_imgs}
    OR gp.conf_score < {thin_min_conf}
UNION
-- rated, but from old photos while a newer sequence on the line is still unused
SELECT DISTINCT gp.id, gp.part_id, (EXTRACT(EPOCH FROM gp.max_date) * 1000)::bigint
FROM {name}_group_predictions gp
WHERE gp.type_pred IS NOT NULL
    AND gp.max_date < now() - interval '{recency_months} months';

CREATE TEMP TABLE thin_seq_stats AS
SELECT u.way_id, u.part_id, m.sequence_id,
    COUNT(*) AS n_classified,
    COUNT(s.img_id) AS n_hits
FROM thin_unfinished u
JOIN {name}_img_metadata m ON m.way_id = u.way_id
JOIN {name}_img_classifications c ON c.img_id = m.img_id
LEFT JOIN {name}_img_selection s ON s.img_id = m.img_id AND s.part_id = u.part_id
GROUP BY u.way_id, u.part_id, m.sequence_id;

CREATE TEMP TABLE thin_covered AS
SELECT DISTINCT segment_id, part_id FROM {name}_img_selection;

CREATE TEMP TABLE thin_candidates AS
WITH SeqRank AS (
    SELECT way_id, sequence_id, MAX(captured_at) AS newest
    FROM {name}_img_metadata
    GROUP BY way_id, sequence_id
)
SELECT m.img_id, u.way_id, u.part_id, m.segment_id, m.sequence_id, m.dist, sr.newest,
    COALESCE(st.n_hits, 0)::float / GREATEST(COALESCE(st.n_classified, 0), 1) AS hit_share,
    (st.sequence_id IS NULL) AS untried,
    (c.segment_id IS NULL) AS open_segment
FROM thin_unfinished u
JOIN {name}_img_metadata m ON m.way_id = u.way_id
JOIN SeqRank sr ON sr.way_id = m.way_id AND sr.sequence_id = m.sequence_id
LEFT JOIN thin_seq_stats st
    ON st.way_id = u.way_id AND st.part_id = u.part_id AND st.sequence_id = m.sequence_id
LEFT JOIN thin_covered c ON c.segment_id = m.segment_id AND c.part_id = u.part_id
WHERE m.captured_at > u.newer_than
    AND NOT EXISTS (SELECT 1 FROM {name}_img_download d WHERE d.img_id = m.img_id)
    -- a sequence that never showed this infrastructure on this line will not start to
    AND NOT (COALESCE(st.n_classified, 0) >= {thin_seq_giveup} AND COALESCE(st.n_hits, 0) = 0);

-- fill open subsegments first; only when none of them has a candidate left, add evidence on covered ones
DELETE FROM thin_candidates k
WHERE NOT k.open_segment
    AND EXISTS (SELECT 1 FROM thin_candidates o
                WHERE o.way_id = k.way_id AND o.part_id = k.part_id AND o.open_segment);

-- Stop early where two thirds of the subsegments can no longer be reached:
-- covered subsegments plus those that still have a candidate are too few for a rating.
WITH Reach AS (
    SELECT seg.id AS way_id, u.part_id,
        COUNT(*) AS n_segments,
        COUNT(*) FILTER (
            WHERE c.segment_id IS NOT NULL
                OR EXISTS (SELECT 1 FROM thin_candidates k
                           WHERE k.segment_id = seg.segment_id AND k.part_id = u.part_id)
        ) AS n_reachable
    FROM (SELECT DISTINCT way_id, part_id FROM thin_unfinished) u
    JOIN {name}_segmented_ways seg ON seg.id = u.way_id
    LEFT JOIN thin_covered c ON c.segment_id = seg.segment_id AND c.part_id = u.part_id
    GROUP BY seg.id, u.part_id
)
DELETE FROM thin_candidates k
USING Reach r
WHERE r.way_id = k.way_id AND r.part_id = k.part_id
    AND r.n_reachable < r.n_segments * (2.0 / 3.0);

-- later passes take more photos per subsegment, so the tail needs fewer passes
WITH Ranked AS (
    SELECT img_id,
        ROW_NUMBER() OVER (
            PARTITION BY segment_id, part_id
            ORDER BY hit_share DESC, untried DESC, newest DESC, sequence_id, dist ASC
        ) AS rn
    FROM thin_candidates
)
INSERT INTO {name}_img_download (img_id, pass)
SELECT DISTINCT img_id, {thin_pass} FROM Ranked WHERE rn <= {thin_quota};

DROP TABLE thin_unfinished;
DROP TABLE thin_seq_stats;
DROP TABLE thin_covered;
DROP TABLE thin_candidates;
