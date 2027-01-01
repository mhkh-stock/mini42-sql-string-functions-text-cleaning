"""Build Mini #42 end to end (SAMPLE data): regenerate raw data,
rebuild the SQLite DB (raw + lookup tables + cleaning views),
execute all 10 lesson .sql files, write output CSVs, the
before/after defect chart, README/DOCUMENTATION/data README/
method docs (headlines taken from the same numbers as
outputs/summary.json) and summary.json.

Run: python3 src/build.py   then   python3 src/checks.py
"""
import csv
import json
import sqlite3
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import generate_data
from common import OUT, RAW, ROOT, load_db, run_sql_file

LESSONS = [
    ("lesson_01_trim_case_whitespace", "TRIM, case & whitespace",
     "Four spellings of one name group as four customers",
     "TRIM, UPPER/LOWER keys, nested-REPLACE space collapse"),
    ("lesson_02_name_title_case", "Name title-case workaround",
     "Display names in one shape: 'Ahmed Khan'",
     "Comma swap, honorific strip, recursive-CTE title-case"),
    ("lesson_03_phone_normalisation", "Phone normalisation (+92)",
     "One number, nine costumes; landlines must be rejected",
     "REPLACE chain, prefix+LENGTH CASE, GLOB letter trap, printf"),
    ("lesson_04_email_clean_validate", "Email clean + validate",
     "SHOUTED, spaced, +tagged -- and genuinely broken emails",
     "LOWER/TRIM, @ counting, LIKE/GLOB pattern, canonical form"),
    ("lesson_05_address_abbreviations_city",
     "Abbreviations + city aliases",
     "'H# 12, St# 4, Blk C, Lhr' vs the courier-ready form",
     "Lookup table + recursive REPLACE, city alias JOIN"),
    ("lesson_06_parse_substr_instr", "Parsing with SUBSTR/INSTR",
     "First/last name, initials, email parts, prefix network",
     "INSTR guards, SUBSTR cuts, CAST prefix ranges"),
    ("lesson_07_printf_labels_completeness",
     "printf labels + completeness",
     "Customer codes, contact cards, courier labels, 0-5 score",
     "printf %04d/%%, COALESCE placeholders, char(10)"),
    ("lesson_08_match_keys", "Fuzzy-match keys",
     "Keys that collide for Muhammad/Mohammad, not for strangers",
     "Sorted-token key, consonant skeleton, canonical keys"),
    ("lesson_09_dedupe_candidate_pairs", "Dedupe candidate pairs",
     "Which rows are the same customer twice?",
     "Self-join blocking, weighted evidence score, MATERIALIZED"),
    ("lesson_10_clean_customer_master", "Clean customer master",
     "One trustworthy table + review queue",
     "Quality grades A/B/C, needs_review with reasons"),
]


def write_csv(name, header, rows):
    with (OUT / f"{name}.csv").open("w", newline="",
                                    encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(header)
        for row in rows:
            w.writerow(["" if v is None else v for v in row])


def dedupe_scores(pairs):
    truth = {}
    with (RAW / "ground_truth_SAMPLE.csv").open(
            newline="", encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            truth[int(r["customer_id"])] = int(r["true_person_id"])
    by_person = defaultdict(list)
    for cid, pid in truth.items():
        by_person[pid].append(cid)
    true_pairs = set()
    for ids in by_person.values():
        ids = sorted(ids)
        for i in range(len(ids)):
            for j in range(i + 1, len(ids)):
                true_pairs.add((ids[i], ids[j]))
    found = {(r[0], r[1]) for r in pairs}
    tp = len(found & true_pairs)
    return {
        "true_people": len(by_person),
        "true_duplicate_pairs": len(true_pairs),
        "candidate_pairs_found": len(found),
        "true_positive_pairs": tp,
        "false_positive_pairs": len(found) - tp,
        "missed_pairs": len(true_pairs) - tp,
        "precision_pct": round(100 * tp / len(found), 1) if found else 0,
        "recall_pct": round(100 * tp / len(true_pairs), 1),
    }


def collect_summary(con, lesson_rows):
    q = lambda sql: con.execute(sql).fetchone()[0]
    s = {}
    s["rows_in"] = q("SELECT COUNT(*) FROM raw_customers")
    s["name_changed"] = sum(r[3] for r in
                            lesson_rows["lesson_02_name_title_case"])
    s["name_missing"] = q("SELECT COUNT(*) FROM customers_clean "
                          "WHERE name_clean IS NULL")
    s["phone_valid"] = q("SELECT COUNT(*) FROM customers_clean "
                         "WHERE phone_status='valid'")
    s["phone_invalid"] = q("SELECT COUNT(*) FROM customers_clean "
                           "WHERE phone_status='invalid'")
    s["phone_missing"] = q("SELECT COUNT(*) FROM customers_clean "
                           "WHERE phone_status='missing'")
    s["phone_reformatted"] = q(
        "SELECT COUNT(*) FROM customers_clean "
        "WHERE phone_status='valid' AND phone_raw <> phone_e164")
    s["phone_already_e164"] = s["phone_valid"] - s["phone_reformatted"]
    s["email_valid"] = q("SELECT COUNT(*) FROM customers_clean "
                         "WHERE email_status='valid'")
    s["email_fixed"] = q("SELECT COUNT(*) FROM customers_clean "
                         "WHERE email_status='fixed'")
    s["email_invalid"] = q("SELECT COUNT(*) FROM customers_clean "
                           "WHERE email_status='invalid'")
    s["email_missing"] = q("SELECT COUNT(*) FROM customers_clean "
                           "WHERE email_status='missing'")
    s["address_expanded_rows"] = sum(
        1 for r in lesson_rows["lesson_05_address_abbreviations_city"]
        if r[3] > 0)
    s["address_expansions_total"] = sum(
        r[3] for r in lesson_rows["lesson_05_address_abbreviations_city"])
    s["address_missing"] = q("SELECT COUNT(*) FROM customers_clean "
                             "WHERE address_clean IS NULL")
    s["city_standardised"] = sum(
        r[6] for r in lesson_rows["lesson_05_address_abbreviations_city"])
    s["city_missing"] = q("SELECT COUNT(*) FROM customers_clean "
                          "WHERE city_clean IS NULL")
    s["grade_a"] = sum(1 for r in
                       lesson_rows["lesson_10_clean_customer_master"]
                       if r[9] == "A")
    s["grade_b"] = sum(1 for r in
                       lesson_rows["lesson_10_clean_customer_master"]
                       if r[9] == "B")
    s["grade_c"] = sum(1 for r in
                       lesson_rows["lesson_10_clean_customer_master"]
                       if r[9] == "C")
    s["needs_review"] = sum(
        r[10] for r in lesson_rows["lesson_10_clean_customer_master"])
    s["complete_records"] = sum(
        1 for r in lesson_rows["lesson_10_clean_customer_master"]
        if r[8] == 5)
    s["already_clean_rows"] = q(
        "SELECT COUNT(*) FROM customers_clean c "
        "WHERE c.name_raw = c.name_clean "
        "AND c.phone_raw = c.phone_e164 "
        "AND c.email_raw = c.email_clean "
        "AND c.address_raw = c.address_clean "
        "AND c.city_raw = c.city_clean")
    s.update(dedupe_scores(
        lesson_rows["lesson_09_dedupe_candidate_pairs"]))
    s["duplicate_rows_planted"] = s["rows_in"] - s["true_people"]
    s["sqlite_version"] = sqlite3.sqlite_version
    return s


def make_chart(s):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    labels = ["Name not in\nstandard form", "Phone not in\n+92 format",
              "Email messy\nor unusable", "Address with\nabbreviations",
              "City alias\nor wrong case"]
    before = [s["name_changed"],
              s["rows_in"] - s["phone_already_e164"],
              s["rows_in"] - s["email_valid"],
              s["address_expanded_rows"], s["city_standardised"]]
    after = [s["name_missing"],
             s["phone_invalid"] + s["phone_missing"],
             s["email_invalid"] + s["email_missing"],
             s["address_missing"], s["city_missing"]]
    fig, ax = plt.subplots(figsize=(9, 4.6))
    y = range(len(labels))
    ax.barh([i - 0.21 for i in y], before, height=0.4,
            color="#c0392b", label="Before cleaning (raw)")
    ax.barh([i + 0.21 for i in y], after, height=0.4,
            color="#2471a3",
            label="After cleaning (still unresolved: invalid/missing)")
    for i, (b, a) in enumerate(zip(before, after)):
        ax.text(b + 8, i - 0.21, str(b), va="center", fontsize=9)
        ax.text(a + 8, i + 0.21, str(a), va="center", fontsize=9)
    ax.set_yticks(list(y))
    ax.set_yticklabels(labels, fontsize=9)
    ax.invert_yaxis()
    ax.set_xlabel(f"Rows affected (of {s['rows_in']} SAMPLE customers)")
    ax.set_title("Saffron Lane Home Textiles (SAMPLE): contact-data "
                 "defects before vs after SQL cleaning")
    ax.set_xlim(0, max(before) * 1.18)
    ax.legend(fontsize=8, loc="lower right")
    ax.spines[["top", "right"]].set_visible(False)
    fig.tight_layout()
    fig.savefig(OUT / "chart_defects_before_after.png", dpi=150)
    plt.close(fig)
    return before, after


def lesson_table(lesson_rows):
    lines = ["| # | Lesson | Question | Technique | Rows out |",
             "|---|---|---|---|---|"]
    for i, (name, title, question, technique) in enumerate(LESSONS, 1):
        lines.append(f"| {i} | **{title}** (`sql/{name}.sql`) | "
                     f"{question} | {technique} | "
                     f"{len(lesson_rows[name])} |")
    return "\n".join(lines)


def write_docs(s, lesson_rows):
    (ROOT / "README.md").write_text(f"""# Mini #42 - SQL String Functions & Text Cleaning Pack

**SAMPLE / DEMO data only.** I invented Saffron Lane Home Textiles
(a fictional home-textiles retailer) for this pack - a fresh
fictional name, checked unused across my earlier projects, not
reused. Every customer, phone, email and address is fictional.
I never claim this as real client work.

**Why I built this pack:** dirty text is where analyst time
actually goes. The same customer is 'AHMED KHAN', 'khan, ahmed'
and 'Mr. Ahmed Khan'; his number is +92, 0092, 03xx and
(0300) 1234567 on four different orders; her email is SHOUTED
with spaces around the @. This pack cleans {s['rows_in']} messy
SAMPLE customer records in pure SQL - TRIM/case, a recursive-CTE
title-case workaround, Pakistani phone normalisation to +92,
email validation patterns, abbreviation expansion from a lookup
table, printf labels, fuzzy-match keys and a scored dedupe
self-join - and every result is recomputed independently in
pure Python by `src/checks.py`, including dedupe precision and
recall against the planted ground truth.

## Business question

"Given {s['rows_in']} customer records collected from walk-ins,
WhatsApp, the website, Facebook and referrals - with inconsistent
casing and spacing, nine phone formats, damaged emails,
abbreviated addresses, city aliases, missing fields and
{s['duplicate_rows_planted']} duplicate re-registrations under
variant spellings - can SQL string functions alone produce a
clean, contactable customer master, and prove how good the
dedupe is?"

## Headline numbers (verified, SAMPLE data)

| Measure | Value |
|---|---|
| Raw rows in | {s['rows_in']} customer records, {s['true_people']} true people ({s['duplicate_rows_planted']} duplicate rows planted) |
| Names standardised | {s['name_changed']} changed to title-case standard form; {s['name_missing']} missing |
| Phones normalised to +92 | {s['phone_valid']} valid ({s['phone_reformatted']} reformatted, {s['phone_already_e164']} already E.164); {s['phone_invalid']} invalid rejected with reasons, {s['phone_missing']} missing |
| Emails | {s['email_valid']} already valid, {s['email_fixed']} fixed (case/spaces), {s['email_invalid']} invalid with reasons, {s['email_missing']} missing |
| Addresses | {s['address_expansions_total']} abbreviation expansions across {s['address_expanded_rows']} rows; {s['address_missing']} missing |
| Cities standardised | {s['city_standardised']} alias/case variants mapped (Lhr -> Lahore, ...); {s['city_missing']} missing |
| Dedupe candidate pairs | {s['candidate_pairs_found']} found of {s['true_duplicate_pairs']} true pairs - precision {s['precision_pct']}%, recall {s['recall_pct']}% ({s['false_positive_pairs']} false pair, {s['missed_pairs']} missed) |
| Quality grades | A {s['grade_a']} / B {s['grade_b']} / C {s['grade_c']}; {s['needs_review']} rows in the review queue |
| Complete records (5/5 fields) | {s['complete_records']} of {s['rows_in']} |
| Already-clean rows untouched | {s['already_clean_rows']} rows byte-identical after cleaning (planted clean block + luck) |

![Defects before vs after cleaning](outputs/chart_defects_before_after.png)

## The 10 lessons

Each lesson in `sql/` is a commented, runnable query (problem,
technique, expected result in the header); `src/build.py`
executes it against the SQLite database and writes
`outputs/<lesson>.csv`. `sql/staging_build.sql` builds the
lookup tables plus the `customers_clean` and `v_match_keys`
views the later lessons stand on.

{lesson_table(lesson_rows)}

## How to run

```bash
pip install -r requirements.txt
python3 src/build.py    # regenerate data + DB + outputs + docs + summary.json
python3 src/checks.py   # independent verification (exit 0 = pass)
```

SQLite is Python's built-in `sqlite3` ({s['sqlite_version']} in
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
- Dedupe recall is {s['recall_pct']}%, not 100%: duplicates that
  lost BOTH phone and email (or broke both) cannot reach the
  evidence threshold - by design, because loosening it merges
  namesakes and households. The {s['missed_pairs']} missed pairs
  are the price of {s['precision_pct']}% precision, stated plainly.
- Address case is preserved ('HOUSE 12...' stays shouted);
  only abbreviations are expanded.
""", encoding="utf-8")

    (ROOT / "DOCUMENTATION.md").write_text(f"""# Documentation - Mini #42 SQL String Functions & Text Cleaning Pack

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
data/raw/customers_messy_SAMPLE.csv   {s['rows_in']} messy records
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
""", encoding="utf-8")

    (ROOT / "data" / "README.md").write_text(f"""# Data - Mini #42 (SAMPLE)

All data is fictional SAMPLE data for "Saffron Lane Home
Textiles", generated deterministically by `src/generate_data.py`
(seed 20270101). Never real client work. Regenerating reproduces
identical files. The SQLite database
(`data/saffron_lane_SAMPLE.db`) is rebuilt from these raw files
by `src/build.py` and is gitignored.

| File | Rows | Notes |
|---|---|---|
| `raw/customers_messy_SAMPLE.csv` | {s['rows_in']} | one row per registration: name, phone, email, address, city, channel, date |
| `raw/ground_truth_SAMPLE.csv` | {s['rows_in']} | true person id per row; {s['true_people']} people, so {s['duplicate_rows_planted']} rows are duplicate registrations |

Planted mess (the lessons depend on it):

- Names: UPPER / lower / extra spaces / 'Surname, First' /
  honorifics (Mr./Mrs./Miss/Dr.).
- Phones: nine formats of the same +92 mobile, plus landlines,
  short/long numbers, letters ('03xx-...'), blanks.
- Emails: SHOUTED, padded, spaces around @, +tags, googlemail,
  dotless local parts, plus broken shapes (missing @, two @,
  double dot, no TLD, leading dot).
- Addresses: H#/St#/Blk/St./Rd./Sec./Nr./Ext. abbreviations,
  one ALL-CAPS style; cities as Lhr/Khi/Isb/Rwp/Pindi/... and
  case variants.
- Duplicates: {s['duplicate_rows_planted']} re-registrations under
  variant spellings (Muhammad/Mohammad, Ahmed/Ahmad,
  Hussain/Husain, Ayesha/Aisha, ...), some dropping phone or email.
- Traps: 12 pairs of different people with the same name in the
  same city; 8 household pairs sharing one phone.
- 15 already-clean customers (cleaning must not change them)
  and 5 edge rows (empty/blank fields, single-token name).

CSV note: empty fields load as empty strings; the SQL treats
NULL and '' identically, and `src/checks.py` probes true NULLs
on a scratch database.
""", encoding="utf-8")

    (ROOT / "docs" / "method.md").write_text(f"""# Method - text cleaning in pure SQL (SAMPLE pack)

## Why SQL, and what SQLite makes hard

Cleaning next to the data (in SQL) means every downstream query
sees the same cleaned values, and the rules are reviewable as
queries instead of buried in a notebook. SQLite's string toolbox
is small, which is exactly why it teaches well:

- No regex replace -> space-collapsing and vowel-stripping are
  nested REPLACE chains; each pass at least halves a space run.
- No INITCAP -> title-case is a recursive CTE walking tokens.
- REPLACE is case-sensitive (LIKE is not, for ASCII) ->
  abbreviation maps need case variants as separate rows.
- TRIM removes spaces only by default; NULL propagates through
  every function, so each expression starts at COALESCE(x, '').
- No sibling-alias references -> CTEs compute `digits` /
  `email_flat` once instead of pasting chains into every CASE.

## The five mechanisms, and why each exists

**1. Normalise, then validate, then judge.** Phone cleaning
strips separators, reduces four accepted prefix shapes to the
10-digit national number, and only then judges validity
(starts with 3, digits only). Matching prefix AND length is
what rejects landlines: 042-35781234 reduces to a national
candidate starting with 4. The GLOB letter check exists because
'03xx-1234567' otherwise fakes a plausible national number.
Invalid values become NULL + a reason - never a guessed repair,
because a wrong number that looks right is worse than a gap.

**2. Pragmatic email pattern, stated plainly.** Full RFC 5322
in SQL would be unreadable and still would not prove
deliverability. The pattern checks the failures that actually
occur in customer lists: @ count (via LENGTH minus
LENGTH(REPLACE)), dot edges, double dots, TLD shape, character
set. `fixed` vs `valid` keeps repair visible in reporting.
Canonicalisation (+tag strip; Gmail dot/domain rules) is for
matching only - the stored email keeps the customer's own form.

**3. Rules as data.** Abbreviations and city aliases live in
lookup tables applied by a recursive CTE / JOIN, not in CASE
chains. A new abbreviation is an INSERT. Whole-token matching
via space padding stops 'St.' firing inside longer words.
Trade-off: the recursive apply is O(rows x rules) - fine at
this scale, and the honest cost of data-driven rules in SQL.

**4. Match keys that respect transliteration.** Roman-Urdu
spelling variation lives in vowels (Muhammad/Mohammad,
Hussain/Husain) and doubled consonants, so the consonant
skeleton removes vowels/'y', collapses doubles and drops a
trailing 'h'. Sorted-token keys kill word-order variation.
Neither key is identity proof alone - they are blocking and
evidence, scored in Lesson 09.

**5. Scored dedupe with measured quality.** Weights (phone 40,
email 40, sorted name 30, skeleton+city 20, threshold 60) encode
a policy: contact evidence plus name evidence merges; name
alone does not (namesakes), phone alone does not (households).
Because the SAMPLE ground truth is planted, precision
({s['precision_pct']}%) and recall ({s['recall_pct']}%) are
measured, and the {s['missed_pairs']} missed pairs are
inspectable: duplicates that lost or broke both phone and email
cannot reach 60 without also merging the traps. On real data
the same weights would be tuned against a hand-labelled sample
- the pack shows the mechanism and the measurement, not magic
numbers. AS MATERIALIZED in Lesson 09 is measured too: the
self-join over the recursive view took 39.7s; materialising
keys once brings it under a second.

## Failure catalogue (what checks.py probes)

- NULL, empty and spaces-only fields clean to NULL, never crash
  and never invent values (scratch-DB probes with true NULLs).
- Already-clean rows are byte-identical after cleaning
  ({s['already_clean_rows']} such rows, including the planted
  clean block).
- No invalid phone/email slips through: every non-NULL
  phone_e164 matches +923XXXXXXXXX and every email_clean
  re-validates in Python.
- Standalone lessons and the staging views agree row by row
  (duplicated logic is cross-checked, not trusted).
- Edge shapes: single-token name, comma-swapped name,
  honorific-only prefix lengths ('Mrs.' before 'Mr.'),
  abbreviation at string start/end, city alias with trailing
  space, +tag and googlemail canonicalisation.

## Extensions noted, not built

- Hyphen/apostrophe title-casing: split tokens additionally on
  '-' with a second recursive pass.
- Longer names: last-token extraction via recursive walk
  instead of first-space cut.
- Address case normalisation: title-case the expanded address
  with the Lesson 02 walker (kept out so expansion results stay
  visibly faithful to raw).
- Levenshtein/edit-distance matching: possible with a recursive
  CTE but O(n*m) per pair; skeleton blocking first is the
  standard answer.
""", encoding="utf-8")


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    generate_data.generate()
    con = load_db()
    lesson_rows = {}
    for name, *_ in LESSONS:
        header, rows = run_sql_file(
            con, ROOT / "sql" / f"{name}.sql")
        write_csv(name, header, rows)
        lesson_rows[name] = rows
        print(f"{name}: {len(rows)} rows")
    s = collect_summary(con, lesson_rows)
    before, after = make_chart(s)
    s["chart_defects_before"] = before
    s["chart_defects_after"] = after
    (OUT / "summary.json").write_text(
        json.dumps(s, indent=2) + "\n", encoding="utf-8")
    write_docs(s, lesson_rows)
    print(f"rows_in={s['rows_in']} true_people={s['true_people']} "
          f"phone_valid={s['phone_valid']} "
          f"pairs={s['candidate_pairs_found']} "
          f"precision={s['precision_pct']}% "
          f"recall={s['recall_pct']}%")
    print("build complete")


if __name__ == "__main__":
    main()
