-- Lesson 09: duplicate candidate pairs via self-join (SAMPLE).
-- Problem: which rows are the same customer twice? Exact-key
-- joins are too strict (variant spellings), name-only joins are
-- too loose (two different Ahmed Khans in Lahore, family members
-- sharing one phone). The answer is scored evidence.
-- Base: v_match_keys (staging_build.sql, derived in Lesson 08).
-- Technique:
--   * Self-join with a.customer_id < b.customer_id so each pair
--     appears once and never pairs a row with itself.
--   * The ON clause is the BLOCKING rule (share a phone, an
--     email, a sorted name, or skeleton+city) -- it keeps the
--     join small; the score then weighs the evidence:
--       phone match 40, email match 40, sorted-name match 30,
--       skeleton+city match 20. Threshold >= 60.
--     Why these weights: a shared phone ALONE (40) is a household,
--     not proof; an identical name+city ALONE (30+20=50) is a
--     namesake trap planted in this data. Phone or email PLUS
--     name evidence (60+) is a duplicate. Weights are a policy
--     choice -- checks.py scores the result against the planted
--     ground truth (precision/recall) so the choice is measured,
--     not asserted.
--   * NULL keys never match: NULL = NULL is not true in SQL,
--     which is exactly the behaviour wanted here.
--   * AS MATERIALIZED matters: v_match_keys sits on recursive
--     CTEs, and a self-join over the raw view makes SQLite
--     recompute the cleaning per pair (39.7s on this SAMPLE).
--     Materialising the keys once brings it under a second --
--     measured, not guessed.
-- Expected: candidate pairs with per-signal flags and a readable
-- match_reasons string, highest score first.
WITH keys AS MATERIALIZED (SELECT * FROM v_match_keys),
     clean AS MATERIALIZED (
         SELECT customer_id, name_clean, city_clean
         FROM customers_clean)
SELECT
    a.customer_id AS customer_id_a,
    b.customer_id AS customer_id_b,
    ca.name_clean AS name_a,
    cb.name_clean AS name_b,
    ca.city_clean AS city_a,
    cb.city_clean AS city_b,
    CASE WHEN a.phone_key IS NOT NULL
              AND a.phone_key = b.phone_key
         THEN 1 ELSE 0 END AS phone_match,
    CASE WHEN a.email_key IS NOT NULL
              AND a.email_key = b.email_key
         THEN 1 ELSE 0 END AS email_match,
    CASE WHEN a.name_key_sorted IS NOT NULL
              AND a.name_key_sorted = b.name_key_sorted
         THEN 1 ELSE 0 END AS name_sorted_match,
    CASE WHEN a.skeleton_key IS NOT NULL
              AND a.skeleton_key = b.skeleton_key
              AND a.city_clean IS NOT NULL
              AND a.city_clean = b.city_clean
         THEN 1 ELSE 0 END AS skeleton_city_match,
    (CASE WHEN a.phone_key IS NOT NULL
               AND a.phone_key = b.phone_key THEN 40 ELSE 0 END
     + CASE WHEN a.email_key IS NOT NULL
                 AND a.email_key = b.email_key THEN 40 ELSE 0 END
     + CASE WHEN a.name_key_sorted IS NOT NULL
                 AND a.name_key_sorted = b.name_key_sorted
            THEN 30 ELSE 0 END
     + CASE WHEN a.skeleton_key IS NOT NULL
                 AND a.skeleton_key = b.skeleton_key
                 AND a.city_clean IS NOT NULL
                 AND a.city_clean = b.city_clean
            THEN 20 ELSE 0 END) AS match_score,
    TRIM(
        CASE WHEN a.phone_key IS NOT NULL
                  AND a.phone_key = b.phone_key
             THEN 'phone ' ELSE '' END
        || CASE WHEN a.email_key IS NOT NULL
                     AND a.email_key = b.email_key
                THEN 'email ' ELSE '' END
        || CASE WHEN a.name_key_sorted IS NOT NULL
                     AND a.name_key_sorted = b.name_key_sorted
                THEN 'name ' ELSE '' END
        || CASE WHEN a.skeleton_key IS NOT NULL
                     AND a.skeleton_key = b.skeleton_key
                     AND a.city_clean IS NOT NULL
                     AND a.city_clean = b.city_clean
                THEN 'skeleton+city' ELSE '' END)
        AS match_reasons
FROM keys a
JOIN keys b ON a.customer_id < b.customer_id
JOIN clean ca ON ca.customer_id = a.customer_id
JOIN clean cb ON cb.customer_id = b.customer_id
WHERE (a.phone_key IS NOT NULL AND a.phone_key = b.phone_key)
   OR (a.email_key IS NOT NULL AND a.email_key = b.email_key)
   OR (a.name_key_sorted IS NOT NULL
       AND a.name_key_sorted = b.name_key_sorted)
   OR (a.skeleton_key IS NOT NULL
       AND a.skeleton_key = b.skeleton_key
       AND a.city_clean IS NOT NULL AND a.city_clean = b.city_clean)
GROUP BY a.customer_id, b.customer_id
HAVING match_score >= 60
ORDER BY match_score DESC, a.customer_id, b.customer_id;
