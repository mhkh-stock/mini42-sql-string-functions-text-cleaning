"""Deterministic SAMPLE data generator for Mini #42.

Fictional business: "Saffron Lane Home Textiles" (invented for this
pack, checked unused across earlier minis/paid projects). Every
person, phone, email and address below is fictional SAMPLE data.

The generator plants the mess the SQL lessons then clean:
  * names in UPPER / lower / extra spaces / honorifics / "Surname, First"
  * Pakistani mobile numbers in +92 / 0092 / 03xx / spaced / dashed
    formats, plus landlines, short numbers, letters, blanks
  * emails with case + space damage, plus-tags, googlemail, and
    genuinely invalid shapes (missing @, double dots, no TLD)
  * addresses with abbreviations (St., Rd., Blk, H#, ...) and city
    aliases (Lhr, Khi, Isb, ...)
  * duplicate customers re-registered under variant spellings
    (Muhammad/Mohammad, Ahmed/Ahmad, ...) with reformatted phones
  * traps: different people with the same name in the same city, and
    household members sharing one phone number
  * a block of already-clean rows (cleaning must not change them)
  * edge rows: NULL / empty / spaces-only fields, single-token names

`data/raw/ground_truth_SAMPLE.csv` records the true person behind
each row so the dedupe lesson can be scored honestly
(precision / recall) instead of asserted.

Seed 20270101: regenerating reproduces identical files.
"""
import csv
import random
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw"
SEED = 20270101

MALE = ["Muhammad", "Ahmed", "Ali", "Hassan", "Usman", "Bilal", "Hamza",
        "Abdullah", "Ibrahim", "Yusuf", "Omar", "Khalid", "Tariq",
        "Imran", "Shahid", "Naveed", "Asif", "Faisal", "Kamran",
        "Adnan", "Waqas", "Rizwan", "Sajid", "Nasir", "Arslan",
        "Danish", "Haris", "Talha", "Zain", "Saad"]
FEMALE = ["Fatima", "Ayesha", "Maryam", "Zainab", "Hira", "Mahnoor",
          "Amina", "Khadija", "Noor", "Iqra", "Sana", "Rabia",
          "Shazia", "Nadia", "Farah", "Anum", "Mehwish", "Sadia",
          "Kiran", "Amna", "Hafsa", "Laiba", "Eman", "Zoya", "Areeba"]
SURNAMES = ["Khan", "Ahmed", "Ali", "Hussain", "Shah", "Malik",
            "Chaudhry", "Sheikh", "Qureshi", "Butt", "Raza", "Iqbal",
            "Akhtar", "Mehmood", "Aslam", "Rafiq", "Siddiqui",
            "Farooqui", "Ansari", "Hashmi", "Gillani", "Bhatti",
            "Cheema", "Warraich", "Awan", "Javed", "Saleem", "Nawaz",
            "Sharif", "Aziz", "Rahman", "Khalil", "Tariq", "Anwar"]
# Variant spellings used when the same person re-registers.
VARIANTS = {
    "Muhammad": ["Mohammad", "Mohammed", "Muhammed", "Mohd"],
    "Ahmed": ["Ahmad"],
    "Hassan": ["Hasan"],
    "Usman": ["Osman"],
    "Bilal": ["Bilaal"],
    "Ibrahim": ["Ibraheem"],
    "Yusuf": ["Yousuf", "Yousaf"],
    "Fatima": ["Fatimah"],
    "Ayesha": ["Aisha"],
    "Maryam": ["Mariam"],
    "Zainab": ["Zaynab"],
    "Hussain": ["Husain", "Hussein"],
    "Sheikh": ["Shaikh"],
    "Qureshi": ["Quraishi"],
    "Siddiqui": ["Siddiqi"],
    "Chaudhry": ["Chaudhary", "Choudhry"],
    "Mehmood": ["Mahmood"],
    "Rahman": ["Rehman"],
}
CITIES = ["Lahore", "Karachi", "Islamabad", "Rawalpindi", "Peshawar",
          "Faisalabad", "Multan", "Quetta", "Hyderabad", "Sialkot",
          "Gujranwala", "Bahawalpur"]
CITY_ALIASES = {"Lahore": ["Lhr", "LAHORE", "Lahore "],
                "Karachi": ["Khi", "KARACHI", "Karachi "],
                "Islamabad": ["Isb", "ISLAMABAD"],
                "Rawalpindi": ["Rwp", "RAWALPINDI", "Pindi"],
                "Peshawar": ["Psh", "PESHAWAR"],
                "Faisalabad": ["Fsd", "FAISALABAD"],
                "Multan": ["MLT", "Multan "],
                "Quetta": ["Qta", "QUETTA"],
                "Hyderabad": ["Hyd", "HYDERABAD"],
                "Sialkot": ["Skt", "SIALKOT"],
                "Gujranwala": ["Guj", "GUJRANWALA"],
                "Bahawalpur": ["Bwp", "BAHAWALPUR"]}
AREAS = ["Gulberg", "Model Town", "Johar Town", "DHA", "Cantt",
         "Satellite Town", "Hayatabad", "University Town", "Nazimabad",
         "Clifton", "Garden Town", "Wapda Town", "Bahria Town",
         "Valencia", "Askari", "Shadman", "Iqbal Town", "Faisal Town"]
DOMAINS = ["gmail.com", "gmail.com", "gmail.com", "yahoo.com",
           "hotmail.com", "outlook.com"]
CHANNELS = ["walk_in", "whatsapp", "website", "facebook", "referral"]
OPERATOR_PREFIXES = [300, 301, 302, 303, 304, 305, 306, 307, 308, 309,
                     310, 311, 312, 313, 314, 320, 321, 322, 323, 324,
                     330, 331, 332, 333, 334, 340, 341, 342, 343, 344,
                     345, 346, 347, 348, 349, 355]


def variant_of(token, rng):
    opts = VARIANTS.get(token)
    return rng.choice(opts) if opts and rng.random() < 0.85 else token


def messy_name(first, surname, rng, clean=False):
    name = f"{first} {surname}"
    if clean:
        return name
    r = rng.random()
    if r < 0.16:
        name = name.upper()
    elif r < 0.30:
        name = name.lower()
    elif r < 0.38:
        name = f"  {first}   {surname} "
    elif r < 0.44:
        name = f"{surname}, {first}"
    elif r < 0.50:
        honor = rng.choice(["Mr.", "Mrs.", "Miss", "Dr."])
        name = f"{honor} {name}"
    elif r < 0.54:
        name = f"{first}  {surname}"
    return name


def format_phone(national, rng, clean=False):
    """national = 10 digits starting with 3. Return a messy format."""
    if clean:
        return "+92" + national
    style = rng.randrange(9)
    if style == 0:
        return "+92" + national
    if style == 1:
        return "+92 " + national[:3] + " " + national[3:]
    if style == 2:
        return "0092" + national
    if style == 3:
        return "0" + national
    if style == 4:
        return "0" + national[:3] + "-" + national[3:]
    if style == 5:
        return "0" + national[:3] + " " + national[3:]
    if style == 6:
        return national
    if style == 7:
        return "+92-" + national[:3] + "-" + national[3:]
    return "(0" + national[:3] + ") " + national[3:]


def broken_phone(rng):
    kind = rng.randrange(5)
    if kind == 0:  # landline
        return rng.choice(["042-35781234", "021-34567890",
                           "051-2288776", "091-5843210"])
    if kind == 1:  # too short
        return "03" + "".join(rng.choice("0123456789")
                              for _ in range(rng.choice([5, 6, 7])))
    if kind == 2:  # letters typed in
        return rng.choice(["0300-ABC1234", "call me", "03xx-1234567"])
    if kind == 3:  # too long
        return "0300" + "".join(rng.choice("0123456789")
                                for _ in range(9))
    return rng.choice(["", "   "])


def messy_email(local, domain, rng, clean=False, plus=False):
    if plus:
        local += rng.choice(["+shop", "+orders", "+home"])
    if domain == "gmail.com" and rng.random() < 0.18:
        domain = "googlemail.com"
    email = f"{local}@{domain}"
    if clean:
        return email
    r = rng.random()
    if r < 0.18:
        email = email.upper()
    elif r < 0.26:
        email = f"  {email} "
    elif r < 0.31:
        email = email.replace("@", " @ ")
    elif r < 0.35:
        email = email.replace(".", "", 1)
    return email


def broken_email(local, rng):
    kind = rng.randrange(5)
    if kind == 0:
        return f"{local}gmail.com"          # missing @
    if kind == 1:
        return f"{local}@gmail..com"        # double dot in domain
    if kind == 2:
        return f"{local}@gmail"             # no TLD
    if kind == 3:
        return f".{local}@gmail.com"        # leading dot in local
    return f"{local}@@gmail.com"            # two @ signs


def make_address(rng, clean=False):
    house = rng.randrange(1, 400)
    street = rng.randrange(1, 60)
    block = rng.choice("ABCDEFGHJK")
    area = rng.choice(AREAS)
    if clean:
        return f"House {house}, Street {street}, Block {block}, {area}"
    style = rng.randrange(6)
    if style == 0:
        return f"H# {house}, St# {street}, Blk {block}, {area}"
    if style == 1:
        return f"House {house}, St. {street}, Block {block}, {area}"
    if style == 2:
        return (f"H# {house}, Street {street}, Blk {block}, "
                f"Nr. {area} Market")
    if style == 3:
        return (f"House {house}, Rd. {street}, Sec. {block}, "
                f"{area} Ext.")
    if style == 4:
        return f"HOUSE {house}, ST. {street}, BLK {block}, {area.upper()}"
    return f"House {house}, Street {street}, Block {block}, {area}"


def messy_city(city, rng, clean=False):
    if clean or rng.random() < 0.55:
        return city
    return rng.choice(CITY_ALIASES[city])


def new_person(rng, used_phones, used_emails):
    first = rng.choice(MALE + FEMALE)
    surname = rng.choice(SURNAMES)
    while True:
        national = (str(rng.choice(OPERATOR_PREFIXES))
                    + "".join(rng.choice("0123456789")
                              for _ in range(7)))
        if national not in used_phones:
            used_phones.add(national)
            break
    domain = rng.choice(DOMAINS)
    # Two different Ahmed Khans cannot both own ahmed.khan@gmail.com:
    # later namesakes get a numeric suffix, like real mailboxes.
    local = f"{first}.{surname}".lower()
    if f"{local}@{domain}" in used_emails:
        local = f"{local}{rng.randrange(2, 999)}"
    used_emails.add(f"{local}@{domain}")
    return {
        "first": first, "surname": surname, "national": national,
        "domain": domain, "city": rng.choice(CITIES),
        "email_local": local,
    }


def person_row(person, rng, clean=False, variant=False,
               drop_phone=False, drop_email=False):
    first, surname = person["first"], person["surname"]
    if variant:
        first = variant_of(first, rng)
        surname = variant_of(surname, rng)
    if drop_phone:
        phone = rng.choice(["", None])
    elif not clean and rng.random() < 0.045:
        phone = broken_phone(rng)
    elif not clean and rng.random() < 0.03:
        phone = rng.choice(["", None])
    else:
        phone = format_phone(person["national"], rng, clean)
    if drop_email:
        email = rng.choice(["", None])
    elif not clean and rng.random() < 0.05:
        email = broken_email(person["email_local"], rng)
    elif not clean and rng.random() < 0.08:
        email = rng.choice(["", None])
    else:
        email = messy_email(person["email_local"], person["domain"],
                            rng, clean,
                            plus=variant and rng.random() < 0.3)
    address = (None if (not clean and rng.random() < 0.05)
               else make_address(rng, clean))
    return {
        "full_name": messy_name(first, surname, rng, clean),
        "phone": phone,
        "email": email,
        "address": address,
        "city": messy_city(person["city"], rng, clean),
        "source_channel": rng.choice(CHANNELS),
        "created_at": (f"202{rng.choice([5, 6])}-"
                       f"{rng.randrange(1, 13):02d}-"
                       f"{rng.randrange(1, 29):02d}"),
    }


def generate():
    rng = random.Random(SEED)
    used_phones, used_emails = set(), set()
    rows, truth = [], []
    person_seq = 0

    def add(row, person_id):
        rows.append(row)
        truth.append(person_id)

    # 585 ordinary customers (messy in the usual ways).
    persons = []
    for _ in range(585):
        person_seq += 1
        p = new_person(rng, used_phones, used_emails)
        persons.append((person_seq, p))
        add(person_row(p, rng), person_seq)

    # 15 already-clean customers: cleaning must leave them untouched.
    for _ in range(15):
        person_seq += 1
        p = new_person(rng, used_phones, used_emails)
        persons.append((person_seq, p))
        add(person_row(p, rng, clean=True), person_seq)

    # 170 duplicate re-registrations of existing customers.
    for _ in range(170):
        pid, p = rng.choice(persons)
        r = rng.random()
        add(person_row(p, rng, variant=True,
                       drop_phone=r < 0.12,
                       drop_email=0.12 <= r < 0.24), pid)

    # Trap A: 12 pairs of DIFFERENT people, same name + same city.
    for _ in range(12):
        person_seq += 1
        p1 = new_person(rng, used_phones, used_emails)
        add(person_row(p1, rng), person_seq)
        person_seq += 1
        p2 = dict(p1)
        while True:
            nat = (str(rng.choice(OPERATOR_PREFIXES))
                   + "".join(rng.choice("0123456789") for _ in range(7)))
            if nat not in used_phones:
                used_phones.add(nat)
                p2["national"] = nat
                break
        p2["domain"] = rng.choice([d for d in DOMAINS
                                   if d != p1["domain"]])
        add(person_row(p2, rng), person_seq)

    # Trap B: 8 household pairs sharing ONE phone, different people.
    for _ in range(8):
        person_seq += 1
        p1 = new_person(rng, used_phones, used_emails)
        add(person_row(p1, rng), person_seq)
        person_seq += 1
        p2 = new_person(rng, used_phones, used_emails)
        p2["national"] = p1["national"]
        p2["surname"] = p1["surname"]
        p2["city"] = p1["city"]
        add(person_row(p2, rng), person_seq)

    # Edge rows: NULL / empty / spaces-only / single-token name.
    edge = [
        {"full_name": None, "phone": None, "email": None,
         "address": None, "city": None},
        {"full_name": "", "phone": "", "email": "",
         "address": "", "city": ""},
        {"full_name": "   ", "phone": "   ", "email": "   ",
         "address": "   ", "city": "   "},
        {"full_name": "Madonna", "phone": "0300-1112223",
         "email": "madonna@example.com",
         "address": "House 1, Street 1, Block A, Cantt",
         "city": "Lahore"},
        {"full_name": "  ali  ", "phone": "+923214445566",
         "email": "ALI@EXAMPLE.COM", "address": None, "city": "Khi"},
    ]
    for e in edge:
        person_seq += 1
        e.setdefault("source_channel", "website")
        e.setdefault("created_at", "2026-06-15")
        add(e, person_seq)

    # Deterministic shuffle so duplicates are not clustered at the end.
    order = list(range(len(rows)))
    rng.shuffle(order)
    RAW.mkdir(parents=True, exist_ok=True)
    with (RAW / "customers_messy_SAMPLE.csv").open(
            "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["customer_id", "full_name", "phone", "email",
                    "address", "city", "source_channel", "created_at"])
        for new_id, idx in enumerate(order, start=1):
            r = rows[idx]
            w.writerow([new_id, r["full_name"] or "", r["phone"] or "",
                        r["email"] or "", r["address"] or "",
                        r["city"] or "", r["source_channel"],
                        r["created_at"]])
    with (RAW / "ground_truth_SAMPLE.csv").open(
            "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["customer_id", "true_person_id"])
        for new_id, idx in enumerate(order, start=1):
            w.writerow([new_id, truth[idx]])
    return len(rows), person_seq


if __name__ == "__main__":
    n, people = generate()
    print(f"generated {n} SAMPLE rows for {people} true people")
