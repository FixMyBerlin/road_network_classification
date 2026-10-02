-- Partitions inside the TILDA scope:
-- sidewalks are expected unless OSM says no, bike infrastructure comes from TILDA.
with RoadTypeInfo as(
	select SEG.id, segment_id, WS.highway, WS.road_type, WS.foot,
	WS.sidewalk, WS.sidewalk_left, WS.sidewalk_right, WS.sidewalk_both, SEG.geom
	from {name}_segmented_ways as SEG
	join {name}_way_selection as WS
	on WS.id = SEG.id
), Sidewalks as (
	select *,
	coalesce(sidewalk_right, sidewalk_both) as sw_right,
	coalesce(sidewalk_left, sidewalk_both) as sw_left,
	(road_type = 'road' and coalesce(foot, '') <> 'no') as walkable,
	-- no tag at all: expect a sidewalk, except where roads usually have none
	(sidewalk is null and highway not in ('living_street', 'motorway', 'motorway_link', 'trunk', 'trunk_link')) as untagged
	from RoadTypeInfo
), Bike as (
	select distinct SEG.segment_id, SEG.geom, SC.side, SC.kind
	from {name}_segmented_ways as SEG
	join {name}_tilda_scope as SC
	on SC.way_id = SEG.id
	where SC.side in ('left', 'right') and SC.kind in ('bike_lane', 'cycleway')
)
-- sidewalk right
INSERT INTO {name}_partitions (segment_id, part_id, road_type, geom)
SELECT segment_id, 2, 'footway', ST_OffsetCurve(geom, -5)
FROM Sidewalks
WHERE walkable and coalesce(sw_right, '') not in ('no', 'none', 'separate')
	and (sw_right = 'yes' or sidewalk in ('yes', 'both', 'right') or (untagged and sw_right is null))
UNION ALL
-- sidewalk left
SELECT segment_id, 3, 'footway', ST_OffsetCurve(geom, 5)
FROM Sidewalks
WHERE walkable and coalesce(sw_left, '') not in ('no', 'none', 'separate')
	and (sw_left = 'yes' or sidewalk in ('yes', 'both', 'left') or (untagged and sw_left is null))
UNION ALL
SELECT segment_id, 4, 'bike_lane', ST_OffsetCurve(geom, -2) FROM Bike WHERE side = 'right' and kind = 'bike_lane'
UNION ALL
SELECT segment_id, 5, 'bike_lane', ST_OffsetCurve(geom, 2) FROM Bike WHERE side = 'left' and kind = 'bike_lane'
UNION ALL
SELECT segment_id, 6, 'cycleway', ST_OffsetCurve(geom, -3.5) FROM Bike WHERE side = 'right' and kind = 'cycleway'
UNION ALL
SELECT segment_id, 7, 'cycleway', ST_OffsetCurve(geom, 3.5) FROM Bike WHERE side = 'left' and kind = 'cycleway';
