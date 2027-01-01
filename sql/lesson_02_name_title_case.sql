-- Lesson 02: name standardisation -- title-case workaround (SAMPLE).
-- Problem: display names should read 'Ahmed Khan' whatever case or
-- shape they arrived in: 'AHMED KHAN', 'khan, ahmed', 'Mr. Ahmed
-- Khan', '  ahmed   khan '.
-- Technique: SQLite has no INITCAP/TITLE function, so:
--   1. "Surname, First" is swapped with INSTR/SUBSTR on the comma.
--   2. A leading honorific (Mr./Mrs./Miss/Dr.) is stripped with a
--      CASE on the lower-cased prefix -- check 'mrs.'/'miss'
--      (4 chars) before 'mr.'/'dr.' (3 chars).
--   3. Spaces are collapsed (Lesson 01), then a RECURSIVE CTE
--      walks the name token by token, rebuilding it as
--      UPPER(first letter) || LOWER(rest) per token.
-- Known limit: hyphenated or apostrophe names ('Abdul-Rehman',
-- "O'Brien") title-case per space-token only; the SAMPLE data
-- contains none, and docs/method.md says how to extend it.
-- Expected: name_clean is NULL only for missing/blank names;
-- already-clean names come out byte-identical.
WITH RECURSIVE
prepared AS (
    SELECT
        customer_id,
        full_name AS name_raw,
        TRIM(REPLACE(REPLACE(REPLACE(REPLACE(
            CASE
                WHEN LOWER(SUBSTR(TRIM(swapped), 1, 4)) = 'mrs.'
                    THEN LTRIM(SUBSTR(TRIM(swapped), 5))
                WHEN LOWER(SUBSTR(TRIM(swapped), 1, 4)) = 'miss'
                    THEN LTRIM(SUBSTR(TRIM(swapped), 5))
                WHEN LOWER(SUBSTR(TRIM(swapped), 1, 3)) = 'mr.'
                    THEN LTRIM(SUBSTR(TRIM(swapped), 4))
                WHEN LOWER(SUBSTR(TRIM(swapped), 1, 3)) = 'dr.'
                    THEN LTRIM(SUBSTR(TRIM(swapped), 4))
                ELSE TRIM(swapped)
            END, '  ', ' '), '  ', ' '), '  ', ' '), '  ', ' '))
            AS collapsed
    FROM (
        SELECT
            customer_id,
            full_name,
            CASE
                WHEN INSTR(COALESCE(full_name, ''), ',') > 0 THEN
                    TRIM(SUBSTR(full_name,
                                INSTR(full_name, ',') + 1))
                    || ' '
                    || TRIM(SUBSTR(full_name, 1,
                                   INSTR(full_name, ',') - 1))
                ELSE COALESCE(full_name, '')
            END AS swapped
        FROM raw_customers
    )
),
split (customer_id, rest, built) AS (
    SELECT customer_id, collapsed || ' ', '' FROM prepared
    UNION ALL
    SELECT
        customer_id,
        SUBSTR(rest, INSTR(rest, ' ') + 1),
        built
        || CASE WHEN built = '' THEN '' ELSE ' ' END
        || UPPER(SUBSTR(SUBSTR(rest, 1, INSTR(rest, ' ') - 1), 1, 1))
        || LOWER(SUBSTR(SUBSTR(rest, 1, INSTR(rest, ' ') - 1), 2))
    FROM split
    WHERE rest <> ''
)
SELECT
    p.customer_id,
    p.name_raw,
    NULLIF(s.built, '') AS name_clean,
    CASE WHEN COALESCE(p.name_raw, '') = COALESCE(NULLIF(s.built, ''), '')
         THEN 0 ELSE 1 END AS name_changed
FROM prepared p
JOIN split s ON s.customer_id = p.customer_id AND s.rest = ''
ORDER BY p.customer_id;
