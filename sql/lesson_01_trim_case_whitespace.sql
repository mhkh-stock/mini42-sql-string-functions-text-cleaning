-- Lesson 01: TRIM, UPPER/LOWER and whitespace collapse (SAMPLE).
-- Problem: the same name arrives as 'AHMED KHAN', 'ahmed khan',
-- '  Ahmed   Khan ' and 'Ahmed  Khan'. Grouping or joining on the
-- raw value treats these as four different customers.
-- Technique:
--   * TRIM(x) removes leading/trailing SPACES (only spaces by
--     default -- TRIM(x, chars) for other characters).
--   * SQLite has no regex replace, so collapsing runs of spaces
--     is nested REPLACE(x, '  ', ' '): each pass at least halves
--     every run, four passes collapse up to 16 spaces.
--   * UPPER/LOWER give a case-insensitive comparison key; note
--     they only fold ASCII in stock SQLite.
--   * LENGTH before/after proves what changed, per row.
-- Expected: one row per customer; the flag columns count exactly
-- how many names carried each defect (summarised in README).
SELECT
    customer_id,
    full_name AS name_raw,
    LENGTH(COALESCE(full_name, '')) AS len_raw,
    TRIM(COALESCE(full_name, '')) AS name_trimmed,
    TRIM(REPLACE(REPLACE(REPLACE(REPLACE(
        COALESCE(full_name, ''), '  ', ' '), '  ', ' '),
        '  ', ' '), '  ', ' ')) AS name_collapsed,
    UPPER(TRIM(COALESCE(full_name, ''))) AS name_upper_key,
    LOWER(TRIM(COALESCE(full_name, ''))) AS name_lower_key,
    CASE WHEN COALESCE(full_name, '')
              <> TRIM(COALESCE(full_name, ''))
         THEN 1 ELSE 0 END AS had_edge_spaces,
    CASE WHEN COALESCE(full_name, '') LIKE '%  %'
         THEN 1 ELSE 0 END AS had_double_space,
    CASE WHEN TRIM(COALESCE(full_name, '')) <> ''
              AND TRIM(full_name) = UPPER(TRIM(full_name))
              AND TRIM(full_name) <> LOWER(TRIM(full_name))
         THEN 1 ELSE 0 END AS was_all_upper,
    CASE WHEN TRIM(COALESCE(full_name, '')) <> ''
              AND TRIM(full_name) = LOWER(TRIM(full_name))
              AND TRIM(full_name) <> UPPER(TRIM(full_name))
         THEN 1 ELSE 0 END AS was_all_lower
FROM raw_customers
ORDER BY customer_id;
