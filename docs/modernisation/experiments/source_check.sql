-- Is stall.source safe to keep publishing? (doc 15 section 10)
-- Run it yourself and read the output. Don't send it back: it may contain personal names.
-- Report back only "safe" or "not safe", and if not, roughly what kinds of values appear.
--
--   One read-only query: paste it into Postico (or psql) and run it.

-- Every distinct value across all elections, most common first.
select n.source, count(*) as stalls, min(e.name) as first_election, max(e.name) as last_election
from demsausage.app_pollingplacenoms n
join demsausage.app_pollingplaces pp on pp.noms_id = n.id
join demsausage.app_elections e on e.id = pp.election_id
where n.source <> '' and not n.deleted
group by n.source
order by count(*) desc;
