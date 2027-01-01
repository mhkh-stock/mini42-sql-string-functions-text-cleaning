# Documentation - Mini #42 SQL String Functions & Text Cleaning Pack

SAMPLE data only (fictional Saffron Lane Home Textiles). This
file is the file-by-file reference; `docs/method.md` covers the
design decisions, `README.md` the headlines.

## Layout

```
README.md            headlines, lessons table, how to run, limits
DOCUMENTATION.md     this file
LICENSE              proprietary, all rights reserved
requirements.txt     matplotlib only (chart); cleaning is pure SQL
data/README.md       what the SAMPLE data is and how it is planted
data/raw/customers_messy_SAMPLE.csv   815 messy records
data/raw/ground_truth_SAMPLE.csv      true person per row (dedupe scoring)
data/saffron_lane_SAMPLE.db           rebuildable SQLite output (not uploaded)
sql/staging_build.sql                 abbrev_map, city_alias, customers_clean, v_match_keys
sql/lesson_01..10_*.sql               the ten commented lesson queries
src/generate_data.py                  deterministic messy-data generator (seed 20270101)
src/common.py                         paths + DB loader
src/build.py                          regenerate everything, write outputs + docs
src/checks.py                         independent Python verification (exit 0 = pass)
docs/method.md                        method, trade-offs, failure catalogue
outputs/                              summary.json, lesson CSVs, chart PNG
```

## Data flow

`generate_data.py` writes the raw CSVs -> `common.load_db()`
loads `raw_customers` and applies `staging_build.sql` ->
`build.py` runs each lesson query, writes `outputs/<lesson>.csv`,
computes `summary.json` from the same results, draws the chart
and regenerates the docs so numbers can never drift from outputs.

## Key definitions

- **Valid phone**: after stripping separators, one of the four
  accepted prefix shapes reduces to a 10-digit national number
  starting with 3, with no letters anywhere. Stored as E.164
  (`+92` + national) and display form (`+92 3XX XXXXXXX`).
- **Valid email**: exactly one @, non-empty local part not
  dot-edged, dotted domain with >=2-letter TLD, no `..`, only
  `[a-z0-9@._%+-]`. `fixed` = valid only after case/space repair.
- **Canonical email**: +tag stripped; Gmail/Googlemail dots
  stripped and domain normalised to gmail.com.
- **Skeleton key**: lower-cased name, spaces/vowels/'y' removed,
  doubled consonants collapsed, trailing 'h' dropped.
- **Dedupe score**: phone 40 + email 40 + sorted-name 30 +
  skeleton-and-city 20; candidate at >= 60.
- **Quality grade**: A complete+contactable, B contactable with
  gaps, C needs review (missing name or invalid phone/email).
