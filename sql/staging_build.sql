-- Staging build (SAMPLE data): lookup tables + the production
-- cleaning view. Lessons 01-08 each re-derive one technique
-- standalone on raw_customers; lessons 09-10 build on these views.
-- checks.py proves the standalone lessons and this view agree with
-- an independent Python recomputation on every row.
--
-- SQLite string-function facts this pack relies on:
--   * REPLACE / LIKE are case-insensitive for ASCII in LIKE only;
--     REPLACE is case-SENSITIVE (hence case variants in abbrev_map).
--   * There is no regex replace and no INITCAP/TITLE function:
--     space-collapsing is nested REPLACE, title-case is a
--     recursive CTE that walks token by token.
--   * TRIM(x) removes spaces only (not tabs/newlines) by default.
--   * NULL propagates: every expression starts from COALESCE(x,'')
--     so NULL and '' clean identically.

CREATE TABLE abbrev_map (
    rn        INTEGER PRIMARY KEY,
    abbr      TEXT NOT NULL,
    expansion TEXT NOT NULL
);
-- Address abbreviations as they appear in the raw SAMPLE data.
-- Case variants are separate rows because REPLACE is case-sensitive.
INSERT INTO abbrev_map (rn, abbr, expansion) VALUES
    (1,  'H#',   'House'),
    (2,  'St#',  'Street'),
    (3,  'St.',  'Street'),
    (4,  'ST.',  'Street'),
    (5,  'st.',  'Street'),
    (6,  'Rd.',  'Road'),
    (7,  'RD.',  'Road'),
    (8,  'Ave.', 'Avenue'),
    (9,  'Blk',  'Block'),
    (10, 'BLK',  'Block'),
    (11, 'Sec.', 'Sector'),
    (12, 'Ph.',  'Phase'),
    (13, 'Nr.',  'Near'),
    (14, 'Opp.', 'Opposite'),
    (15, 'Ext.', 'Extension'),
    (16, 'Moh.', 'Mohalla');

CREATE TABLE city_alias (
    alias     TEXT PRIMARY KEY,   -- LOWER(TRIM(raw city))
    canonical TEXT NOT NULL
);
INSERT INTO city_alias (alias, canonical) VALUES
    ('lahore', 'Lahore'),           ('lhr', 'Lahore'),
    ('karachi', 'Karachi'),         ('khi', 'Karachi'),
    ('islamabad', 'Islamabad'),     ('isb', 'Islamabad'),
    ('rawalpindi', 'Rawalpindi'),   ('rwp', 'Rawalpindi'),
    ('pindi', 'Rawalpindi'),
    ('peshawar', 'Peshawar'),       ('psh', 'Peshawar'),
    ('faisalabad', 'Faisalabad'),   ('fsd', 'Faisalabad'),
    ('multan', 'Multan'),           ('mlt', 'Multan'),
    ('quetta', 'Quetta'),           ('qta', 'Quetta'),
    ('hyderabad', 'Hyderabad'),     ('hyd', 'Hyderabad'),
    ('sialkot', 'Sialkot'),         ('skt', 'Sialkot'),
    ('gujranwala', 'Gujranwala'),   ('guj', 'Gujranwala'),
    ('bahawalpur', 'Bahawalpur'),   ('bwp', 'Bahawalpur');

-- ------------------------------------------------------------------
-- customers_clean: one row per raw customer, every field cleaned in
-- pure SQL. Cleaned text is NULL when the raw value is missing or
-- unusable; *_status / *_reason say why.
-- ------------------------------------------------------------------
CREATE VIEW customers_clean AS
WITH RECURSIVE
base AS (
    SELECT
        customer_id,
        full_name AS name_raw,
        phone     AS phone_raw,
        email     AS email_raw,
        address   AS address_raw,
        city      AS city_raw,
        source_channel,
        created_at,
        -- Name step 1: "Surname, First" -> "First Surname".
        CASE
            WHEN INSTR(COALESCE(full_name, ''), ',') > 0 THEN
                TRIM(SUBSTR(full_name, INSTR(full_name, ',') + 1))
                || ' '
                || TRIM(SUBSTR(full_name, 1,
                               INSTR(full_name, ',') - 1))
            ELSE COALESCE(full_name, '')
        END AS name_swapped,
        -- Phone: strip every separator people type.
        REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(
            COALESCE(phone, ''), ' ', ''), '-', ''), '(', ''),
            ')', ''), '+', '') AS phone_digits,
        -- Email: trim, drop internal spaces, lower-case.
        LOWER(REPLACE(TRIM(COALESCE(email, '')), ' ', ''))
            AS email_flat
    FROM raw_customers
),
base2 AS (
    SELECT
        *,
        -- Name step 2: strip a leading honorific (Mr./Mrs./Miss/Dr.).
        CASE
            WHEN LOWER(SUBSTR(TRIM(name_swapped), 1, 4)) = 'mrs.'
                THEN LTRIM(SUBSTR(TRIM(name_swapped), 5))
            WHEN LOWER(SUBSTR(TRIM(name_swapped), 1, 4)) = 'miss'
                THEN LTRIM(SUBSTR(TRIM(name_swapped), 5))
            WHEN LOWER(SUBSTR(TRIM(name_swapped), 1, 3)) = 'mr.'
                THEN LTRIM(SUBSTR(TRIM(name_swapped), 4))
            WHEN LOWER(SUBSTR(TRIM(name_swapped), 1, 3)) = 'dr.'
                THEN LTRIM(SUBSTR(TRIM(name_swapped), 4))
            ELSE TRIM(name_swapped)
        END AS name_no_honorific,
        -- Phone step 2: reduce every accepted prefix to the
        -- 10-digit national number (3XXXXXXXXX), else NULL.
        CASE
            WHEN phone_digits LIKE '0092%'
                 AND LENGTH(phone_digits) = 14
                THEN SUBSTR(phone_digits, 5)
            WHEN phone_digits LIKE '92%'
                 AND LENGTH(phone_digits) = 12
                THEN SUBSTR(phone_digits, 3)
            WHEN phone_digits LIKE '0%'
                 AND LENGTH(phone_digits) = 11
                THEN SUBSTR(phone_digits, 2)
            WHEN LENGTH(phone_digits) = 10
                 AND phone_digits LIKE '3%'
                THEN phone_digits
            ELSE NULL
        END AS phone_national,
        -- Email parts (guarded: INSTR = 0 when there is no @).
        CASE WHEN INSTR(email_flat, '@') > 0
             THEN SUBSTR(email_flat, 1, INSTR(email_flat, '@') - 1)
             ELSE '' END AS email_local,
        CASE WHEN INSTR(email_flat, '@') > 0
             THEN SUBSTR(email_flat, INSTR(email_flat, '@') + 1)
             ELSE '' END AS email_domain,
        LENGTH(email_flat) - LENGTH(REPLACE(email_flat, '@', ''))
            AS email_at_count
    FROM base
),
base3 AS (
    SELECT
        *,
        -- Name step 3: collapse runs of spaces (nested REPLACE;
        -- four passes collapse up to 16 consecutive spaces).
        TRIM(REPLACE(REPLACE(REPLACE(REPLACE(
            name_no_honorific, '  ', ' '), '  ', ' '),
            '  ', ' '), '  ', ' ')) AS name_collapsed,
        -- Phone verdict. A Pakistani mobile national number is
        -- exactly 10 digits starting with 3; anything else that
        -- merely LOOKS phone-shaped (landline 042-..., short
        -- numbers, letters) is rejected with a reason, never
        -- silently "fixed" into a wrong number.
        CASE
            WHEN TRIM(COALESCE(phone_raw, '')) = '' THEN 'missing'
            WHEN phone_national IS NOT NULL
                 AND phone_national LIKE '3%'
                 AND phone_digits NOT GLOB '*[^0-9]*'
                THEN 'valid'
            ELSE 'invalid'
        END AS phone_status,
        CASE
            WHEN TRIM(COALESCE(phone_raw, '')) = '' THEN 'missing'
            WHEN phone_digits GLOB '*[A-Za-z]*'
                THEN 'contains_letters'
            WHEN phone_national IS NOT NULL
                 AND phone_national NOT LIKE '3%'
                THEN 'not_a_mobile_prefix'
            WHEN phone_national IS NULL THEN 'wrong_length'
            WHEN phone_digits GLOB '*[^0-9]*' THEN 'bad_characters'
            ELSE 'ok'
        END AS phone_reason,
        -- Email verdict: pragmatic pattern, not full RFC 5322.
        -- Exactly one @, non-empty local part not starting/ending
        -- with a dot, domain with a dot and a >=2-letter TLD, no
        -- '..' anywhere, only [a-z0-9@._%+-] characters.
        CASE
            WHEN email_flat = '' THEN 'missing'
            WHEN email_at_count = 1
                 AND email_local <> ''
                 AND email_local NOT LIKE '.%'
                 AND email_local NOT LIKE '%.'
                 AND email_domain LIKE '%.%'
                 AND email_domain NOT LIKE '.%'
                 AND email_domain NOT LIKE '%.'
                 AND email_domain GLOB '*.[A-Za-z][A-Za-z]*'
                 AND email_flat NOT LIKE '%..%'
                 AND email_flat NOT GLOB '*[^a-z0-9@._%+-]*'
                THEN CASE WHEN COALESCE(email_raw, '') = email_flat
                          THEN 'valid' ELSE 'fixed' END
            ELSE 'invalid'
        END AS email_status,
        CASE
            WHEN email_flat = '' THEN 'missing'
            WHEN email_at_count = 0 THEN 'missing_at_sign'
            WHEN email_at_count > 1 THEN 'multiple_at_signs'
            WHEN email_flat LIKE '%..%' THEN 'double_dot'
            WHEN email_local LIKE '.%' OR email_local LIKE '%.'
                THEN 'local_dot_edge'
            WHEN email_local = '' THEN 'empty_local'
            WHEN email_domain NOT LIKE '%.%' THEN 'no_tld'
            WHEN email_domain LIKE '.%' OR email_domain LIKE '%.'
                THEN 'domain_dot_edge'
            WHEN email_domain NOT GLOB '*.[A-Za-z][A-Za-z]*'
                THEN 'bad_tld'
            WHEN email_flat GLOB '*[^a-z0-9@._%+-]*'
                THEN 'bad_characters'
            ELSE 'ok'
        END AS email_reason
    FROM base2
),
-- Name step 4: title-case via recursive token walk (SQLite has no
-- INITCAP). Each step consumes one space-separated token.
name_split (customer_id, rest, built) AS (
    SELECT customer_id, name_collapsed || ' ', '' FROM base3
    UNION ALL
    SELECT
        customer_id,
        SUBSTR(rest, INSTR(rest, ' ') + 1),
        built
        || CASE WHEN built = '' THEN '' ELSE ' ' END
        || UPPER(SUBSTR(SUBSTR(rest, 1, INSTR(rest, ' ') - 1), 1, 1))
        || LOWER(SUBSTR(SUBSTR(rest, 1, INSTR(rest, ' ') - 1), 2))
    FROM name_split
    WHERE rest <> ''
),
name_done AS (
    SELECT customer_id, NULLIF(built, '') AS name_clean
    FROM name_split WHERE rest = ''
),
-- Address: apply every abbreviation in abbrev_map, one recursive
-- step per map row. The address is space-padded so abbreviations
-- at the very start/end still match ' abbr ' as whole tokens --
-- this stops 'St.' matching inside a longer word.
addr_expand (customer_id, rn, addr) AS (
    SELECT customer_id, 0, ' ' || COALESCE(address_raw, '') || ' '
    FROM base3
    UNION ALL
    SELECT a.customer_id, a.rn + 1,
           REPLACE(a.addr, ' ' || m.abbr || ' ',
                   ' ' || m.expansion || ' ')
    FROM addr_expand a
    JOIN abbrev_map m ON m.rn = a.rn + 1
),
addr_done AS (
    SELECT customer_id,
           NULLIF(TRIM(REPLACE(REPLACE(addr, '  ', ' '),
                               '  ', ' ')), '') AS address_clean
    FROM addr_expand
    WHERE rn = (SELECT MAX(rn) FROM abbrev_map)
)
SELECT
    b.customer_id,
    b.name_raw,
    n.name_clean,
    b.phone_raw,
    b.phone_digits,
    CASE WHEN b.phone_status = 'valid'
         THEN '+92' || b.phone_national END AS phone_e164,
    CASE WHEN b.phone_status = 'valid'
         THEN printf('+92 %s %s', SUBSTR(b.phone_national, 1, 3),
                     SUBSTR(b.phone_national, 4))
    END AS phone_display,
    b.phone_status,
    b.phone_reason,
    b.email_raw,
    CASE WHEN b.email_status IN ('valid', 'fixed')
         THEN b.email_flat END AS email_clean,
    -- Canonical email for matching: drop the +tag everywhere;
    -- for Gmail/Googlemail also drop dots in the local part and
    -- normalise the domain (Gmail ignores both).
    CASE WHEN b.email_status IN ('valid', 'fixed') THEN
        CASE WHEN b.email_domain IN ('gmail.com', 'googlemail.com')
             THEN REPLACE(
                      CASE WHEN INSTR(b.email_local, '+') > 0
                           THEN SUBSTR(b.email_local, 1,
                                       INSTR(b.email_local, '+') - 1)
                           ELSE b.email_local END,
                      '.', '')
                  || '@gmail.com'
             ELSE (CASE WHEN INSTR(b.email_local, '+') > 0
                        THEN SUBSTR(b.email_local, 1,
                                    INSTR(b.email_local, '+') - 1)
                        ELSE b.email_local END)
                  || '@' || b.email_domain
        END
    END AS email_canonical,
    b.email_status,
    b.email_reason,
    b.address_raw,
    a.address_clean,
    b.city_raw,
    COALESCE(c.canonical, NULLIF(TRIM(COALESCE(b.city_raw, '')), ''))
        AS city_clean,
    b.source_channel,
    b.created_at
FROM base3 b
JOIN name_done n ON n.customer_id = b.customer_id
JOIN addr_done a ON a.customer_id = b.customer_id
LEFT JOIN city_alias c
       ON c.alias = LOWER(TRIM(COALESCE(b.city_raw, '')));

-- ------------------------------------------------------------------
-- v_match_keys: fuzzy-match keys for dedupe (lessons 08-09).
--   name_key_sorted : lower-cased name tokens, sorted, so
--                     "Khan Ahmed" and "Ahmed Khan" collide.
--                     GROUP_CONCAT(... ORDER BY ...) needs
--                     SQLite >= 3.44.
--   skeleton_key    : consonant skeleton -- vowels and 'y' removed,
--                     doubled consonants collapsed, trailing 'h'
--                     dropped. Muhammad/Mohammad -> mhmd,
--                     Hussain/Husain -> hsn, Ayesha/Aisha -> sh.
-- ------------------------------------------------------------------
CREATE VIEW v_match_keys AS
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
           GROUP_CONCAT(token, ' ' ORDER BY token) AS name_key_sorted
    FROM tokens WHERE token IS NOT NULL AND token <> ''
    GROUP BY customer_id
),
skeletons AS (
    SELECT
        customer_id,
        -- Remove vowels + 'y', then collapse doubled consonants.
        -- One REPLACE per character: SQLite has no regex replace,
        -- so the chain IS the technique (order matters: vowels
        -- first, doubles second).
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
    c.phone_e164 AS phone_key,
    c.email_canonical AS email_key,
    s.name_key_sorted,
    -- Drop a trailing 'h' (Fatimah/Fatima, Ayesha/Aisha after the
    -- 'y' removal above). NULL when nothing survives.
    NULLIF(CASE WHEN k.skeleton_raw LIKE '%h'
                THEN SUBSTR(k.skeleton_raw, 1,
                            LENGTH(k.skeleton_raw) - 1)
                ELSE k.skeleton_raw END, '') AS skeleton_key,
    c.city_clean
FROM customers_clean c
LEFT JOIN sorted_names s ON s.customer_id = c.customer_id
JOIN skeletons k ON k.customer_id = c.customer_id;
