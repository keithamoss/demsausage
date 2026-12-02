-- Is stall.source safe to keep publishing? (doc 15 section 10)
-- Run it yourself and read the output. Don't send it back: it may contain personal names.
-- Report back only "safe" or "not safe", and if not, roughly what kinds of values appear.
--
--   psql "$DATABASE_URL" -f source_check.sql

set search_path = demsausage, public;

-- Every distinct value across all elections, most common first.
select n.source, count(*) as stalls, min(e.name) as first_election, max(e.name) as last_election
from app_pollingplacenoms n
join app_pollingplaces pp on pp.noms_id = n.id
join app_elections e on e.id = pp.election_id
where n.source <> '' and not n.deleted
group by n.source
order by count(*) desc;
