# Mini #42 - SQL String Functions & Text Cleaning Pack

**SAMPLE / DEMO data only.** I invented Saffron Lane Home Textiles
(a fictional home-textiles retailer) for this pack - a fresh
fictional name, checked unused across my earlier projects, not
reused. Every customer, phone, email and address is fictional.
I never claim this as real client work.

**Why I built this pack:** dirty text is where analyst time
actually goes. The same customer is 'AHMED KHAN', 'khan, ahmed'
and 'Mr. Ahmed Khan'; his number is +92, 0092, 03xx and
(0300) 1234567 on four different orders; her email is SHOUTED
with spaces around the @. This pack cleans 815 messy
SAMPLE customer records in pure SQL - TRIM/case, a recursive-CTE
title-case workaround, Pakistani phone normalisation to +92,
email validation patterns, abbreviation expansion from a lookup
table, printf labels, fuzzy-match keys and a scored dedupe
self-join - and every result is recomputed independently in
pure Python by `src/checks.py`, including dedupe precision and
recall against the planted ground truth.

## Business question

"Given 815 customer records collected from walk-ins,
WhatsApp, the website, Facebook and referrals - with inconsistent
casing and spacing, nine phone formats, damaged emails,
abbreviated addresses, city aliases, missing fields and
170 duplicate re-registrations under
variant spellings - can SQL string functions alone produce a
clean, contactable customer master, and prove how good the
dedupe is?"

## Headline numbers (verified, SAMPLE data)

| Measure | Value |
|---|---|
| Raw rows in | 815 customer records, 645 true people (170 duplicate rows planted) |
| Names standardised | 431 changed to title-case standard form; 3 missing |
| Phones normalised to +92 | 741 valid (659 reformatted, 82 already E.164); 21 invalid rejected with reasons, 53 missing |
| Emails | 465 already valid, 224 fixed (case/spaces), 36 invalid with reasons, 90 missing |
| Addresses | 1458 abbreviation expansions across 616 rows; 37 missing |
| Cities standardised | 309 alias/case variants mapped (Lhr -> Lahore, ...); 3 missing |
| Dedupe candidate pairs | 180 found of 205 true pairs - precision 99.4%, recall 87.3% (1 false pair, 26 missed) |
| Quality grades | A 606 / B 152 / C 57; 57 rows in the review queue |
| Complete records (5/5 fields) | 606 of 815 |
| Already-clean rows untouched | 19 rows byte-identical after cleaning (planted clean block + luck) |

![Defects before vs after cleaning](outputs/chart_defects_before_after.png)

## The 10 lessons

Each lesson in `sql/` is a commented, runnable query (problem,
technique, expected result in the header); `src/build.py`
executes it against the SQLite database and writes
`outputs/<lesson>.csv`. `sql/staging_build.sql` builds the
lookup tables plus the `customers_clean` and `v_match_keys`
views the later lessons stand on.

| # | Lesson | Question | Technique | Rows out |
|---|---|---|---|---|
| 1 | **TRIM, case & whitespace** (`sql/lesson_01_trim_case_whitespace.sql`) | Four spellings of one name group as four customers | TRIM, UPPER/LOWER keys, nested-REPLACE space collapse | 815 |
| 2 | **Name title-case workaround** (`sql/lesson_02_name_title_case.sql`) | Display names in one shape: 'Ahmed Khan' | Comma swap, honorific strip, recursive-CTE title-case | 815 |
| 3 | **Phone normalisation (+92)** (`sql/lesson_03_phone_normalisation.sql`) | One number, nine costumes; landlines must be rejected | REPLACE chain, prefix+LENGTH CASE, GLOB letter trap, printf | 815 |
| 4 | **Email clean + validate** (`sql/lesson_04_email_clean_validate.sql`) | SHOUTED, spaced, +tagged -- and genuinely broken emails | LOWER/TRIM, @ counting, LIKE/GLOB pattern, canonical form | 815 |
| 5 | **Abbreviations + city aliases** (`sql/lesson_05_address_abbreviations_city.sql`) | 'H# 12, St# 4, Blk C, Lhr' vs the courier-ready form | Lookup table + recursive REPLACE, city alias JOIN | 815 |
| 6 | **Parsing with SUBSTR/INSTR** (`sql/lesson_06_parse_substr_instr.sql`) | First/last name, initials, email parts, prefix network | INSTR guards, SUBSTR cuts, CAST prefix ranges | 815 |
| 7 | **printf labels + completeness** (`sql/lesson_07_printf_labels_completeness.sql`) | Customer codes, contact cards, courier labels, 0-5 score | printf %04d/%%, COALESCE placeholders, char(10) | 815 |
| 8 | **Fuzzy-match keys** (`sql/lesson_08_match_keys.sql`) | Keys that collide for Muhammad/Mohammad, not for strangers | Sorted-token key, consonant skeleton, canonical keys | 815 |
| 9 | **Dedupe candidate pairs** (`sql/lesson_09_dedupe_candidate_pairs.sql`) | Which rows are the same customer twice? | Self-join blocking, weighted evidence score, MATERIALIZED | 180 |
| 10 | **Clean customer master** (`sql/lesson_10_clean_customer_master.sql`) | One trustworthy table + review queue | Quality grades A/B/C, needs_review with reasons | 815 |

## How to run

```bash
pip install -r requirements.txt
python3 src/build.py    # regenerate data + DB + outputs + docs + summary.json
python3 src/checks.py   # independent verification (exit 0 = pass)
```

SQLite is Python's built-in `sqlite3` (3.45.1 in
the build run; `GROUP_CONCAT(... ORDER BY ...)` in Lessons
08-09 needs SQLite >= 3.44); only the chart needs matplotlib
(pinned).

## Outputs

`outputs/` holds per-lesson result CSVs, the before/after defect
chart and `summary.json` (every headline number above).
`data/raw/` holds the messy SAMPLE input plus the ground-truth
person mapping used to score dedupe honestly. The SQLite
database is rebuilt by `src/build.py` and is gitignored.

## Honest limits

- Email validation is a pragmatic pattern, not RFC 5322; it will
  accept some undeliverable addresses and reject rare legal ones.
- Phone "prefix network" is the ORIGINAL network; number
  portability means it may not be the current one.
- Title-case works per space-separated token; hyphenated and
  apostrophe names need the extension noted in `docs/method.md`.
- Dedupe recall is 87.3%, not 100%: duplicates that
  lost BOTH phone and email (or broke both) cannot reach the
  evidence threshold - by design, because loosening it merges
  namesakes and households. The 26 missed pairs
  are the price of 99.4% precision, stated plainly.
- Address case is preserved ('HOUSE 12...' stays shouted);
  only abbreviations are expanded.
