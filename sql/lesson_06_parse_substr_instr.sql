-- Lesson 06: parsing fields with SUBSTR / INSTR (SAMPLE).
-- Problem: reports need the pieces inside cleaned fields: first
-- and last name, initials for avatars, email local/domain split,
-- and which mobile network a number's prefix belongs to.
-- Base: customers_clean view (staging_build.sql) -- parsing runs
-- on cleaned values, never on raw mess.
-- Technique:
--   * INSTR(x, ' ') finds the first space; SUBSTR cuts around it.
--     INSTR returns 0 when absent, so single-token names need the
--     CASE guard (else SUBSTR(x, 1, -1) silently returns '').
--   * Last token without a reverse-search function: this pack's
--     names are two tokens after cleaning, so "everything after
--     the first space" is the surname. docs/method.md shows the
--     recursive variant for longer names.
--   * Operator from prefix ranges with CAST(SUBSTR(...) AS
--     INTEGER) BETWEEN. HONEST LIMIT: mobile number portability
--     means the prefix shows the ORIGINAL network, not necessarily
--     the current one -- label it 'prefix network' in reports.
-- Expected: NULL pieces wherever the source field is missing or
-- invalid; operator only for valid mobiles.
SELECT
    customer_id,
    name_clean,
    CASE
        WHEN name_clean IS NULL THEN NULL
        WHEN INSTR(name_clean, ' ') = 0 THEN name_clean
        ELSE SUBSTR(name_clean, 1, INSTR(name_clean, ' ') - 1)
    END AS first_name,
    CASE
        WHEN name_clean IS NULL OR INSTR(name_clean, ' ') = 0
            THEN NULL
        ELSE SUBSTR(name_clean, INSTR(name_clean, ' ') + 1)
    END AS last_name,
    CASE
        WHEN name_clean IS NULL THEN NULL
        WHEN INSTR(name_clean, ' ') = 0
            THEN UPPER(SUBSTR(name_clean, 1, 1))
        ELSE UPPER(SUBSTR(name_clean, 1, 1))
             || UPPER(SUBSTR(name_clean,
                             INSTR(name_clean, ' ') + 1, 1))
    END AS initials,
    email_clean,
    CASE WHEN email_clean IS NULL THEN NULL
         ELSE SUBSTR(email_clean, 1, INSTR(email_clean, '@') - 1)
    END AS email_local,
    CASE WHEN email_clean IS NULL THEN NULL
         ELSE SUBSTR(email_clean, INSTR(email_clean, '@') + 1)
    END AS email_domain,
    phone_e164,
    CASE WHEN phone_e164 IS NULL THEN NULL
         ELSE SUBSTR(phone_e164, 4, 3) END AS phone_prefix,
    CASE
        WHEN phone_e164 IS NULL THEN NULL
        WHEN CAST(SUBSTR(phone_e164, 4, 3) AS INTEGER)
             BETWEEN 300 AND 309 THEN 'Jazz'
        WHEN CAST(SUBSTR(phone_e164, 4, 3) AS INTEGER)
             BETWEEN 310 AND 319 THEN 'Zong'
        WHEN CAST(SUBSTR(phone_e164, 4, 3) AS INTEGER)
             BETWEEN 320 AND 329 THEN 'Jazz (ex-Warid)'
        WHEN CAST(SUBSTR(phone_e164, 4, 3) AS INTEGER)
             BETWEEN 330 AND 339 THEN 'Ufone'
        WHEN CAST(SUBSTR(phone_e164, 4, 3) AS INTEGER)
             BETWEEN 340 AND 349 THEN 'Telenor'
        WHEN CAST(SUBSTR(phone_e164, 4, 3) AS INTEGER) = 355
            THEN 'SCOM'
        ELSE 'Other'
    END AS prefix_network
FROM customers_clean
ORDER BY customer_id;
