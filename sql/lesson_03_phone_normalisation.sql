-- Lesson 03: Pakistani mobile normalisation to +92 format (SAMPLE).
-- Problem: one number, many costumes: +923001234567,
-- +92 300 1234567, 00923001234567, 0300-1234567, (0300) 1234567,
-- bare 3001234567 -- plus landlines, short numbers and letters
-- that must be REJECTED, not massaged into a wrong number.
-- Technique:
--   1. Strip separators with a REPLACE chain (space, -, (, ), +).
--      A CTE computes `digits` once: SQLite cannot reference a
--      sibling column alias, so without the CTE the chain would
--      have to be pasted into every CASE branch.
--   2. Reduce the prefix with CASE on (prefix, LENGTH) pairs:
--      0092+10 digits, 92+10, trunk 0+10, or bare 10 starting 3.
--      Matching on length AND prefix is what stops a landline
--      (042-35781234 -> national 4235781234) slipping through:
--      a mobile national number must start with 3.
--   3. GLOB '*[^0-9]*' catches letters the REPLACE chain left
--      behind ('03xx-1234567' would otherwise fake a national
--      number '3xx1234567').
--   4. printf builds the display form '+92 300 1234567'.
-- Expected: every valid row has phone_e164 like '+923XXXXXXXXX'
-- (13 chars); invalid/missing rows get NULL + a reason, never a
-- guessed number. checks.py asserts no invalid phone slips through.
WITH stripped AS (
    SELECT
        customer_id,
        phone AS phone_raw,
        REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(
            COALESCE(phone, ''), ' ', ''), '-', ''), '(', ''),
            ')', ''), '+', '') AS digits
    FROM raw_customers
),
reduced AS (
    SELECT
        *,
        CASE
            WHEN digits LIKE '0092%' AND LENGTH(digits) = 14
                THEN SUBSTR(digits, 5)
            WHEN digits LIKE '92%' AND LENGTH(digits) = 12
                THEN SUBSTR(digits, 3)
            WHEN digits LIKE '0%' AND LENGTH(digits) = 11
                THEN SUBSTR(digits, 2)
            WHEN LENGTH(digits) = 10 AND digits LIKE '3%'
                THEN digits
            ELSE NULL
        END AS national,
        CASE
            WHEN TRIM(COALESCE(phone_raw, '')) = '' THEN 'missing'
            WHEN digits LIKE '0092%' AND LENGTH(digits) = 14
                THEN 'intl_0092'
            WHEN digits LIKE '92%' AND LENGTH(digits) = 12
                THEN 'intl_92'
            WHEN digits LIKE '0%' AND LENGTH(digits) = 11
                THEN 'trunk_0'
            WHEN LENGTH(digits) = 10 AND digits LIKE '3%'
                THEN 'bare_national'
            ELSE 'unrecognised'
        END AS format_detected
    FROM stripped
)
SELECT
    customer_id,
    phone_raw,
    digits AS phone_digits,
    format_detected,
    national AS phone_national,
    CASE WHEN status = 'valid' THEN '+92' || national END
        AS phone_e164,
    CASE WHEN status = 'valid'
         THEN printf('+92 %s %s', SUBSTR(national, 1, 3),
                     SUBSTR(national, 4)) END AS phone_display,
    status AS phone_status,
    reason AS phone_reason
FROM (
    SELECT
        *,
        CASE
            WHEN TRIM(COALESCE(phone_raw, '')) = '' THEN 'missing'
            WHEN national IS NOT NULL AND national LIKE '3%'
                 AND digits NOT GLOB '*[^0-9]*'
                THEN 'valid'
            ELSE 'invalid'
        END AS status,
        CASE
            WHEN TRIM(COALESCE(phone_raw, '')) = '' THEN 'missing'
            WHEN digits GLOB '*[A-Za-z]*' THEN 'contains_letters'
            WHEN national IS NOT NULL AND national NOT LIKE '3%'
                THEN 'not_a_mobile_prefix'
            WHEN national IS NULL THEN 'wrong_length'
            WHEN digits GLOB '*[^0-9]*' THEN 'bad_characters'
            ELSE 'ok'
        END AS reason
    FROM reduced
)
ORDER BY customer_id;
