-- Summarises stall.source by kind of value, without showing any values (doc 15 section 10).
-- Safe to paste back: it outputs only categories and counts.
-- One read-only query: paste it into Postico and run it.
--
-- Each distinct value lands in the first class it matches, so the classes don't overlap.
-- "looks like a name" is a rough pattern (two or three capitalised words) and also catches
-- organisation names; source_flagged.sql lists those values for you to read.

with v as (
    select n.source, count(*) as stalls
    from demsausage.app_pollingplacenoms n
    join demsausage.app_pollingplaces pp on pp.noms_id = n.id
    where n.source <> '' and not n.deleted
    group by n.source
),
c as (
    select stalls,
           case
               when source like '%@%' then '1 contains @ (email or handle)'
               when source ~* '(https?://|www\.|\.com|\.org|\.au)' then '2 URL or domain'
               when source ~ '(\+?61|0)[2-478]([ -]?[0-9]){8}' or source ~ '[0-9]{8,}' then '3 phone-like number'
               when source ~ '^[A-Z][a-z]+( [A-Z][a-z''-]+){1,2}$' then '4 looks like a name (2-3 capitalised words)'
               when stalls >= 5 then '5 other, used by 5+ stalls (likely a fixed label)'
               else '6 other, used by 1-4 stalls'
           end as class
    from v
)
select class, count(*) as distinct_values, sum(stalls) as stalls
from c
group by class
order by class;
