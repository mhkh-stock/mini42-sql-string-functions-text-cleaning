# Data - Mini #42 (SAMPLE)

All data is fictional SAMPLE data for "Saffron Lane Home
Textiles", generated deterministically by `src/generate_data.py`
(seed 20270101). Never real client work. Regenerating reproduces
identical files. The SQLite database
(`data/saffron_lane_SAMPLE.db`) is rebuilt from these raw files
by `src/build.py` and is gitignored.

| File | Rows | Notes |
|---|---|---|
| `raw/customers_messy_SAMPLE.csv` | 815 | one row per registration: name, phone, email, address, city, channel, date |
| `raw/ground_truth_SAMPLE.csv` | 815 | true person id per row; 645 people, so 170 rows are duplicate registrations |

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
- Duplicates: 170 re-registrations under
  variant spellings (Muhammad/Mohammad, Ahmed/Ahmad,
  Hussain/Husain, Ayesha/Aisha, ...), some dropping phone or email.
- Traps: 12 pairs of different people with the same name in the
  same city; 8 household pairs sharing one phone.
- 15 already-clean customers (cleaning must not change them)
  and 5 edge rows (empty/blank fields, single-token name).

CSV note: empty fields load as empty strings; the SQL treats
NULL and '' identically, and `src/checks.py` probes true NULLs
on a scratch database.
