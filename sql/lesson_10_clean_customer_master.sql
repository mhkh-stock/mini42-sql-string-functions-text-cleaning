-- Lesson 10: the clean customer master + quality grade (SAMPLE).
-- Problem: after nine lessons of technique, operations need ONE
-- table they can trust: cleaned fields only, a completeness
-- score, a quality grade, and an explicit review flag for rows
-- cleaning could not rescue (invalid phone/email, missing name).
-- Base: customers_clean view (staging_build.sql) -- this is the
-- production shape the earlier lessons build toward.
-- Technique:
--   * COALESCE(NULLIF(...)) patterns already applied in the view;
--     here CASE grades the result: A = complete and contactable,
--     B = contactable but something missing, C = needs review.
--   * needs_review is 1 exactly when a human must look: no name,
--     or a phone/email that was present but invalid (missing is
--     a chase-up, invalid is a data-entry fix -- different queues,
--     so review_reason names which).
--   * Raw values stay one join away in raw_customers; the master
--     never overwrites evidence.
-- Expected: one row per customer; grade counts and review queue
-- size are headline numbers in README, recomputed by checks.py.
SELECT
    customer_id,
    printf('SL-%04d', customer_id) AS customer_code,
    name_clean,
    phone_display,
    phone_e164,
    email_clean,
    address_clean,
    city_clean,
    (CASE WHEN name_clean IS NOT NULL THEN 1 ELSE 0 END
     + CASE WHEN phone_e164 IS NOT NULL THEN 1 ELSE 0 END
     + CASE WHEN email_clean IS NOT NULL THEN 1 ELSE 0 END
     + CASE WHEN address_clean IS NOT NULL THEN 1 ELSE 0 END
     + CASE WHEN city_clean IS NOT NULL THEN 1 ELSE 0 END)
        AS completeness_score,
    CASE
        WHEN name_clean IS NULL
             OR phone_status = 'invalid'
             OR email_status = 'invalid' THEN 'C'
        WHEN phone_e164 IS NOT NULL AND email_clean IS NOT NULL
             AND address_clean IS NOT NULL
             AND city_clean IS NOT NULL THEN 'A'
        ELSE 'B'
    END AS quality_grade,
    CASE WHEN name_clean IS NULL
              OR phone_status = 'invalid'
              OR email_status = 'invalid'
         THEN 1 ELSE 0 END AS needs_review,
    TRIM(
        CASE WHEN name_clean IS NULL THEN 'missing_name ' ELSE '' END
        || CASE WHEN phone_status = 'invalid'
                THEN 'invalid_phone:' || phone_reason || ' '
                ELSE '' END
        || CASE WHEN email_status = 'invalid'
                THEN 'invalid_email:' || email_reason
                ELSE '' END) AS review_reason,
    source_channel,
    created_at
FROM customers_clean
ORDER BY customer_id;
