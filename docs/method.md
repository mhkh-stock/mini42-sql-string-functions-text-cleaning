# Method - text cleaning in pure SQL (SAMPLE pack)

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
(99.4%) and recall (87.3%) are
measured, and the 26 missed pairs are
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
  (19 such rows, including the planted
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
