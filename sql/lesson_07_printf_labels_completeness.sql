-- Lesson 07: printf formatting, labels, completeness (SAMPLE).
-- Problem: operations need printable artefacts from cleaned data:
-- a stable customer code, a one-line contact card, a courier
-- label, and a completeness score so incomplete records can be
-- chased instead of silently failing at delivery time.
-- Base: customers_clean view (staging_build.sql).
-- Technique:
--   * printf('%04d', id) zero-pads ids ('SL-0042'); printf is
--     SQLite's FORMAT -- same idea as C, %s/%d/%% placeholders.
--   * COALESCE(field, '(no phone)') keeps labels readable where
--     a field is missing instead of printing blank gaps.
--   * Completeness = count of present cleaned fields (name,
--     phone, email, address, city) via summed CASEs; the percent
--     is printf('%d%%', ...) -- note the doubled %% for a
--     literal percent sign.
--   * char(10) embeds real newlines in the courier label.
-- Expected: every row gets a code and label; completeness_score
-- is 0-5 and only fully-clean records reach 5.
SELECT
    customer_id,
    printf('SL-%04d', customer_id) AS customer_code,
    COALESCE(name_clean, '(no name)') AS display_name,
    printf('%s | %s | %s',
           COALESCE(name_clean, '(no name)'),
           COALESCE(phone_display, '(no phone)'),
           COALESCE(email_clean, '(no email)')) AS contact_card,
    printf('%s%s%s, %s%s%s',
           COALESCE(name_clean, '(no name)'), char(10),
           COALESCE(address_clean, '(no address)'),
           COALESCE(city_clean, '(no city)'), char(10),
           COALESCE(phone_display, '(no phone)')) AS courier_label,
    (CASE WHEN name_clean IS NOT NULL THEN 1 ELSE 0 END
     + CASE WHEN phone_e164 IS NOT NULL THEN 1 ELSE 0 END
     + CASE WHEN email_clean IS NOT NULL THEN 1 ELSE 0 END
     + CASE WHEN address_clean IS NOT NULL THEN 1 ELSE 0 END
     + CASE WHEN city_clean IS NOT NULL THEN 1 ELSE 0 END)
        AS completeness_score,
    printf('%d%%',
           ((CASE WHEN name_clean IS NOT NULL THEN 1 ELSE 0 END
             + CASE WHEN phone_e164 IS NOT NULL THEN 1 ELSE 0 END
             + CASE WHEN email_clean IS NOT NULL THEN 1 ELSE 0 END
             + CASE WHEN address_clean IS NOT NULL THEN 1 ELSE 0 END
             + CASE WHEN city_clean IS NOT NULL THEN 1 ELSE 0 END)
            * 100) / 5) AS completeness_pct
FROM customers_clean
ORDER BY customer_id;
