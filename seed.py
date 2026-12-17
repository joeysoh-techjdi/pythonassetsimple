"""Add sample data: run `python seed.py` after `python init_db.py`.

Adds the sample locations and employees that are missing, then random assets.
Options: --employees N (default 1000), --assets N (default 10000), and
--random-seed N for the same assets each time.
"""

import argparse
import random
import re

from sqlalchemy import insert, select

from brands import BRANDS
from database import db
from models import Asset, Category, Employee, Location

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


def add_missing(model, names):
    """Add the names that are not in the table yet. Returns how many were added."""
    existing = {name.casefold() for name in db.scalars(select(model.name))}
    missing = [name for name in names if name.casefold() not in existing]
    db.add_all([model(name=name) for name in missing])
    return len(missing)


def employee_names(count):
    """The first count sample employee names, the same ones on every run.

    The fixed seed mixes the names but keeps their order the same each time,
    so running the script again finds them and adds no duplicates.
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
    """Add the sample locations, employee_count employees, then asset_count random assets.

    Returns (locations added, employees added, assets added).
    """
    rng = random.Random(random_seed)
    locations_added = add_missing(Location, LOCATIONS)
    employees_added = add_missing(Employee, employee_names(employee_count))
    db.flush()

    categories = db.scalars(select(Category)).all()
    if not categories:
        raise ValueError("There are no categories. Add one first.")
    location_ids = db.scalars(select(Location.id)).all()
    employee_ids = db.scalars(select(Employee.id)).all()
    taken = {serial.casefold() for serial in db.scalars(select(Asset.serial_number))}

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
    return locations_added, employees_added, asset_count


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Add sample locations, employees and assets.")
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
    print(f"Added {locations} locations, {employees} employees and {assets} assets.")
