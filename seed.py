"""Reset the database to sample data: run `python seed.py`.

Deletes everything first: it drops every table, then runs init_db() to make
them again with the triggers and the default categories. Then it adds the
sample locations, employees and random assets. Options: --employees N
(default 1000), --assets N (default 10000), and --random-seed N for the same
assets each time.
"""

import argparse
import random
import re

from sqlalchemy import insert, select

from brands import BRANDS
from database import db, engine
from init_db import init_db
from models import Asset, Base, Category, Employee, Location

LOCATIONS = (
    "HQ Floor 1",
    "HQ Floor 2",
    "HQ Floor 3",
    "HQ Floor 4",
    "HQ Floor 5",
    "HQ Floor 6",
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

# Employee names are every first name with every last name: 50 x 50 = 2500.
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
        ("Apple", "iPhone 16"),
        ("Samsung", "Galaxy S24"),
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

    The fixed seed mixes the names, so the first count are not all "Aisha",
    but keeps their order the same each time.
    """
    names = [f"{first} {last}" for first in FIRST_NAMES for last in LAST_NAMES]
    if count > len(names):
        raise ValueError(f"There are only {len(names)} sample employee names.")
    random.Random("employee names").shuffle(names)
    return names[:count]


def serial_prefix(category_name):
    """ "Laptop" -> "LAP", "PC" -> "PCX"."""
    letters = re.sub(r"[^A-Za-z]", "", category_name).upper()
    return (letters[:3] or "AST").ljust(3, "X")


def add_sample_data(employee_count=1000, asset_count=10000, random_seed=None):
    """Reset the database, then add the sample locations, employee_count
    employees and asset_count random assets.

    Returns (locations added, employees added, assets added).
    """
    rng = random.Random(random_seed)
    names = employee_names(employee_count)  # before the reset: it raises if count is too big
    reset_database()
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

    # One INSERT statement run with every row (executemany), instead of
    # building 10000 Asset objects that the session must track.
    if rows:
        db.execute(insert(Asset), rows)
    db.commit()
    return len(LOCATIONS), employee_count, asset_count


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
        locations, employees, assets = add_sample_data(
            args.employees, args.assets, args.random_seed
        )
    except ValueError as exc:
        raise SystemExit(f"Error: {exc}") from None
    print(
        f"Reset the database. Added {locations} locations, {employees} employees "
        f"and {assets} assets."
    )
