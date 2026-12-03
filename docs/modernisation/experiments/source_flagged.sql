-- Lists only the stall.source values most likely to be personal: emails or handles, phone-like
-- numbers, and name-like values (two or three capitalised words). For you to read; don't paste it back.
-- One read-only query: paste it into Postico and run it.

with v as (
    select n.source, count(*) as stalls, min(e.name) as first_election, max(e.name) as last_election
    from demsausage.app_pollingplacenoms n
    join demsausage.app_pollingplaces pp on pp.noms_id = n.id
    join demsausage.app_elections e on e.id = pp.election_id
    where n.source <> '' and not n.deleted
    group by n.source
)
select source, stalls, first_election, last_election
from v
where source like '%@%'
   or source ~ '(\+?61|0)[2-478]([ -]?[0-9]){8}' or source ~ '[0-9]{8,}'
   or source ~ '^[A-Z][a-z]+( [A-Z][a-z''-]+){1,2}$'
order by stalls desc, source;
