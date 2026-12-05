"""Deterministic synthetic industrial P&L. No customer or company records."""
from pathlib import Path

import pandas as pd
import xlsxwriter


def sample_data():
    # Monthly revenue totals $10m prior, $10.3m budget and $10.15m current.
    # The fictional issuer has a $120m annual revenue baseline.
    accounts = [
        ("4000", "Net sales", "revenue", [6000000, 4000000], [6300000, 4000000], [6400000, 3750000]),
        ("5000", "Raw materials", "expense", [2700000, 1800000], [2810000, 1800000], [3020000, 1720000]),
        ("5100", "Direct labor", "expense", [1080000, 720000], [1100000, 720000], [1200000, 700000]),
        ("5200", "Freight", "expense", [180000, 120000], [185000, 120000], [240000, 125000]),
        ("5300", "Utilities", "expense", [210000, 140000], [215000, 140000], [225000, 135000]),
        ("5400", "Maintenance", "expense", [150000, 100000], [155000, 100000], [245000, 90000]),
        ("5500", "Depreciation", "expense", [180000, 120000], [180000, 120000], [180000, 120000]),
        ("5600", "Plant overhead", "expense", [330000, 220000], [340000, 220000], [345000, 225000]),
    ]
    notes = {
        ("4000", "Components"): "Synthetic scenario: a scheduled customer shutdown reduced shipments.",
        ("5000", "Fabrication"): "Synthetic scenario: alloy surcharges increased purchased material cost.",
        ("5100", "Fabrication"): "Synthetic scenario: weekend overtime supported the shipment schedule.",
        ("5400", "Fabrication"): "Synthetic scenario: an unplanned press repair was expensed in October.",
    }
    rows = []
    for account, name, kind, prior, budget, current in accounts:
        for i, department in enumerate(["Fabrication", "Components"]):
            for period, scenario, amounts in [("2026-09", "actual", prior), ("2026-10", "budget", budget),
                                              ("2026-10", "actual", current)]:
                rows.append(dict(account=account, account_name=name, account_type=kind, department=department,
                                 period=period, scenario=scenario, amount=amounts[i],
                                 driver=notes.get((account, department), "") if scenario == "actual" and
                                 period == "2026-10" else ""))
    for account, name, amounts in [
        ("6100", "Salaries and benefits", [700000, 735000, 720000]),
        ("6200", "Professional fees", [100000, 100000, 165000]),
        ("6300", "Travel and selling", [150000, 160000, 145000]),
        ("6400", "Insurance and systems", [180000, 185000, 190000]),
    ]:
        for (period, scenario), amount in zip(
            [("2026-09", "actual"), ("2026-10", "budget"), ("2026-10", "actual")], amounts
        ):
            rows.append(dict(account=account, account_name=name, account_type="expense", department="Corporate",
                             period=period, scenario=scenario, amount=amount, driver=""))
    return pd.DataFrame(rows)


def write_sample(directory):
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    df = sample_data()
    df.to_csv(directory / "Synthetic industrial P&L.csv", index=False)
    with xlsxwriter.Workbook(str(directory / "Synthetic industrial P&L.xlsx"),
                            {"strings_to_formulas": False, "strings_to_urls": False}) as wb:
        ws = wb.add_worksheet("Synthetic inputs")
        head = wb.add_format({"bold": True, "bg_color": "#162C43", "font_color": "white"})
        amount = wb.add_format({"font_name": "Arial", "font_color": "#0000FF",
                                "num_format": '#,##0.00_);(#,##0.00);"–"_)'})
        ws.write_row(0, 0, list(df.columns), head)
        for i, row in enumerate(df.itertuples(index=False, name=None), 1):
            ws.write_row(i, 0, row)
            ws.write_number(i, 6, row[6], amount)
        ws.set_column(0, 0, 12)
        ws.set_column(1, 1, 28)
        ws.set_column(2, 5, 18)
        ws.set_column(6, 6, 20)
        ws.set_column(7, 7, 80)
        ws.freeze_panes(1, 2)
        ws.hide_gridlines(2)
        ws.autofilter(0, 0, len(df), len(df.columns) - 1)
    return df
