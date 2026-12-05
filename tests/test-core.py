import math

import pandas as pd
import pytest

from flux.core import Settings, analyze, cents, material, overview, percentage, read_input, rollup, validate
from flux.sample import write_sample


def test_sample_reconciles(data):
    result = analyze(data)
    assert len(result) == 20
    assert result.material.sum() == 7
    summary = overview(result)
    assert summary["current"] == {"revenue": 10150000.0, "expense": 9790000.0, "result": 360000.0}
    assert summary["prior"]["revenue"] == 10000000
    assert sum(rollup(result, "department").current) == result.current.sum()
    assert sum(rollup(result, "account").budget_delta) == result.budget_delta.sum()


def test_known_expense_and_revenue_movements(data):
    result = analyze(data)
    labor = result[(result.account == "5100") & (result.department == "Fabrication")].iloc[0]
    assert labor.budget_delta == 100000
    assert labor.budget_pct == pytest.approx(100000 / 1100000)
    assert labor.budget_impact == -100000
    assert labor.budget_direction == "unfavorable"
    revenue = result[(result.account == "4000") & (result.department == "Fabrication")].iloc[0]
    assert revenue.budget_direction == "favorable"
    assert revenue.budget_impact == 100000


def test_debit_positive_matches_normal(data):
    signed = data.copy()
    signed.loc[signed.account_type == "revenue", "amount"] *= -1
    pd.testing.assert_frame_equal(analyze(data), analyze(signed, Settings(convention="debit-positive")))


def test_duplicate_lines_aggregate_exactly(data):
    split = pd.concat([data.assign(amount=data.amount / 2)] * 2, ignore_index=True)
    pd.testing.assert_frame_equal(analyze(data), analyze(split))


def test_missing_comparison_is_not_zero(data):
    with pytest.raises(ValueError, match="explicit zero"):
        analyze(data.iloc[1:])


def test_absent_budget_rejected(data):
    with pytest.raises(ValueError, match="current budget"):
        analyze(data[data.scenario == "actual"])


def test_empty_selection_rejected(data):
    with pytest.raises(ValueError, match="No data"):
        analyze(data, Settings(current="2099-10", prior="2099-09"))


@pytest.mark.parametrize("bad", ["", "not a number", "NaN", "inf", "-inf", "$12", "1,000", None, 1e20])
def test_invalid_amounts_rejected(bad):
    with pytest.raises(ValueError):
        cents(bad)


def test_cent_rounding_and_negative_base():
    assert cents("1.005") == 101
    assert cents("-1.005") == -101
    assert percentage(25, -100) == 0.25
    assert percentage(1, 0) is None


@pytest.mark.parametrize("absolute,percent", [(-1, 0.05), (1, -0.1), (math.inf, 0.1), (1, math.nan)])
def test_bad_thresholds(absolute, percent):
    with pytest.raises(ValueError):
        Settings(absolute=absolute, percent=percent)


def test_threshold_boundaries():
    s = Settings(absolute=25, percent=0.05)
    assert material(2500, 50000, s)
    assert not material(2499, 50000, s)
    assert not material(2500, 50001, s)
    assert material(2500, 0, s)
    assert not material(1, 0, s)
    assert not material(0, 0, Settings(absolute=0, percent=0))
    assert material(1, 0, Settings(absolute=25, percent=0.05, threshold_mode="either"))


def test_zero_base_no_infinite_percentage(data):
    data.loc[(data.account == "5400") & (data.scenario == "budget"), "amount"] = 0
    result = analyze(data)
    row = result[(result.account == "5400") & (result.department == "Fabrication")].iloc[0]
    assert pd.isna(row.budget_pct)
    assert row.budget_material
    assert "zero base" in row.commentary
    assert "nan%" not in row.commentary.lower()


def test_prior_can_independently_trigger_materiality(data):
    data.loc[(data.period == "2026-10") & (data.scenario == "budget"), "amount"] = data.loc[
        (data.period == "2026-10") & (data.scenario == "actual"), "amount"
    ].to_numpy()
    result = analyze(data)
    assert not result.budget_material.any()
    assert result.prior_material.any()
    assert result.material.any()


def test_tb_balance_sheet_has_no_profit_impact(data):
    row = data.iloc[:3].copy()
    row["account"] = "1000"
    row["account_name"] = "Cash"
    row["account_type"] = "asset"
    result = analyze(row)
    assert result.iloc[0].budget_direction == "movement"
    assert result.iloc[0].budget_impact is None
    assert overview(result)["current"]["result"] == 0


@pytest.mark.parametrize("column,value", [("scenario", "forecast"), ("account_type", "unknown"),
                                          ("department", " "), ("account", None)])
def test_invalid_schema_values(data, column, value):
    data.loc[0, column] = value
    with pytest.raises(ValueError):
        validate(data)


def test_mapping_conflict(data):
    data.loc[0, "account_name"] = "Different name"
    with pytest.raises(ValueError, match="consistent"):
        validate(data)


def test_missing_column_and_empty(data):
    with pytest.raises(ValueError, match="Missing columns"):
        validate(data.drop(columns="department"))
    with pytest.raises(ValueError, match="input rows"):
        validate(data.iloc[:0])


def test_io_roundtrip_and_string_account_ids(tmp_path):
    write_sample(tmp_path)
    csv = read_input(tmp_path / "Synthetic industrial P&L.csv")
    xlsx = read_input(tmp_path / "Synthetic industrial P&L.xlsx")
    pd.testing.assert_frame_equal(analyze(csv), analyze(xlsx))
    assert csv.account.iloc[0] == "4000"
    with pytest.raises(ValueError, match="CSV or XLSX"):
        read_input(tmp_path / "unsupported.xls")


def test_rules_do_not_invent_drivers(data):
    data["driver"] = ""
    result = analyze(data)
    assert all("Driver not provided" in x for x in result.loc[result.material, "commentary"])
    assert not any("due to" in x for x in result.commentary)


def test_rollup_materiality_is_recomputed(data):
    result = analyze(data)
    grouped = rollup(result, "department", Settings(absolute=100000, percent=0.01))
    row = grouped[(grouped.department == "Fabrication") & (grouped.account_type == "expense")].iloc[0]
    assert row.budget_material
    assert row.budget_direction == "unfavorable"
    assert row.budget_pct == pytest.approx(row.budget_delta / abs(row.budget))


def test_blank_corrupt_xlsx_has_useful_error(tmp_path):
    path = tmp_path / "Broken.xlsx"
    path.write_bytes(b"PK-not-a-workbook")
    with pytest.raises(ValueError, match="valid XLSX"):
        read_input(path)


def test_rounded_cents_aggregate_without_float_drift(data):
    data["amount"] = "0.10"
    split = pd.concat([data] * 3, ignore_index=True)
    result = analyze(split, Settings(absolute=0, percent=0))
    assert all(result.current == 0.3)
    assert all(result.budget_delta == 0)
    assert not result.material.any()
