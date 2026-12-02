-- Export one election's public booth and stall data for the file-layout measurement (doc 15 §4.4).
--
-- Only fields today's public API already publishes (PollingPlacesSerializer + PollingPlaceNomsSerializer).
-- No submitter emails, IPs, internal notes, triage data or pending stalls.
-- stall.source is replaced by its length, because it hasn't been checked for personal names yet
-- (see the second query in source_check.sql, which you review yourself and don't send).
--
-- 1. Find the election id:
--      psql "$DATABASE_URL" -c "select id, name, election_day::date from demsausage.app_elections where name ilike '%federal%2025%'"
-- 2. Export (one JSON object per line), then gzip:
--      psql "$DATABASE_URL" -At -v election_id=NN -f export_public_booths.sql > booths.ndjson && gzip booths.ndjson
--
-- Matches get_active_polling_place_queryset(): active polling places only; deleted stalls are null, as in the API.

\set QUIET on
set search_path = demsausage, public;

select json_build_object(
    'id', pp.id,
    'lon', st_x(pp.geom::geometry),
    'lat', st_y(pp.geom::geometry),
    'name', pp.name,
    'premises', pp.premises,
    'address', pp.address,
    'state', pp.state,
    'ec_id', pp.ec_id,
    'facility_type', ft.name,
    'booth_info', pp.booth_info,
    'wheelchair_access', pp.wheelchair_access,
    'wheelchair_access_description', pp.wheelchair_access_description,
    'entrance_desc', pp.entrance_desc,
    'opening_hours', pp.opening_hours,
    'divisions', pp.divisions,
    'chance_of_sausage', pp.chance_of_sausage,
    'extras', pp.extras,
    -- As PollingPlacesSerializerForLookup: any stall at this booth that was ever approved (history).
    'has_approved_subs', exists (
        select 1 from app_historicalstalls h
        join app_stalls s on s.id = h.id
        where s.polling_place_id = pp.id and h.status = 'Approved'
    ),
    'stall', case when n.id is null or n.deleted then null else json_build_object(
        'noms', n.noms,
        'name', n.name,
        'description', n.description,
        'opening_hours', n.opening_hours,
        'favourited', n.favourited,
        'website', n.website,
        'extra_info', n.extra_info,
        'first_report', n.first_report,
        'latest_report', n.latest_report,
        'source_length', length(n.source)
    ) end
)
from app_pollingplaces pp
left join app_pollingplacenoms n on n.id = pp.noms_id
left join app_pollingplacefacilitytype ft on ft.id = pp.facility_type_id
where pp.election_id = :election_id
  and pp.status = 'Active'
order by pp.id;
