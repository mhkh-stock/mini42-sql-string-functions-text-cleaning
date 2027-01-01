-- Lesson 05: abbreviation expansion + city standardisation (SAMPLE).
-- Problem: addresses mix 'H# 12, St# 4, Blk C' with 'House 12,
-- Street 4, Block C', and cities arrive as Lhr / LAHORE / Lahore.
-- Courier labels and city-wise reports need one spelling.
-- Technique:
--   * A lookup TABLE (abbrev_map, built in staging_build.sql)
--     holds the rules as data, not buried in a CASE chain -- a
--     new abbreviation is one INSERT, not a code change.
--   * A RECURSIVE CTE applies the map one row per step. The
--     address is space-padded (' ' || addr || ' ') and each
--     REPLACE matches ' abbr ' as a whole token, so 'St.' never
--     fires inside a longer word and abbreviations at the very
--     start/end still match.
--   * REPLACE is case-SENSITIVE, so 'St.' / 'ST.' / 'st.' are
--     separate map rows (LIKE would fold case; REPLACE does not).
--   * City standardisation is a plain JOIN to city_alias on
--     LOWER(TRIM(city)); unknown cities fall back to the trimmed
--     original instead of vanishing.
-- Expected: expansions_applied counts map rules that fired per
-- row; city_clean is always the canonical spelling when known.
WITH RECURSIVE
expand (customer_id, rn, addr, fired) AS (
    SELECT customer_id, 0,
           ' ' || COALESCE(address, '') || ' ', 0
    FROM raw_customers
    UNION ALL
    SELECT
        e.customer_id,
        e.rn + 1,
        REPLACE(e.addr, ' ' || m.abbr || ' ',
                ' ' || m.expansion || ' '),
        e.fired + CASE
            WHEN REPLACE(e.addr, ' ' || m.abbr || ' ',
                         ' ' || m.expansion || ' ') <> e.addr
            THEN 1 ELSE 0 END
    FROM expand e
    JOIN abbrev_map m ON m.rn = e.rn + 1
)
SELECT
    r.customer_id,
    r.address AS address_raw,
    NULLIF(TRIM(REPLACE(REPLACE(e.addr, '  ', ' '), '  ', ' ')), '')
        AS address_clean,
    e.fired AS expansions_applied,
    r.city AS city_raw,
    COALESCE(c.canonical, NULLIF(TRIM(COALESCE(r.city, '')), ''))
        AS city_clean,
    CASE WHEN c.alias IS NOT NULL
              AND TRIM(COALESCE(r.city, '')) <> c.canonical
         THEN 1 ELSE 0 END AS city_was_alias_or_case
FROM raw_customers r
JOIN expand e
  ON e.customer_id = r.customer_id
 AND e.rn = (SELECT MAX(rn) FROM abbrev_map)
LEFT JOIN city_alias c
       ON c.alias = LOWER(TRIM(COALESCE(r.city, '')))
ORDER BY r.customer_id;
