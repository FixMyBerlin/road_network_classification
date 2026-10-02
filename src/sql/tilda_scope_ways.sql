-- keep only ways on which TILDA has bike infrastructure
DELETE FROM {name}_way_selection ws
WHERE NOT EXISTS (SELECT 1 FROM {name}_tilda_scope sc WHERE sc.way_id = ws.id);
