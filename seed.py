"""Reset the database to sample data: run `python seed.py`.

Deletes everything first: it drops every table, then runs init_db() to make
them again with the triggers and the default categories. Then it adds the
sample categories, locations, employees and random assets. Options:
--employees N (default 1000), --assets N (default 10000), and --random-seed N
for the same assets each time.

Some sample values are look-alikes: each one contains another value of the
same column, such as "HQ Floor 10" and "HQ Floor 1". A filter for "HQ Floor 1"
then finds both, and only an exact filter finds "HQ Floor 1" alone. They are
there to test the filters, by hand or through an AI agent using the MCP tools.

    Serial number  LAP-123456 and LAP-123456-B: SERIAL_TWINS assets get a twin
    Category       Laptop Bag, Desk Phone, Monitor Arm (SAMPLE_CATEGORIES)
    Brand          Poly and Polycom (desk phones)
    Held by        HQ Floor 1, 10, 11; Warehouse, Warehouse Annex;
                   Ana Lee, Hana Lee, Ana Leeson; Sam Tan, Sam Tanaka
    Description    XPS 13 Plus, iPhone 15 Pro, Galaxy S24 Ultra
"""

import argparse
import random
import re

from sqlalchemy import insert, select

from brands import BRANDS
from database import db, engine
from init_db import init_db
from models import Asset, Base, Category, Employee, Location

# Added to the default categories (init_db.py). Each contains one of them:
# "Laptop Bag" contains "Laptop".
SAMPLE_CATEGORIES = ("Laptop Bag", "Desk Phone", "Monitor Arm")

LOCATIONS = (
    "HQ Floor 1",
    "HQ Floor 2",
    "HQ Floor 3",
    "HQ Floor 4",
    "HQ Floor 5",
    "HQ Floor 6",
    "HQ Floor 10",  # look-alikes: both contain "HQ Floor 1"
    "HQ Floor 11",
    "HQ Server Room",
    "HQ Storeroom",
    "HQ Reception",
    "Branch Office North",
    "Branch Office South",
    "Branch Office East",
    "Branch Office West",
    "Data Centre A",
    "Data Centre B",
    "Warehouse",
    "Warehouse Annex",
    "Training Room",
    "Meeting Room Pool",
    "IT Repair Desk",
)

# Look-alike employees, always added first: "Ana Lee" is part of "Hana Lee"
# and "Ana Leeson", "Sam Tan" is part of "Sam Tanaka". Each gets an asset.
LOOKALIKE_EMPLOYEES = ("Ana Lee", "Hana Lee", "Ana Leeson", "Sam Tan", "Sam Tanaka")

# Look-alike locations that each get an asset, however few assets there are.
LOOKALIKE_LOCATIONS = ("HQ Floor 1", "HQ Floor 10", "HQ Floor 11", "Warehouse", "Warehouse Annex")

# How many assets get a twin: the same asset again, with "-B" after the
# serial number, so "LAP-123456" is part of "LAP-123456-B".
SERIAL_TWINS = 10

# The other employee names are every first name with every last name:
# 50 x 50 = 2500.
FIRST_NAMES = (
    "Aisha", "Amir", "Ana", "Arjun", "Ben", "Carlos", "Chloe", "Daniel", "David", "Elena",
    "Emma", "Ethan", "Farah", "Fatimah", "Grace", "Hana", "Hiroshi", "Ian", "Isabel", "Jonas",
    "Julia", "Kai", "Kwame", "Lara", "Liam", "Lucas", "Maya", "Marco", "Mei Ling", "Mohammed",
    "Nadia", "Noah", "Nur", "Olivia", "Omar", "Pat", "Priya", "Rahul", "Ravi", "Rosa",
    "Sam", "Sara", "Siti", "Sofia", "Tariq", "Thomas", "Uma", "Victor", "Wei", "Zara",
)
LAST_NAMES = (
    "Abdullah", "Ahmed", "Ali", "Brown", "Chen", "Costa", "Das", "Dubois", "Fernandes", "Garcia",
    "Gupta", "Hassan", "Ibrahim", "Ito", "Jensen", "Kaur", "Khan", "Kim", "Kumar", "Lee",
    "Lim", "Lopez", "Martin", "Mensah", "Moreno", "Muller", "Nair", "Ng", "Nguyen", "O'Brien",
    "Okafor", "Park", "Patel", "Rahman", "Reyes", "Rossi", "Santos", "Schmidt", "Sharma", "Silva",
    "Singh", "Suzuki", "Tan", "Taylor", "Teo", "Wang", "Weber", "Wilson", "Wong", "Yamamoto",
)

# Brands and models that fit each default category. Any other category gets
# a brand from BRANDS and no model.
CATALOG = {
    "laptop": (
        ("Apple", "MacBook Air 13-inch"),
        ("Apple", "MacBook Pro 14-inch"),
        ("Dell", "Latitude 5450"),
        ("Dell", "XPS 13"),
        ("Dell", "XPS 13 Plus"),  # contains "XPS 13"
        ("HP", "EliteBook 840"),
        ("Lenovo", "ThinkPad T14"),
        ("Lenovo", "ThinkPad X1 Carbon"),
        ("Microsoft", "Surface Laptop"),
    ),
    "desktop": (
        ("Dell", "OptiPlex Micro"),
        ("HP", "Elite Mini 800"),
        ("Lenovo", "ThinkCentre M90q"),
        ("Apple", "Mac mini"),
        ("Apple", "iMac 24-inch"),
    ),
    "monitor": (
        ("Dell", "UltraSharp 27"),
        ("LG", "UltraFine 27"),
        ("Samsung", "ViewFinity S8"),
        ("BenQ", "PD2705U"),
        ("HP", "E27 G5"),
        ("Philips", "27E1N"),
    ),
    "phone": (
        ("Apple", "iPhone 15"),
        ("Apple", "iPhone 15 Pro"),  # contains "iPhone 15"
        ("Apple", "iPhone 16"),
        ("Samsung", "Galaxy S24"),
        ("Samsung", "Galaxy S24 Ultra"),  # contains "Galaxy S24"
        ("Samsung", "Galaxy A55"),
        ("Google", "Pixel 9"),
    ),
    "printer": (
        ("HP", "LaserJet Pro 4002dn"),
        ("Brother", "HL-L5210DN"),
        ("Canon", "imageCLASS MF455dw"),
        ("Epson", "WorkForce Pro WF-4830"),
        ("Kyocera", "ECOSYS PA4500x"),
    ),
    "laptop bag": (
        ("Targus", "CityLite Pro 15.6"),
        ("Dell", "EcoLoop Pro Backpack 15"),
        ("HP", "Renew Executive 16"),
        ("Lenovo", "ThinkPad Essential 16 Backpack"),
    ),
    "desk phone": (
        ("Poly", "CCX 500"),  # "Poly" is part of "Polycom"
        ("Polycom", "VVX 450"),
        ("Yealink", "SIP-T54W"),
        ("Cisco", "IP Phone 8845"),
    ),
    "monitor arm": (
        ("Ergotron", "LX Desk Monitor Arm"),
        ("Ergotron", "HX Desk Monitor Arm"),
        ("Fellowes", "Platinum Series Single Monitor Arm"),
    ),
}


def reset_database():
    """Drop every table, then make them again, empty but for the default categories.

    drop_all() drops the tables in the order their foreign keys need (assets
    before categories), and a table's triggers go with it. A dropped table
    also forgets its ids, so the new rows start again at id 1.
    """
    db.remove()  # give back the session's connection, so no open transaction holds a table
    Base.metadata.drop_all(engine)
    init_db()


def employee_names(count):
    """The first count sample employee names, the same ones on every run.

    The look-alikes come first. The fixed seed mixes the others, so the first
    count are not all "Aisha", but keeps their order the same each time.
    """
    others = [
        name
        for name in (f"{first} {last}" for first in FIRST_NAMES for last in LAST_NAMES)
        if name not in LOOKALIKE_EMPLOYEES  # "Ana Lee" is one of the 2500: no second one
    ]
    random.Random("employee names").shuffle(others)
    names = [*LOOKALIKE_EMPLOYEES, *others]
    if count > len(names):
        raise ValueError(f"There are only {len(names)} sample employee names.")
    return names[:count]


def serial_prefix(category_name):
    """ "Laptop" -> "LAP", "Laptop Bag" -> "LBA", "PC" -> "PCX".

    A name of several words takes each word's first letter, then the rest of
    the last word, so "Laptop Bag" does not share "LAP" with "Laptop".
    """
    words = re.findall(r"[A-Za-z]+", category_name)
    if len(words) > 1:
        letters = "".join(word[0] for word in words) + words[-1][1:]
    else:
        letters = "".join(words)
    return (letters.upper()[:3] or "AST").ljust(3, "X")


def add_lookalikes(rows, lookalike_holders):
    """Makes the look-alikes certain, not left to chance, in the random rows.

    The first rows go to the look-alike holders, one each: with 1000
    employees, a given employee could otherwise hold nothing. Then the last
    SERIAL_TWINS rows become twins of the first ones, with "-B" after the
    serial number. The random serial numbers never have a suffix, so a twin's
    serial number is unused. Changes rows in place; the number of rows stays
    the same.
    """
    for row, (holder_type, holder_id) in zip(rows, lookalike_holders):
        row["holder_type"], row["holder_id"] = holder_type, holder_id
    for i in range(min(SERIAL_TWINS, len(rows) // 2)):
        rows[-1 - i] = {**rows[i], "serial_number": rows[i]["serial_number"] + "-B"}


def add_sample_data(employee_count=1000, asset_count=10000, random_seed=None):
    """Reset the database, then add the sample categories and locations,
    employee_count employees and asset_count random assets.

    Returns (categories added, locations added, employees added, assets added).
    """
    rng = random.Random(random_seed)
    names = employee_names(employee_count)  # before the reset: it raises if count is too big
    reset_database()
    db.add_all([Category(name=name) for name in SAMPLE_CATEGORIES])
    db.add_all([Location(name=name) for name in LOCATIONS])
    db.add_all([Employee(name=name) for name in names])
    db.flush()

    categories = db.scalars(select(Category)).all()  # init_db() added the defaults
    location_ids = db.scalars(select(Location.id)).all()
    employee_ids = db.scalars(select(Employee.id)).all()
    taken = set()  # the serial numbers used so far: they must be unique

    rows = []
    for _ in range(asset_count):
        category = rng.choice(categories)
        catalog = CATALOG.get(category.name.casefold())
        brand, model = rng.choice(catalog) if catalog else (rng.choice(BRANDS), None)

        if employee_ids and rng.random() < 1 / 3:  # about a third are on loan to an employee
            holder_type, holder_id = "employee", rng.choice(employee_ids)
        else:
            holder_type, holder_id = "location", rng.choice(location_ids)

        serial = None
        while serial is None or serial.casefold() in taken:
            serial = f"{serial_prefix(category.name)}-{rng.randrange(1_000_000):06d}"
        taken.add(serial.casefold())

        rows.append(
            {
                "serial_number": serial,
                "category_id": category.id,
                "brand": brand,
                "description": model,
                "holder_type": holder_type,
                "holder_id": holder_id,
                "version": 1,  # a bulk insert does not set the version column itself
            }
        )

    # The look-alike holders that are here: with --employees 2, only the
    # first two look-alike employees are.
    employee_by_name = dict(db.execute(select(Employee.name, Employee.id)).all())
    location_by_name = dict(db.execute(select(Location.name, Location.id)).all())
    holders = [("employee", employee_by_name[name])
               for name in LOOKALIKE_EMPLOYEES if name in employee_by_name]
    holders += [("location", location_by_name[name]) for name in LOOKALIKE_LOCATIONS]
    add_lookalikes(rows, holders)

    # One INSERT statement run with every row (executemany), instead of
    # building 10000 Asset objects that the session must track.
    if rows:
        db.execute(insert(Asset), rows)
    db.commit()
    return len(SAMPLE_CATEGORIES), len(LOCATIONS), employee_count, asset_count


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Delete all data, then add sample locations, employees and assets."
    )
    parser.add_argument(
        "--employees", type=int, default=1000, help="how many sample employees (default 1000)"
    )
    parser.add_argument("--assets", type=int, default=10000, help="how many assets (default 10000)")
    parser.add_argument("--random-seed", type=int, help="the same number gives the same assets")
    args = parser.parse_args()
    if args.employees < 0:
        parser.error("--employees must be 0 or more")
    if args.assets < 0:
        parser.error("--assets must be 0 or more")
    try:
        categories, locations, employees, assets = add_sample_data(
            args.employees, args.assets, args.random_seed
        )
    except ValueError as exc:
        raise SystemExit(f"Error: {exc}") from None
    print(
        f"Reset the database. Added {categories} categories, {locations} locations, "
        f"{employees} employees and {assets} assets."
    )
