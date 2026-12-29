"""Create the sample datasets in datasets/sample. Every value is invented.

    python scripts/make_sample_data.py      (needs openpyxl, from backend/requirements.txt)

A fixed seed means the files come out the same every time. A few missing values and
duplicate rows are added on purpose, so the data checks have something to find.
"""

import csv
import math
import random
from datetime import date, timedelta
from pathlib import Path

import openpyxl

OUT = Path(__file__).resolve().parents[1] / "datasets" / "sample"


def write_csv(name: str, header: list[str], rows: list[list[object]]) -> None:
    with (OUT / name).open("w", newline="", encoding="utf-8") as file:
        writer = csv.writer(file, lineterminator="\n")
        writer.writerow(header)
        writer.writerows(rows)


def sales() -> None:
    rng = random.Random(7)
    products = {
        "Laptop": ("Electronics", 650),
        "Headphones": ("Electronics", 45),
        "Office chair": ("Furniture", 120),
        "Desk": ("Furniture", 210),
        "Notebook": ("Stationery", 4),
        "Pen set": ("Stationery", 9),
    }
    rows: list[list[object]] = []
    start = date(2025, 1, 1)
    for day in range(730):
        when = start + timedelta(days=day)
        # Slow growth plus a yearly season, so forecasting has a real pattern to find.
        demand = 1 + day / 1500 + 0.25 * math.sin(2 * math.pi * (day - 260) / 365)
        for _ in range(rng.randint(2, 4)):
            product = rng.choice(list(products))
            category, price = products[product]
            discount = rng.choice([0, 0, 0, 5, 10, 15])
            units = max(1, round(rng.gauss(8, 3) * demand * (1 + discount / 50)))
            unit_price = round(price * rng.uniform(0.95, 1.05), 2)
            revenue = round(units * unit_price * (1 - discount / 100), 2)
            region = rng.choice(["North", "South", "East", "West"])
            rows.append(
                [when, region, category, product, units, unit_price, discount, revenue]
            )
    for row in rng.sample(rows, 25):
        row[1] = ""  # region not recorded
    for row in rng.sample(rows, 10):
        rows.insert(rows.index(row), list(row))
    header = ["date", "region", "category", "product", "units", "unit_price", "discount_pct",
              "revenue"]
    write_csv("sales.csv", header, rows)


def churn() -> None:
    rng = random.Random(11)
    rows: list[list[object]] = []
    for number in range(1, 1201):
        tenure = rng.randint(1, 72)
        plan = rng.choices(["Basic", "Standard", "Premium"], [5, 3, 2])[0]
        charge = round({"Basic": 299, "Standard": 599, "Premium": 999}[plan] * rng.uniform(0.9, 1.1))
        tickets = min(9, int(rng.expovariate(0.8)))
        idle_days = min(60, int(rng.expovariate(1 / 9)))
        score = -1.6 - 0.04 * tenure + 0.45 * tickets + 0.07 * idle_days + 0.001 * charge
        left = "yes" if rng.random() < 1 / (1 + math.exp(-score)) else "no"
        rows.append([f"C{number:05d}", tenure, plan, charge, tickets, idle_days, left])
    for row in rng.sample(rows, 30):
        row[5] = ""
    header = ["customer_id", "tenure_months", "plan", "monthly_charge", "support_tickets",
              "days_since_last_login", "churned"]
    write_csv("customer_churn.csv", header, rows)


def finance() -> None:
    rng = random.Random(23)
    book = openpyxl.Workbook()
    monthly = book.active
    monthly.title = "Monthly"
    monthly.append(["month", "revenue", "cost_of_goods", "marketing", "salaries", "profit"])
    budget = book.create_sheet("Budget")
    budget.append(["month", "department", "budget", "actual"])
    for index in range(36):
        month = date(2024 + index // 12, index % 12 + 1, 1)
        marketing = round(rng.uniform(40_000, 90_000))
        revenue = round(500_000 + 6_000 * index + 1.8 * marketing + rng.gauss(0, 20_000))
        goods = round(revenue * rng.uniform(0.42, 0.5))
        salaries = 150_000 + 1_500 * index
        monthly.append(
            [month, revenue, goods, marketing, salaries, revenue - goods - marketing - salaries]
        )
        for department, planned in [("Sales", 90_000), ("Engineering", 140_000), ("Support", 45_000)]:
            budget.append([month, department, planned, round(planned * rng.uniform(0.85, 1.15))])
    for sheet in book.worksheets:
        for cell in sheet["A"][1:]:
            cell.number_format = "yyyy-mm-dd"
    book.save(OUT / "finance.xlsx")


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    sales()
    churn()
    finance()
    print(f"Wrote sample datasets to {OUT}")
