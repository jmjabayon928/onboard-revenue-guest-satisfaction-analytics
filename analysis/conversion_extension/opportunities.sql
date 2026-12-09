-- One row per published eligible opportunity; no exposure/redemption filter.
-- Window identity and unit coverage are certified independently of the outcome.
WITH population AS MATERIALIZED (
    SELECT e.* FROM marts.fct_campaign_exposure e
    WHERE e.promotion_key = %s AND e.campaign_key = %s
), units AS (
    SELECT instance_id, assignment_unit_id, count(*) AS members,
        count(DISTINCT (arm, assignment_method, assignment_unit, sailing_key,
            ship_key, promotion_key, campaign_key, window_start_at, window_end_at,
            assigned_at)) AS unit_variants,
        bool_and(eligibility_at IS NOT NULL AND assigned_at IS NOT NULL
            AND eligibility_at <= assigned_at AND window_start_at IS NOT NULL
            AND assigned_at < window_start_at) AS unit_timing_complete
    FROM population GROUP BY 1,2
), instances AS (
    SELECT instance_id,
        count(DISTINCT (assignment_unit, sailing_key, ship_key, promotion_key,
            campaign_key, window_start_at, window_end_at)) AS instance_variants,
        count(DISTINCT arm) AS arms
    FROM population GROUP BY 1
), window_evidence AS (
    SELECT o.instance_id, o.evaluation_unit_id, count(*) AS window_rows,
        min(o.arm) AS arm, min(o.assignment_method) AS method,
        min(o.assignment_unit) AS assignment_unit, min(o.eligible_guests) AS members,
        min(o.sailing_key) AS sailing_key, min(o.ship_key) AS ship_key,
        min(o.promotion_key) AS promotion_key, min(o.campaign_key) AS campaign_key,
        min(o.itinerary_id) AS itinerary_id, min(o.season_group) AS season_group,
        min(o.day_type) AS day_type, min(o.weekday) AS weekday,
        min(o.local_start_hour) AS local_start_hour,
        min(o.start_at) AS start_at, min(o.end_at) AS end_at,
        bool_and(o.window_attribution_complete IS TRUE) AS complete
    FROM marts.mart_promotion_assignment_observations o
    WHERE o.promotion_key = %s AND o.campaign_key = %s
      AND o.component_id = 'window' AND o.component_type = 'window'
    GROUP BY 1,2
), measurement AS (
    SELECT m.instance_id, m.evaluation_unit_id, count(*) AS measurement_rows,
        min(m.eligible_guests) AS members, min(m.covered_guests) AS covered,
        min(m.arm) AS arm, min(m.assignment_method) AS method,
        min(m.assignment_unit) AS assignment_unit, min(m.sailing_key) AS sailing_key,
        min(m.ship_key) AS ship_key,
        bool_and(m.measurement_complete IS TRUE AND m.design_window_valid IS TRUE) AS complete
    FROM marts.mart_promotion_measurement m
    WHERE m.promotion_key = %s AND m.campaign_key = %s
      AND m.component_id = 'window' AND m.component_type = 'window'
    GROUP BY 1,2
)
SELECT e.instance_id, e.guest_key, e.sailing_key, e.ship_key, e.arm,
    e.assignment_unit_id, e.assignment_unit, e.converted,
    o.itinerary_id, o.season_group, o.day_type, o.weekday, o.local_start_hour,
    CASE
      WHEN e.guest_key IS NULL OR e.sailing_key IS NULL OR e.ship_key IS NULL
        OR e.assignment_unit_id IS NULL OR e.arm IS NULL OR e.arm NOT IN ('control','treatment')
        OR e.converted IS NULL OR g.eligible IS DISTINCT FROM TRUE
        OR s.ship_key IS DISTINCT FROM e.ship_key OR u.unit_variants IS DISTINCT FROM 1
        OR i.instance_variants IS DISTINCT FROM 1
        OR (e.assignment_unit = 'guest' AND u.members <> 1)
        OR (e.assignment_unit IN ('sailing','venue_time')
            AND i.arms IS DISTINCT FROM 1)
        THEN 'invalid_identity_or_assignment'
      WHEN e.assignment_method IS DISTINCT FROM 'randomized'
        OR u.unit_timing_complete IS DISTINCT FROM TRUE
        OR e.assignment_unit IS NULL OR e.assignment_unit NOT IN ('guest','sailing','venue_time')
        OR e.assigned_at IS NULL OR e.eligibility_at IS NULL
        OR e.eligibility_at > e.assigned_at OR e.assigned_at >= e.window_start_at
        OR e.window_start_at IS NULL OR e.window_end_at IS NULL
        OR e.window_start_at >= e.window_end_at
        THEN 'invalid_randomized_window'
      WHEN o.window_rows IS DISTINCT FROM 1 OR o.complete IS DISTINCT FROM TRUE
        OR o.members IS DISTINCT FROM u.members OR o.arm IS DISTINCT FROM e.arm
        OR o.method IS DISTINCT FROM e.assignment_method
        OR o.assignment_unit IS DISTINCT FROM e.assignment_unit
        OR o.sailing_key IS DISTINCT FROM e.sailing_key OR o.ship_key IS DISTINCT FROM e.ship_key
        OR o.promotion_key IS DISTINCT FROM e.promotion_key
        OR o.campaign_key IS DISTINCT FROM e.campaign_key
        OR o.start_at IS DISTINCT FROM e.window_start_at OR o.end_at IS DISTINCT FROM e.window_end_at
        OR o.itinerary_id IS NULL OR o.season_group IS NULL OR o.day_type IS NULL
        OR o.weekday IS NULL OR o.local_start_hour IS NULL
        THEN 'incomplete_window_attribution'
      WHEN m.measurement_rows IS DISTINCT FROM 1 OR m.complete IS DISTINCT FROM TRUE
        OR m.members IS DISTINCT FROM u.members OR m.covered IS DISTINCT FROM u.members
        OR m.arm IS DISTINCT FROM e.arm OR m.method IS DISTINCT FROM e.assignment_method
        OR m.assignment_unit IS DISTINCT FROM e.assignment_unit
        OR m.sailing_key IS DISTINCT FROM e.sailing_key OR m.ship_key IS DISTINCT FROM e.ship_key
        THEN 'missing_or_incomplete_measurement_evidence'
      WHEN e.arm = 'treatment' AND st.comparison_supported IS DISTINCT FROM TRUE
        THEN 'accepted_warehouse_scope_unsupported'
      ELSE 'eligible'
    END AS evidence_status
FROM population e
LEFT JOIN units u USING (instance_id, assignment_unit_id)
LEFT JOIN instances i USING (instance_id)
LEFT JOIN window_evidence o ON e.instance_id=o.instance_id AND e.assignment_unit_id=o.evaluation_unit_id
LEFT JOIN measurement m ON e.instance_id=m.instance_id AND e.assignment_unit_id=m.evaluation_unit_id
LEFT JOIN marts.mart_promotion_comparison_status st ON e.instance_id=st.instance_id
LEFT JOIN marts.fct_guest_sailing g ON g.guest_key=e.guest_key AND g.sailing_key=e.sailing_key
LEFT JOIN marts.dim_sailing s ON s.sailing_key=e.sailing_key
ORDER BY e.instance_id, e.guest_key, e.sailing_key
