-- Lesson 08: fuzzy-match keys (SAMPLE).
-- Problem: exact joins miss the same customer re-registered as
-- 'Mohammad Khan' vs 'Muhammad Khan', 'Khan, Ahmed' vs 'Ahmed
-- Khan', or with a +tag Gmail address. Dedupe needs keys that
-- collide for variants but stay apart for different people.
-- Base: customers_clean view; this lesson re-derives the keys
-- standalone (staging_build.sql stores the same logic as
-- v_match_keys for Lesson 09; checks.py proves they agree).
-- Technique:
--   * phone_key / email_key: the normalised values themselves
--     (E.164 phone, canonical email from Lesson 04).
--   * name_key_sorted: recursive tokenise + GROUP_CONCAT(token
--     ORDER BY token) -- token order stops mattering. The
--     ORDER BY inside GROUP_CONCAT needs SQLite >= 3.44.
--   * skeleton_key: consonant skeleton. Remove vowels and 'y',
--     collapse doubled consonants, drop a trailing 'h', all with
--     REPLACE chains (no regex in SQLite). Muhammad/Mohammad ->
--     mhmd, Hussain/Husain -> hsn, Ayesha/Aisha -> sh,
--     Fatima/Fatimah -> ftm. Vowels carry most spelling
--     variation in transliterated names; consonants carry
--     identity. It is a blocking key, not proof of identity --
--     Lesson 09 scores it together with city, never alone.
-- Expected: variant spellings share skeleton_key; NULL keys
-- wherever the source field is missing/invalid.
WITH RECURSIVE
tokens (customer_id, rest, token) AS (
    SELECT customer_id, LOWER(name_clean) || ' ', NULL
    FROM customers_clean WHERE name_clean IS NOT NULL
    UNION ALL
    SELECT customer_id,
           SUBSTR(rest, INSTR(rest, ' ') + 1),
           SUBSTR(rest, 1, INSTR(rest, ' ') - 1)
    FROM tokens WHERE rest <> ''
),
sorted_names AS (
    SELECT customer_id,
           GROUP_CONCAT(token, ' ' ORDER BY token)
               AS name_key_sorted
    FROM tokens WHERE token IS NOT NULL AND token <> ''
    GROUP BY customer_id
),
skeletons AS (
    SELECT
        customer_id,
        REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(
        REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(
        REPLACE(REPLACE(REPLACE(REPLACE(
            LOWER(REPLACE(COALESCE(name_clean, ''), ' ', '')),
            'a', ''), 'e', ''), 'i', ''), 'o', ''), 'u', ''),
            'y', ''),
        'ss', 's'), 'll', 'l'), 'mm', 'm'), 'nn', 'n'),
        'rr', 'r'), 'tt', 't'), 'bb', 'b'), 'dd', 'd'),
        'ff', 'f'), 'zz', 'z') AS skeleton_raw
    FROM customers_clean
)
SELECT
    c.customer_id,
    c.name_clean,
    c.phone_e164 AS phone_key,
    c.email_canonical AS email_key,
    s.name_key_sorted,
    NULLIF(CASE WHEN k.skeleton_raw LIKE '%h'
                THEN SUBSTR(k.skeleton_raw, 1,
                            LENGTH(k.skeleton_raw) - 1)
                ELSE k.skeleton_raw END, '') AS skeleton_key,
    c.city_clean
FROM customers_clean c
LEFT JOIN sorted_names s ON s.customer_id = c.customer_id
JOIN skeletons k ON k.customer_id = c.customer_id
ORDER BY c.customer_id;
