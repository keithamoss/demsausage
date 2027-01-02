-- Distribution stats for one election's public booth and stall data, used to generate realistic
-- synthetic data for the file-layout measurement (doc 15 §4.4).
--
-- Outputs only counts, text lengths and category values (facility types, noms keys, wheelchair
-- categories). No free text, emails, IPs or notes. Safe to paste back.
--
-- One read-only query, so it runs as is in Postico, psql or any SQL client: paste it all, run it,
-- and copy the single result table (section | item | value). The first row names the election it
-- picked; if that's not Federal 2025, change the pattern in the `e` CTE below.
--
-- Scope matches get_active_polling_place_queryset(): active polling places; deleted stalls count as no stall.

with e as (
    select id, name
    from demsausage.app_elections
    where name ilike '%federal%2025%' and not is_test
    order by election_day desc
    limit 1
),
b as (
    select pp.*, ft.name as facility_name,
           case when n.id is null or n.deleted then null else n.id end as stall_id,
           n.noms as stall_noms, n.name as s_name, n.description as s_description,
           n.opening_hours as s_opening_hours, n.website as s_website, n.extra_info as s_extra_info,
           n.favourited as s_favourited, length(n.source) as s_source_len,
           exists (select 1 from demsausage.app_historicalstalls h
                   join demsausage.app_stalls s on s.id = h.id
                   where s.polling_place_id = pp.id and h.status = 'Approved') as has_approved_subs
    from demsausage.app_pollingplaces pp
    left join demsausage.app_pollingplacenoms n on n.id = pp.noms_id
    left join demsausage.app_pollingplacefacilitytype ft on ft.id = pp.facility_type_id
    where pp.election_id = (select id from e) and pp.status = 'Active'
),
f(field, len) as (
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
),
noms as (
    select stall_noms::jsonb as j from b
    where stall_id is not null and jsonb_typeof(stall_noms::jsonb) = 'object'
),
rows(sort, section, item, value) as (
    select 0, '0 election', name, 'id ' || id from e

    union all select 1, '1 totals', 'booths', count(*)::text from b
    union all select 1, '1 totals', 'booths_with_stall', count(stall_id)::text from b
    union all select 1, '1 totals', 'has_approved_subs', (count(*) filter (where has_approved_subs))::text from b
    union all select 1, '1 totals', 'favourited', (count(*) filter (where s_favourited))::text from b
    union all select 1, '1 totals', 'with_chance_of_sausage', (count(*) filter (where chance_of_sausage is not null))::text from b

    union all
    select 2, '2 text length (non-empty: n; p10 p25 p50 p75 p90 p99; max)', field,
           'n=' || count(*) filter (where len > 0)
           || '; ' || coalesce(array_to_string(
                  percentile_disc(array[0.1, 0.25, 0.5, 0.75, 0.9, 0.99]) within group (order by len)
                      filter (where len > 0), ' '), '-')
           || '; max=' || coalesce(max(len)::text, '-')
    from f group by field

    union all
    select 3, '3 noms key (stalls setting it)', k, count(*)::text
    from noms, jsonb_object_keys(j) k group by k

    union all
    select 4, '4 noms keys per stall', (select count(*) from jsonb_object_keys(j))::text, count(*)::text
    from noms group by 3

    union all
    select 5, '5 divisions per booth', jsonb_array_length(divisions::jsonb)::text, count(*)::text
    from b group by 3

    union all
    select 6, '6 extras key (booths)', k, count(*)::text
    from b, jsonb_object_keys(extras::jsonb) k
    where jsonb_typeof(extras::jsonb) = 'object' group by k

    union all select 7, '7 state', state, count(*)::text from b group by state
    union all select 8, '8 wheelchair_access', coalesce(nullif(wheelchair_access, ''), '(empty)'), count(*)::text from b group by wheelchair_access
    union all select 9, '9 facility_type', coalesce(facility_name, '(none)'), count(*)::text from b group by facility_name
    union all select 10, '10 chance_of_sausage', coalesce(chance_of_sausage::text, '(null)'), count(*)::text from b group by chance_of_sausage
)
select section, item, value
from rows
order by sort, section, item;
