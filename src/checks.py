"""Independent verification for Mini #42 (SAMPLE data).

Every cleaning rule is re-implemented here in pure Python (no SQL
string functions on the Python side) and compared row by row
against outputs/<lesson>.csv and the customers_clean /
v_match_keys views. Dedupe pairs are recomputed from Python keys
and scored against the planted ground truth. Edge cases (true
NULLs, empty/blank strings, already-clean rows, landlines,
letter-phones, googlemail +tags) are probed on a scratch
in-memory DB running the real staging_build.sql. LICENSE
identity, README/summary number consistency and chart presence
are asserted.

Exit 0 = pass. Run after src/build.py.
"""
import csv
import hashlib
import json
import re
import sqlite3
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import OUT, RAW, ROOT, SQL_DIR, load_db

CHECKS = 0
FAILURES = []


def check(cond, label):
    global CHECKS
    CHECKS += 1
    if not cond:
        FAILURES.append(label)
        print(f"FAIL: {label}")


def read_out(name):
    with (OUT / f"{name}.csv").open(newline="",
                                    encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def none_if_empty(v):
    return None if v in ("", None) else v


# ------------------------------------------------------------------
# Independent Python mirror of the SQL cleaning rules.
# Written from the rule definitions, not transliterated from SQL.
# ------------------------------------------------------------------
ABBREV = [("H#", "House"), ("St#", "Street"), ("St.", "Street"),
          ("ST.", "Street"), ("st.", "Street"), ("Rd.", "Road"),
          ("RD.", "Road"), ("Ave.", "Avenue"), ("Blk", "Block"),
          ("BLK", "Block"), ("Sec.", "Sector"), ("Ph.", "Phase"),
          ("Nr.", "Near"), ("Opp.", "Opposite"),
          ("Ext.", "Extension"), ("Moh.", "Mohalla")]
CITY_ALIAS = {
    "lahore": "Lahore", "lhr": "Lahore", "karachi": "Karachi",
    "khi": "Karachi", "islamabad": "Islamabad", "isb": "Islamabad",
    "rawalpindi": "Rawalpindi", "rwp": "Rawalpindi",
    "pindi": "Rawalpindi", "peshawar": "Peshawar",
    "psh": "Peshawar", "faisalabad": "Faisalabad",
    "fsd": "Faisalabad", "multan": "Multan", "mlt": "Multan",
    "quetta": "Quetta", "qta": "Quetta", "hyderabad": "Hyderabad",
    "hyd": "Hyderabad", "sialkot": "Sialkot", "skt": "Sialkot",
    "gujranwala": "Gujranwala", "guj": "Gujranwala",
    "bahawalpur": "Bahawalpur", "bwp": "Bahawalpur"}


def clean_name(raw):
    s = raw or ""
    if "," in s:
        before, after = s.split(",", 1)
        s = after.strip() + " " + before.strip()
    s = s.strip()
    low = s.lower()
    for honor in ("mrs.", "miss", "mr.", "dr."):
        if low.startswith(honor):
            s = s[len(honor):].lstrip()
            break
    tokens = s.split()
    if not tokens:
        return None
    return " ".join(t[0].upper() + t[1:].lower() for t in tokens)


def clean_phone(raw):
    raw = raw or ""
    digits = re.sub(r"[ \-()+]", "", raw)
    national = None
    if digits.startswith("0092") and len(digits) == 14:
        national = digits[4:]
    elif digits.startswith("92") and len(digits) == 12:
        national = digits[2:]
    elif digits.startswith("0") and len(digits) == 11:
        national = digits[1:]
    elif len(digits) == 10 and digits.startswith("3"):
        national = digits
    if raw.strip() == "":
        status, reason = "missing", "missing"
    elif national and national.startswith("3") and digits.isdigit():
        status, reason = "valid", "ok"
    else:
        status = "invalid"
        if re.search(r"[A-Za-z]", digits):
            reason = "contains_letters"
        elif national and not national.startswith("3"):
            reason = "not_a_mobile_prefix"
        elif national is None:
            reason = "wrong_length"
        elif not digits.isdigit():
            reason = "bad_characters"
        else:
            reason = "ok"
    # Reason precedence must match SQL even for valid rows: SQL
    # checks letters before ok, but a valid phone has no letters.
    e164 = "+92" + national if status == "valid" else None
    display = (f"+92 {national[:3]} {national[3:]}"
               if status == "valid" else None)
    fmt = ("missing" if raw.strip() == "" else
           "intl_0092" if digits.startswith("0092")
           and len(digits) == 14 else
           "intl_92" if digits.startswith("92")
           and len(digits) == 12 else
           "trunk_0" if digits.startswith("0")
           and len(digits) == 11 else
           "bare_national" if len(digits) == 10
           and digits.startswith("3") else "unrecognised")
    return {"digits": digits, "national": national, "e164": e164,
            "display": display, "status": status,
            "reason": reason, "format": fmt}


def clean_email(raw):
    raw = raw or ""
    flat = raw.strip().replace(" ", "").lower()
    at = flat.count("@")
    local, _, domain = flat.partition("@")
    if at == 0:
        local, domain = "", ""
    valid = (at == 1 and local != ""
             and not local.startswith(".")
             and not local.endswith(".")
             and "." in domain
             and not domain.startswith(".")
             and not domain.endswith(".")
             and re.search(r"\.[A-Za-z][A-Za-z]", domain)
             and ".." not in flat
             and not re.search(r"[^a-z0-9@._%+-]", flat))
    if flat == "":
        status, reason = "missing", "missing"
    elif valid:
        status = "valid" if raw == flat else "fixed"
        reason = "ok"
    else:
        status = "invalid"
        if at == 0:
            reason = "missing_at_sign"
        elif at > 1:
            reason = "multiple_at_signs"
        elif ".." in flat:
            reason = "double_dot"
        elif local.startswith(".") or local.endswith("."):
            reason = "local_dot_edge"
        elif local == "":
            reason = "empty_local"
        elif "." not in domain:
            reason = "no_tld"
        elif domain.startswith(".") or domain.endswith("."):
            reason = "domain_dot_edge"
        elif not re.search(r"\.[A-Za-z][A-Za-z]", domain):
            reason = "bad_tld"
        elif re.search(r"[^a-z0-9@._%+-]", flat):
            reason = "bad_characters"
        else:
            reason = "ok"
    clean = flat if status in ("valid", "fixed") else None
    canonical = None
    if clean:
        base_local = local.split("+", 1)[0]
        if domain in ("gmail.com", "googlemail.com"):
            canonical = base_local.replace(".", "") + "@gmail.com"
        else:
            canonical = base_local + "@" + domain
    return {"flat": flat, "local": local, "domain": domain,
            "at_count": at, "status": status, "reason": reason,
            "clean": clean, "canonical": canonical}


def clean_address(raw):
    addr = " " + (raw or "") + " "
    fired = 0
    for abbr, expansion in ABBREV:
        new = addr.replace(f" {abbr} ", f" {expansion} ")
        if new != addr:
            fired += 1
            addr = new
    addr = addr.replace("  ", " ").replace("  ", " ").strip()
    return (addr or None), fired


def clean_city(raw):
    key = (raw or "").strip().lower()
    if key in CITY_ALIAS:
        return CITY_ALIAS[key]
    return (raw or "").strip() or None


def skeleton(name_clean):
    if not name_clean:
        return None
    s = name_clean.lower().replace(" ", "")
    for ch in "aeiouy":
        s = s.replace(ch, "")
    for double in ("ss", "ll", "mm", "nn", "rr", "tt", "bb", "dd",
                   "ff", "zz"):
        s = s.replace(double, double[0])
    if s.endswith("h"):
        s = s[:-1]
    return s or None


def sorted_key(name_clean):
    if not name_clean:
        return None
    return " ".join(sorted(name_clean.lower().split()))


def operator(e164):
    if not e164:
        return None, None
    prefix = e164[3:6]
    n = int(prefix)
    name = ("Jazz" if 300 <= n <= 309 else
            "Zong" if 310 <= n <= 319 else
            "Jazz (ex-Warid)" if 320 <= n <= 329 else
            "Ufone" if 330 <= n <= 339 else
            "Telenor" if 340 <= n <= 349 else
            "SCOM" if n == 355 else "Other")
    return prefix, name


def main():
    summary = json.loads((OUT / "summary.json").read_text(
        encoding="utf-8"))
    with (RAW / "customers_messy_SAMPLE.csv").open(
            newline="", encoding="utf-8") as fh:
        raw_rows = list(csv.DictReader(fh))
    check(len(raw_rows) == summary["rows_in"],
          f"raw rows {len(raw_rows)} == summary rows_in")

    mirror = {}
    for r in raw_rows:
        cid = int(r["customer_id"])
        phone = clean_phone(r["phone"])
        email = clean_email(r["email"])
        address, fired = clean_address(r["address"])
        mirror[cid] = {
            "raw": r, "name_clean": clean_name(r["full_name"]),
            "phone": phone, "email": email,
            "address_clean": address, "expansions": fired,
            "city_clean": clean_city(r["city"]),
        }

    def compare(lesson, field_map):
        """field_map: csv column -> function(mirror row) -> value"""
        rows = read_out(lesson)
        check(len(rows) == len(raw_rows),
              f"{lesson} row count {len(rows)}")
        bad = defaultdict(int)
        for row in rows:
            m = mirror[int(row["customer_id"])]
            for col, fn in field_map.items():
                if none_if_empty(row[col]) != fn(m):
                    bad[col] += 1
        for col in field_map:
            check(bad[col] == 0,
                  f"{lesson}.{col} matches Python mirror "
                  f"({bad[col]} mismatches)")

    compare("lesson_02_name_title_case", {
        "name_clean": lambda m: m["name_clean"],
        "name_changed": lambda m: str(
            0 if (m["raw"]["full_name"] or "")
            == (m["name_clean"] or "") else 1)})
    compare("lesson_03_phone_normalisation", {
        "phone_digits": lambda m: m["phone"]["digits"] or None,
        "format_detected": lambda m: m["phone"]["format"],
        "phone_national": lambda m: m["phone"]["national"],
        "phone_e164": lambda m: m["phone"]["e164"],
        "phone_display": lambda m: m["phone"]["display"],
        "phone_status": lambda m: m["phone"]["status"],
        "phone_reason": lambda m: m["phone"]["reason"]})
    compare("lesson_04_email_clean_validate", {
        "email_flat": lambda m: m["email"]["flat"] or None,
        "email_local": lambda m: m["email"]["local"] or None,
        "email_domain": lambda m: m["email"]["domain"] or None,
        "at_count": lambda m: str(m["email"]["at_count"]),
        "email_status": lambda m: m["email"]["status"],
        "email_reason": lambda m: m["email"]["reason"],
        "email_clean": lambda m: m["email"]["clean"],
        "email_canonical": lambda m: m["email"]["canonical"]})
    compare("lesson_05_address_abbreviations_city", {
        "address_clean": lambda m: m["address_clean"],
        "expansions_applied": lambda m: str(m["expansions"]),
        "city_clean": lambda m: m["city_clean"]})
    compare("lesson_08_match_keys", {
        "name_clean": lambda m: m["name_clean"],
        "phone_key": lambda m: m["phone"]["e164"],
        "email_key": lambda m: m["email"]["canonical"],
        "name_key_sorted": lambda m: sorted_key(m["name_clean"]),
        "skeleton_key": lambda m: skeleton(m["name_clean"]),
        "city_clean": lambda m: m["city_clean"]})

    # Lesson 01 flags recomputed from raw names.
    l1 = read_out("lesson_01_trim_case_whitespace")
    bad = 0
    for row in l1:
        raw = mirror[int(row["customer_id"])]["raw"]["full_name"] or ""
        trimmed = raw.strip(" ")
        expect = {
            "had_edge_spaces": "1" if raw != trimmed else "0",
            "had_double_space": "1" if "  " in raw else "0",
            "was_all_upper": "1" if trimmed and trimmed == trimmed.upper()
                             and trimmed != trimmed.lower() else "0",
            "was_all_lower": "1" if trimmed and trimmed == trimmed.lower()
                             and trimmed != trimmed.upper() else "0",
            "name_collapsed": " ".join(raw.split()) or None,
        }
        for col, val in expect.items():
            if none_if_empty(row[col]) != val:
                bad += 1
    check(bad == 0, f"lesson_01 flags/collapse mirror ({bad} bad)")

    # Lesson 06 parsing + operator.
    l6 = read_out("lesson_06_parse_substr_instr")
    bad = 0
    for row in l6:
        m = mirror[int(row["customer_id"])]
        name = m["name_clean"]
        tokens = name.split(" ") if name else []
        prefix, network = operator(m["phone"]["e164"])
        expect = {
            "first_name": tokens[0] if tokens else None,
            "last_name": " ".join(tokens[1:]) if len(tokens) > 1
                         else None,
            "initials": (tokens[0][0] + (tokens[1][0]
                         if len(tokens) > 1 else "")) if tokens
                        else None,
            "email_local": (m["email"]["clean"].split("@")[0]
                            if m["email"]["clean"] else None),
            "email_domain": (m["email"]["clean"].split("@")[1]
                             if m["email"]["clean"] else None),
            "phone_prefix": prefix, "prefix_network": network,
        }
        for col, val in expect.items():
            if none_if_empty(row[col]) != val:
                bad += 1
    check(bad == 0, f"lesson_06 parse/operator mirror ({bad} bad)")

    # Lessons 07 + 10: labels, completeness, grades.
    def completeness(m):
        return sum(x is not None for x in (
            m["name_clean"], m["phone"]["e164"],
            m["email"]["clean"], m["address_clean"],
            m["city_clean"]))

    l7 = read_out("lesson_07_printf_labels_completeness")
    bad = 0
    for row in l7:
        cid = int(row["customer_id"])
        m = mirror[cid]
        score = completeness(m)
        expect = {
            "customer_code": f"SL-{cid:04d}",
            "display_name": m["name_clean"] or "(no name)",
            "contact_card": " | ".join((
                m["name_clean"] or "(no name)",
                m["phone"]["display"] or "(no phone)",
                m["email"]["clean"] or "(no email)")),
            "courier_label": (
                f"{m['name_clean'] or '(no name)'}\n"
                f"{m['address_clean'] or '(no address)'}, "
                f"{m['city_clean'] or '(no city)'}\n"
                f"{m['phone']['display'] or '(no phone)'}"),
            "completeness_score": str(score),
            "completeness_pct": f"{score * 100 // 5}%",
        }
        for col, val in expect.items():
            if row[col] != val:
                bad += 1
    check(bad == 0, f"lesson_07 printf labels mirror ({bad} bad)")

    l10 = read_out("lesson_10_clean_customer_master")
    bad = 0
    for row in l10:
        m = mirror[int(row["customer_id"])]
        review = (m["name_clean"] is None
                  or m["phone"]["status"] == "invalid"
                  or m["email"]["status"] == "invalid")
        grade = ("C" if review else
                 "A" if completeness(m) == 5 else "B")
        if (row["quality_grade"] != grade
                or row["needs_review"] != ("1" if review else "0")
                or row["completeness_score"]
                != str(completeness(m))):
            bad += 1
    check(bad == 0, f"lesson_10 grades/review mirror ({bad} bad)")

    # No invalid value slips through, anywhere.
    bad_phones = [r for r in read_out("lesson_03_phone_normalisation")
                  if r["phone_e164"]
                  and not re.fullmatch(r"\+923\d{9}",
                                       r["phone_e164"])]
    check(not bad_phones,
          f"every phone_e164 matches +923XXXXXXXXX ({len(bad_phones)} bad)")
    bad_emails = [r for r in read_out("lesson_04_email_clean_validate")
                  if r["email_clean"]
                  and clean_email(r["email_clean"])["status"]
                  not in ("valid",)]
    check(not bad_emails,
          f"every email_clean re-validates clean ({len(bad_emails)} bad)")
    invalid_with_value = [
        r for r in read_out("lesson_03_phone_normalisation")
        if r["phone_status"] != "valid" and r["phone_e164"]]
    check(not invalid_with_value,
          "invalid/missing phones never carry an E.164 value")

    # Already-clean rows untouched (mirror-derived count).
    already = sum(
        1 for m in mirror.values()
        if m["raw"]["full_name"] == m["name_clean"]
        and m["raw"]["phone"] == m["phone"]["e164"]
        and m["raw"]["email"] == m["email"]["clean"]
        and m["raw"]["address"] == m["address_clean"]
        and m["raw"]["city"] == m["city_clean"])
    check(already == summary["already_clean_rows"] and already >= 15,
          f"already-clean rows untouched: {already} "
          f"(planted block is 15)")

    # Dedupe: recompute pairs from Python keys, compare + score.
    keys = {cid: (m["phone"]["e164"], m["email"]["canonical"],
                  sorted_key(m["name_clean"]),
                  skeleton(m["name_clean"]), m["city_clean"])
            for cid, m in mirror.items()}
    py_pairs = {}
    ids = sorted(keys)
    for i, a in enumerate(ids):
        for b in ids[i + 1:]:
            ka, kb = keys[a], keys[b]
            score = (40 if ka[0] and ka[0] == kb[0] else 0) \
                + (40 if ka[1] and ka[1] == kb[1] else 0) \
                + (30 if ka[2] and ka[2] == kb[2] else 0) \
                + (20 if ka[3] and ka[3] == kb[3]
                   and ka[4] and ka[4] == kb[4] else 0)
            if score >= 60:
                py_pairs[(a, b)] = score
    l9 = read_out("lesson_09_dedupe_candidate_pairs")
    sql_pairs = {(int(r["customer_id_a"]), int(r["customer_id_b"])):
                 int(r["match_score"]) for r in l9}
    check(sql_pairs == py_pairs,
          f"lesson_09 pairs+scores == Python recomputation "
          f"({len(sql_pairs)} vs {len(py_pairs)})")
    truth = {}
    with (RAW / "ground_truth_SAMPLE.csv").open(
            newline="", encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            truth[int(r["customer_id"])] = int(r["true_person_id"])
    by_person = defaultdict(list)
    for cid, pid in truth.items():
        by_person[pid].append(cid)
    true_pairs = set()
    for person_ids in by_person.values():
        person_ids = sorted(person_ids)
        for i in range(len(person_ids)):
            for j in range(i + 1, len(person_ids)):
                true_pairs.add((person_ids[i], person_ids[j]))
    tp = len(set(sql_pairs) & true_pairs)
    check(len(by_person) == summary["true_people"]
          and len(true_pairs) == summary["true_duplicate_pairs"]
          and tp == summary["true_positive_pairs"],
          f"dedupe truth: {len(by_person)} people, "
          f"{len(true_pairs)} true pairs, {tp} TP")
    check(round(100 * tp / len(sql_pairs), 1)
          == summary["precision_pct"]
          and round(100 * tp / len(true_pairs), 1)
          == summary["recall_pct"],
          f"precision {summary['precision_pct']}% / "
          f"recall {summary['recall_pct']}% recomputed")

    # Views agree with lesson outputs (duplicated logic cross-check).
    con = load_db()
    view_rows = con.execute(
        "SELECT customer_id, name_clean, phone_e164, email_clean,"
        " address_clean, city_clean FROM customers_clean"
    ).fetchall()
    bad = sum(1 for cid, name, e164, email, addr, city in view_rows
              if (name, e164, email, addr, city) != (
                  mirror[cid]["name_clean"],
                  mirror[cid]["phone"]["e164"],
                  mirror[cid]["email"]["clean"],
                  mirror[cid]["address_clean"],
                  mirror[cid]["city_clean"]))
    check(bad == 0, f"customers_clean view == mirror ({bad} bad)")
    key_rows = con.execute(
        "SELECT customer_id, phone_key, email_key,"
        " name_key_sorted, skeleton_key FROM v_match_keys"
    ).fetchall()
    bad = sum(1 for cid, pk, ek, nk, sk in key_rows
              if (pk, ek, nk, sk) != keys[cid][:4])
    check(bad == 0, f"v_match_keys view == mirror ({bad} bad)")

    # Summary numbers recomputed from mirror.
    recomputed = {
        "name_changed": sum(
            1 for m in mirror.values()
            if (m["raw"]["full_name"] or "")
            != (m["name_clean"] or "")),
        "phone_valid": sum(1 for m in mirror.values()
                           if m["phone"]["status"] == "valid"),
        "phone_invalid": sum(1 for m in mirror.values()
                             if m["phone"]["status"] == "invalid"),
        "phone_missing": sum(1 for m in mirror.values()
                             if m["phone"]["status"] == "missing"),
        "email_fixed": sum(1 for m in mirror.values()
                           if m["email"]["status"] == "fixed"),
        "email_invalid": sum(1 for m in mirror.values()
                             if m["email"]["status"] == "invalid"),
        "grade_a": sum(1 for m in mirror.values()
                       if completeness(m) == 5
                       and m["name_clean"] is not None
                       and m["phone"]["status"] != "invalid"
                       and m["email"]["status"] != "invalid"),
    }
    for key, val in recomputed.items():
        check(summary[key] == val,
              f"summary.{key} == {val} (mirror)")

    # Edge probes on a scratch DB with TRUE NULLs.
    scratch = sqlite3.connect(":memory:")
    scratch.execute(
        "CREATE TABLE raw_customers (customer_id INTEGER PRIMARY KEY,"
        " full_name TEXT, phone TEXT, email TEXT, address TEXT,"
        " city TEXT, source_channel TEXT, created_at TEXT)")
    probes = [
        (1, None, None, None, None, None),
        (2, "", "", "", "", ""),
        (3, "   ", "   ", "   ", "   ", "   "),
        (4, "Ahmed Khan", "+923001234567", "ahmed.khan@gmail.com",
         "House 12, Street 4, Block C, Gulberg", "Lahore"),
        (5, "Madonna", "042-35781234", "a@b.co", "St. 1", "Lhr"),
        (6, "Mrs. Fatima Noor", "03xx-1234567",
         "Fatima.Noor+shop@googlemail.com", "H# 9, Blk B", "Khi"),
        (7, "Khan, Ahmed", "0300.1234567", "@gmail.com",
         "House 3", "Nowhere Town"),
        (8, "Dr. Ali Raza", "00923001234567", "ali@gmail.c",
         "House 5, Rd. 2", "Isb"),
        (9, "Sara Iqbal", "0300.123456", "sara@.com",
         "House 7", "Pindi"),
    ]
    scratch.executemany(
        "INSERT INTO raw_customers VALUES (?,?,?,?,?,?,'website',"
        "'2026-01-01')", probes)
    scratch.executescript((SQL_DIR / "staging_build.sql").read_text(
        encoding="utf-8"))
    got = {r[0]: r[1:] for r in scratch.execute(
        "SELECT customer_id, name_clean, phone_e164, phone_status,"
        " phone_reason, email_clean, email_canonical, email_status,"
        " email_reason, address_clean, city_clean"
        " FROM customers_clean")}
    expect = {
        1: (None, None, "missing", "missing", None, None,
            "missing", "missing", None, None),
        2: (None, None, "missing", "missing", None, None,
            "missing", "missing", None, None),
        3: (None, None, "missing", "missing", None, None,
            "missing", "missing", None, None),
        4: ("Ahmed Khan", "+923001234567", "valid", "ok",
            "ahmed.khan@gmail.com", "ahmedkhan@gmail.com",
            "valid", "ok",
            "House 12, Street 4, Block C, Gulberg", "Lahore"),
        5: ("Madonna", None, "invalid", "not_a_mobile_prefix",
            "a@b.co", "a@b.co", "valid", "ok", "Street 1", "Lahore"),
        6: ("Fatima Noor", None, "invalid", "contains_letters",
            "fatima.noor+shop@googlemail.com",
            "fatimanoor@gmail.com", "fixed", "ok",
            "House 9, Block B", "Karachi"),
        7: ("Ahmed Khan", None, "invalid", "wrong_length",
            None, None, "invalid", "empty_local",
            "House 3", "Nowhere Town"),
        8: ("Ali Raza", "+923001234567", "valid", "ok",
            None, None, "invalid", "bad_tld",
            "House 5, Road 2", "Islamabad"),
        9: ("Sara Iqbal", None, "invalid", "bad_characters",
            None, None, "invalid", "domain_dot_edge",
            "House 7", "Rawalpindi"),
    }
    for cid, exp in expect.items():
        check(got[cid] == exp,
              f"edge probe {cid}: {got[cid]} == {exp}")

    # Artefacts: LICENSE identity, README numbers, chart.
    canonical = (ROOT.parent.parent.parent
                 / "LICENSE-all-rights-reserved.txt")
    if canonical.exists():
        check(hashlib.sha256((ROOT / "LICENSE").read_bytes())
              .hexdigest()
              == hashlib.sha256(canonical.read_bytes()).hexdigest(),
              "LICENSE identical to canonical all-rights-reserved")
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    for token in (str(summary["rows_in"]),
                  f"{summary['precision_pct']}%",
                  f"{summary['recall_pct']}%",
                  str(summary["phone_valid"]),
                  "SAMPLE", "Saffron Lane"):
        check(token in readme, f"README contains {token!r}")
    chart = OUT / "chart_defects_before_after.png"
    check(chart.exists() and chart.stat().st_size > 10000
          and chart.read_bytes()[:8] == b"\x89PNG\r\n\x1a\n",
          "chart PNG exists and is a real PNG")
    for name in ("DOCUMENTATION.md", "docs/method.md",
                 "data/README.md", "requirements.txt", ".gitignore"):
        check((ROOT / name).exists(), f"{name} exists")

    print(f"\n{CHECKS - len(FAILURES)}/{CHECKS} checks passed")
    if FAILURES:
        print(f"{len(FAILURES)} FAILURES")
        return 1
    print("ALL CHECKS PASSED")
    return 0


if __name__ == "__main__":
    sys.exit(main())
