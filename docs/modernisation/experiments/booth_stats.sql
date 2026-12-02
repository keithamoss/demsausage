-- Distribution stats for one election's public booth and stall data, used to generate realistic
-- synthetic data for the file-layout measurement (doc 15 §4.4).
--
-- Outputs only counts, text lengths and category values (facility types, noms keys, wheelchair
-- categories). No free text, emails, IPs or notes. Safe to paste back.
--
-- 1. Find the election id:
--      psql "$DATABASE_URL" -c "select id, name, election_day::date from demsausage.app_elections where name ilike '%federal%2025%'"
-- 2. Run:
--      psql "$DATABASE_URL" -v election_id=NN -f booth_stats.sql > booth_stats.txt
--
-- Scope matches get_active_polling_place_queryset(): active polling places; deleted stalls count as no stall.

\set QUIET on
set search_path = demsausage, public;

create temp table b as
select pp.*, ft.name as facility_name,
       case when n.id is null or n.deleted then null else n.id end as stall_id,
       n.noms as stall_noms, n.name as s_name, n.description as s_description,
       n.opening_hours as s_opening_hours, n.website as s_website, n.extra_info as s_extra_info,
       n.favourited as s_favourited, length(n.source) as s_source_len,
       exists (select 1 from app_historicalstalls h join app_stalls s on s.id = h.id
               where s.polling_place_id = pp.id and h.status = 'Approved') as has_approved_subs
from app_pollingplaces pp
left join app_pollingplacenoms n on n.id = pp.noms_id
left join app_pollingplacefacilitytype ft on ft.id = pp.facility_type_id
where pp.election_id = :election_id and pp.status = 'Active';

\echo '== Totals'
select count(*) as booths,
       count(stall_id) as booths_with_stall,
       count(*) filter (where has_approved_subs) as has_approved_subs,
       count(*) filter (where s_favourited) as favourited,
       count(*) filter (where chance_of_sausage is not null) as with_chance_of_sausage
from b;

\echo '== Text field lengths (characters; non-empty values only)'
with f(field, len) as (
    select 'booth.name', length(name) from b union all
    select 'booth.premises', length(premises) from b union all
    select 'booth.address', length(address) from b union all
    select 'booth.booth_info', length(booth_info) from b union all
    select 'booth.wheelchair_access_description', length(wheelchair_access_description) from b union all
    select 'booth.entrance_desc', length(entrance_desc) from b union all
    select 'booth.opening_hours', length(opening_hours) from b union all
    select 'booth.extras (json text)', length(extras::text) from b union all
    select 'stall.name', length(s_name) from b where stall_id is not null union all
    select 'stall.description', length(s_description) from b where stall_id is not null union all
    select 'stall.opening_hours', length(s_opening_hours) from b where stall_id is not null union all
    select 'stall.website', length(s_website) from b where stall_id is not null union all
    select 'stall.extra_info', length(s_extra_info) from b where stall_id is not null union all
    select 'stall.source', s_source_len from b where stall_id is not null union all
    select 'stall.noms.free_text', length(stall_noms::jsonb ->> 'free_text') from b
        where stall_id is not null and jsonb_typeof(stall_noms::jsonb) = 'object'
)
select field,
       count(*) filter (where len > 0) as non_empty,
       percentile_disc(array[0.1, 0.25, 0.5, 0.75, 0.9, 0.99]) within group (order by len)
           filter (where len > 0) as p10_p25_p50_p75_p90_p99,
       max(len) as max
from f group by field order by field;

\echo '== Noms keys on stalls (how many stalls set each key)'
select k as noms_key, count(*) as stalls
from b, jsonb_object_keys(stall_noms::jsonb) k
where stall_id is not null and jsonb_typeof(stall_noms::jsonb) = 'object'
group by k order by count(*) desc;

\echo '== Noms keys per stall'
select (select count(*) from jsonb_object_keys(stall_noms::jsonb)) as keys_per_stall, count(*) as stalls
from b where stall_id is not null and jsonb_typeof(stall_noms::jsonb) = 'object'
group by 1 order by 1;

\echo '== Divisions per booth'
select jsonb_array_length(divisions::jsonb) as divisions, count(*) as booths
from b group by 1 order by 1;

\echo '== Extras keys'
select k as extras_key, count(*) as booths
from b, jsonb_object_keys(extras::jsonb) k
where jsonb_typeof(extras::jsonb) = 'object'
group by k order by count(*) desc;

\echo '== Categories'
select 'state' as category, state as value, count(*) from b group by state
union all select 'wheelchair_access', wheelchair_access, count(*) from b group by wheelchair_access
union all select 'facility_type', coalesce(facility_name, '(none)'), count(*) from b group by facility_name
union all select 'chance_of_sausage', coalesce(chance_of_sausage::text, '(null)'), count(*) from b group by chance_of_sausage
order by 1, 3 desc;
