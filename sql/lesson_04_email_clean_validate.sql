-- Lesson 04: email cleaning + validation pattern (SAMPLE).
-- Problem: emails arrive SHOUTED, padded, with spaces around the
-- @, with +tags and googlemail domains -- and some are simply
-- broken (no @, two @, 'gmail..com', no TLD, leading dot).
-- Technique:
--   * Clean first: LOWER(REPLACE(TRIM(email), ' ', '')).
--   * Count @ signs without regex:
--     LENGTH(x) - LENGTH(REPLACE(x, '@', '')).
--   * Split local/domain with INSTR + SUBSTR (guard INSTR = 0).
--   * Validate with LIKE/GLOB patterns: one @, local part not
--     empty and not dot-edged, domain has a dot and a >=2-letter
--     TLD (GLOB '*.[A-Za-z][A-Za-z]*'), no '..' anywhere, and
--     only [a-z0-9@._%+-] characters (GLOB '*[^...]*').
--     This is a pragmatic pattern, NOT full RFC 5322 -- it is
--     the right size for a customer list, and docs/method.md
--     states what it deliberately does not check.
--   * Canonical form for matching: strip the +tag; for Gmail /
--     Googlemail also strip dots in the local part and normalise
--     the domain, because Gmail ignores both.
-- Expected: status is valid / fixed (messy but usable) / invalid
-- / missing, each invalid row carrying one specific reason.
WITH flat AS (
    SELECT
        customer_id,
        email AS email_raw,
        LOWER(REPLACE(TRIM(COALESCE(email, '')), ' ', ''))
            AS email_flat
    FROM raw_customers
),
parts AS (
    SELECT
        *,
        LENGTH(email_flat) - LENGTH(REPLACE(email_flat, '@', ''))
            AS at_count,
        CASE WHEN INSTR(email_flat, '@') > 0
             THEN SUBSTR(email_flat, 1, INSTR(email_flat, '@') - 1)
             ELSE '' END AS local_part,
        CASE WHEN INSTR(email_flat, '@') > 0
             THEN SUBSTR(email_flat, INSTR(email_flat, '@') + 1)
             ELSE '' END AS domain_part
    FROM flat
),
judged AS (
    SELECT
        *,
        CASE
            WHEN email_flat = '' THEN 'missing'
            WHEN at_count = 1
                 AND local_part <> ''
                 AND local_part NOT LIKE '.%'
                 AND local_part NOT LIKE '%.'
                 AND domain_part LIKE '%.%'
                 AND domain_part NOT LIKE '.%'
                 AND domain_part NOT LIKE '%.'
                 AND domain_part GLOB '*.[A-Za-z][A-Za-z]*'
                 AND email_flat NOT LIKE '%..%'
                 AND email_flat NOT GLOB '*[^a-z0-9@._%+-]*'
                THEN CASE WHEN COALESCE(email_raw, '') = email_flat
                          THEN 'valid' ELSE 'fixed' END
            ELSE 'invalid'
        END AS status,
        CASE
            WHEN email_flat = '' THEN 'missing'
            WHEN at_count = 0 THEN 'missing_at_sign'
            WHEN at_count > 1 THEN 'multiple_at_signs'
            WHEN email_flat LIKE '%..%' THEN 'double_dot'
            WHEN local_part LIKE '.%' OR local_part LIKE '%.'
                THEN 'local_dot_edge'
            WHEN local_part = '' THEN 'empty_local'
            WHEN domain_part NOT LIKE '%.%' THEN 'no_tld'
            WHEN domain_part LIKE '.%' OR domain_part LIKE '%.'
                THEN 'domain_dot_edge'
            WHEN domain_part NOT GLOB '*.[A-Za-z][A-Za-z]*'
                THEN 'bad_tld'
            WHEN email_flat GLOB '*[^a-z0-9@._%+-]*'
                THEN 'bad_characters'
            ELSE 'ok'
        END AS reason
    FROM parts
)
SELECT
    customer_id,
    email_raw,
    email_flat,
    local_part AS email_local,
    domain_part AS email_domain,
    at_count,
    status AS email_status,
    reason AS email_reason,
    CASE WHEN status IN ('valid', 'fixed') THEN email_flat END
        AS email_clean,
    CASE WHEN status IN ('valid', 'fixed') THEN
        CASE WHEN domain_part IN ('gmail.com', 'googlemail.com')
             THEN REPLACE(
                      CASE WHEN INSTR(local_part, '+') > 0
                           THEN SUBSTR(local_part, 1,
                                       INSTR(local_part, '+') - 1)
                           ELSE local_part END,
                      '.', '')
                  || '@gmail.com'
             ELSE (CASE WHEN INSTR(local_part, '+') > 0
                        THEN SUBSTR(local_part, 1,
                                    INSTR(local_part, '+') - 1)
                        ELSE local_part END)
                  || '@' || domain_part
        END
    END AS email_canonical
FROM judged
ORDER BY customer_id;
