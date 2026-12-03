-- How long do big polling place loads take? (doc 15 round 84, doc 16 row 12)
-- Decides whether the loader could ever run in Lambda (15-minute cap) or needs Fargate.
-- Read-only. Run in Postico/psql against production. Returns timings and counts only.
SELECT
    e.timestamp,
    e.payload ->> 'run_at'                AS run_at,
    e.payload ->> 'total_polling_places'  AS polling_places,
    e.payload ->> 'is_reload'             AS is_reload,
    e.payload ->> 'is_dry_run'            AS is_dry_run,
    e.payload ->> 'outcome'               AS outcome,
    round(EXTRACT(EPOCH FROM (e.timestamp - (e.payload ->> 'run_at')::timestamptz))::numeric, 1) AS total_seconds,
    (SELECT string_agg((s ->> 'name') || '=' || (s ->> 'duration_seconds'), ', ')
       FROM jsonb_array_elements(CASE WHEN jsonb_typeof(e.payload -> 'stages') = 'array' THEN e.payload -> 'stages' ELSE '[]'::jsonb END) s
    ) AS stage_seconds
FROM demsausage.app_pollingplaceloaderevents e
WHERE e.payload ? 'run_at'
ORDER BY (e.payload ->> 'total_polling_places')::int DESC NULLS LAST, e.timestamp DESC
LIMIT 15;
