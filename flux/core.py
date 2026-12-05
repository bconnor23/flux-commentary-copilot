"""Validated finance inputs and deterministic comparison engine.

Amounts are normalized to integer cents before aggregation. There is no LLM
dependency in the calculation or rules commentary path.
"""
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from pathlib import Path
from typing import BinaryIO, Union
from zipfile import BadZipFile

import pandas as pd

REQUIRED = ["account", "account_name", "account_type", "department", "period", "scenario", "amount"]
TYPES = {"revenue", "expense", "asset", "liability", "equity"}
KEYS = ["account", "account_name", "account_type", "department"]


@dataclass(frozen=True)
class Settings:
    current: str = "2026-10"
    prior: str = "2026-09"
    absolute: float = 25000
    percent: float = 0.05
    threshold_mode: str = "both"
    convention: str = "normal"

    def __post_init__(self):
        if not self.current or not self.prior or self.current == self.prior:
            raise ValueError("Choose two distinct, nonempty periods.")
        if not all(Decimal(str(v)).is_finite() and v >= 0 for v in [self.absolute, self.percent]):
            raise ValueError("Materiality thresholds must be finite and nonnegative.")
        if self.threshold_mode not in {"both", "either"}:
            raise ValueError("Threshold mode must be both or either.")
        if self.convention not in {"normal", "debit-positive"}:
            raise ValueError("Amount convention must be normal or debit-positive.")


def cents(value):
    try:
        d = Decimal(str(value))
        if not d.is_finite() or abs(d) > Decimal("1000000000000"):
            raise ValueError("Amount must be finite and within $1 trillion per input row.")
        return int((d * 100).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
    except (InvalidOperation, TypeError) as exc:
        raise ValueError("Amounts must be plain numbers in dollars, without currency symbols or commas.") from exc


def read_input(source: Union[str, Path, BinaryIO], filename=None):
    name = filename or str(source)
    suffix = Path(name).suffix.lower()
    try:
        if suffix == ".csv":
            df = pd.read_csv(source, dtype=str, keep_default_na=False)
        elif suffix == ".xlsx":
            df = pd.read_excel(source, sheet_name=0, dtype=str, keep_default_na=False, engine="openpyxl")
        else:
            raise ValueError("Use a CSV or XLSX file (first worksheet only).")
    except (BadZipFile, UnicodeError) as exc:
        raise ValueError("Unable to read file. Provide a UTF-8 CSV or a valid XLSX workbook.") from exc
    return validate(df)


def validate(df):
    missing = set(REQUIRED) - set(df.columns)
    if missing:
        raise ValueError("Missing columns: " + ", ".join(sorted(missing)))
    if df.empty or len(df) > 100000:
        raise ValueError("Provide 1–100,000 input rows.")
    df = df.copy()
    for col in REQUIRED[:-1]:
        if df[col].isna().any():
            raise ValueError(f"Blank value in {col}.")
        df[col] = df[col].astype(str).str.strip()
        if df[col].eq("").any():
            raise ValueError(f"Blank value in {col}.")
    if not set(df.account_type).issubset(TYPES):
        raise ValueError("account_type must be revenue, expense, asset, liability, or equity.")
    if not set(df.scenario).issubset({"actual", "budget"}):
        raise ValueError("scenario must be actual or budget (lowercase).")
    mapping = df.groupby("account")[["account_name", "account_type"]].nunique()
    if (mapping > 1).any().any():
        raise ValueError("An account must have one consistent name and account_type.")
    df["cents"] = df.amount.map(cents)
    if sum(abs(int(v)) for v in df.cents) > 10**15:
        raise ValueError("Total absolute input amounts exceed the $10 trillion demo limit.")
    df["driver"] = df.get("driver", pd.Series("", index=df.index)).fillna("").astype(str).str.strip()
    return df


def percentage(delta, base):
    return None if base == 0 else delta / abs(base)


def material(delta, base, settings):
    dollar = abs(delta) >= cents(settings.absolute)
    pct = percentage(delta, base)
    # A new/nonzero balance with a zero base passes the percentage gate.
    relative = abs(pct) >= settings.percent if pct is not None else delta != 0
    return delta != 0 and (dollar and relative if settings.threshold_mode == "both" else dollar or relative)


def money(value):
    return f"(${abs(value):,.0f})" if value < 0 else f"${value:,.0f}"


def direction(kind, delta):
    if delta == 0:
        return "flat"
    if kind not in {"revenue", "expense"}:
        return "movement"
    impact = delta if kind == "revenue" else -delta
    return "favorable" if impact > 0 else "unfavorable"


def draft(row):
    parts = []
    for prefix, label in [("budget", "budget"), ("prior", "prior period")]:
        delta = row[f"{prefix}_delta"]
        pct = row[f"{prefix}_pct"]
        change = "above" if delta > 0 else "below" if delta < 0 else "in line with"
        rate = "zero base; percentage not meaningful" if pct is None else f"{abs(pct):.1%}"
        parts.append(f"{money(abs(delta))} {change} {label} ({rate}; {row[f'{prefix}_direction']})")
    text = f"{row['account_name']} / {row['department']} was " + "; ".join(parts) + "."
    if row["driver"]:
        text += " Supplied driver note (unverified): " + row["driver"]
    elif row["material"]:
        text += " Driver not provided. Confirm the cause with the department owner before the management review."
    return text


def analyze(df, settings=Settings()):
    df = validate(df)
    selected = df[((df.period == settings.current) & df.scenario.isin(["actual", "budget"])) |
                  ((df.period == settings.prior) & (df.scenario == "actual"))].copy()
    selected["bucket"] = selected.apply(
        lambda r: "budget" if r.scenario == "budget" else "current" if r.period == settings.current else "prior",
        axis=1,
    )
    if selected.empty:
        raise ValueError("No data for the selected periods.")
    if settings.convention == "debit-positive":
        selected.loc[selected.account_type.isin(["revenue", "liability", "equity"]), "cents"] *= -1
    pivot = selected.groupby(KEYS + ["bucket"], sort=True).cents.sum().unstack("bucket")
    if not {"current", "prior", "budget"}.issubset(pivot.columns) or pivot.isna().any().any():
        raise ValueError("Every account/department needs current actual, prior actual, and current budget. "
                         "Supply explicit zero rows for new or closed accounts; missing values are not zero.")
    notes = selected[selected.bucket == "current"].groupby(KEYS).driver.agg(
        lambda x: " ".join(dict.fromkeys(v for v in x if v))
    )
    rows = []
    for index, values in pivot.iterrows():
        row = dict(zip(KEYS, index))
        row.update({k: int(values[k]) / 100 for k in ["current", "prior", "budget"]})
        row["driver"] = notes.get(index, "")
        for base in ["budget", "prior"]:
            delta = int(values.current) - int(values[base])
            row[f"{base}_delta"] = delta / 100
            row[f"{base}_pct"] = percentage(delta, int(values[base]))
            row[f"{base}_material"] = material(delta, int(values[base]), settings)
            row[f"{base}_direction"] = direction(row["account_type"], delta)
            row[f"{base}_impact"] = (delta / 100 * (1 if row["account_type"] == "revenue" else -1)
                                      if row["account_type"] in {"revenue", "expense"} else None)
        row["material"] = row["budget_material"] or row["prior_material"]
        row["commentary"] = draft(row)
        rows.append(row)
    result = pd.DataFrame(rows)
    result["rank"] = result[["budget_delta", "prior_delta"]].abs().max(axis=1)
    return result.sort_values(["material", "rank", "account", "department"], ascending=[False, False, True, True]
                             ).drop(columns="rank").reset_index(drop=True)


def rollup(result, by, settings=Settings()):
    """Keep account types separate: adding revenue and cost is not a profit metric."""
    grouped = result.groupby([by, "account_type"], as_index=False)[
        ["current", "prior", "budget", "budget_delta", "prior_delta"]
    ].sum()
    records = []
    for row in grouped.to_dict("records"):
        for base in ["budget", "prior"]:
            delta, comparison = cents(row[f"{base}_delta"]), cents(row[base])
            row[f"{base}_pct"] = percentage(delta, comparison)
            row[f"{base}_material"] = material(delta, comparison, settings)
            row[f"{base}_direction"] = direction(row["account_type"], delta)
        row["material"] = row["budget_material"] or row["prior_material"]
        records.append(row)
    return pd.DataFrame(records)


def overview(result):
    pnl = result[result.account_type.isin(["revenue", "expense"])].copy()
    values = {}
    for period in ["current", "prior", "budget"]:
        revenue = pnl.loc[pnl.account_type == "revenue", period].sum()
        expense = pnl.loc[pnl.account_type == "expense", period].sum()
        values[period] = {"revenue": float(revenue), "expense": float(expense), "result": float(revenue - expense)}
    return values
