"""Portable, cached-formula Excel export and machine-readable snapshot."""
from io import BytesIO
import json
from pathlib import Path

import pandas as pd
import xlsxwriter

from flux.core import overview, rollup

NUMBER = '#,##0.0_);(#,##0.0);"–"_)'
PERCENT = '0.0%_);(0.0%);"–"_)'


def clean(value):
    if isinstance(value, dict):
        return {k: clean(v) for k, v in value.items()}
    if isinstance(value, list):
        return [clean(v) for v in value]
    return None if isinstance(value, float) and pd.isna(value) else value


def workbook(result, settings, llm_draft=None):
    output = BytesIO()
    with xlsxwriter.Workbook(output, {"in_memory": True, "strings_to_formulas": False,
                                     "strings_to_urls": False}) as wb:
        base = {"font_name": "Arial", "font_size": 10, "valign": "vcenter"}
        text = wb.add_format(base)
        blue = wb.add_format({**base, "font_color": "#0000FF", "num_format": NUMBER, "align": "right"})
        number = wb.add_format({**base, "num_format": NUMBER, "align": "right"})
        percent = wb.add_format({**base, "num_format": PERCENT, "align": "right"})
        blue_percent = wb.add_format({**base, "num_format": PERCENT, "align": "right", "font_color": "#0000FF"})
        header = wb.add_format({**base, "bold": True, "bg_color": "#162C43", "font_color": "white"})
        title = wb.add_format({**base, "bold": True, "font_size": 18, "font_color": "#162C43"})
        wrap = wb.add_format({**base, "text_wrap": True, "valign": "top"})

        def sheet(name, headers):
            ws = wb.add_worksheet(name)
            ws.hide_gridlines(2)
            ws.set_zoom(85)
            ws.set_default_row(22)
            ws.write(0, 0, "FLUX / Commentary Copilot", title)
            ws.write(1, 0, f"{settings.current} actual vs {settings.prior} actual and {settings.current} budget. USD in thousands.", text)
            ws.write(2, 0, "Analysis snapshot. Refresh in Flux after changing source data. Blank percentage = zero base.", text)
            ws.write_row(4, 0, headers, header)
            ws.freeze_panes(5, 2)
            ws.set_landscape()
            ws.fit_to_pages(1, 0)
            ws.repeat_rows(0, 4)
            ws.set_paper(9)
            return ws

        summary = sheet("Management summary", ["Metric", "Current", "Budget", "Prior", "vs budget", "vs prior"])
        summary.set_column(0, 0, 36)
        summary.set_column(1, 5, 19)
        totals = overview(result)
        for r, (key, label) in enumerate([("revenue", "Revenue"), ("expense", "Expenses"),
                                         ("result", "Reported P&L result")], 5):
            summary.write(r, 0, label, text)
            for c, p in enumerate(["current", "budget", "prior"], 1):
                summary.write_number(r, c, totals[p][key] / 1000, blue)
            summary.write_formula(r, 4, f"=B{r+1}-C{r+1}", number,
                                  (totals["current"][key] - totals["budget"][key]) / 1000)
            summary.write_formula(r, 5, f"=B{r+1}-D{r+1}", number,
                                  (totals["current"][key] - totals["prior"][key]) / 1000)
        summary.write(10, 0, "Materiality controls", header)
        summary.write(11, 0, "Absolute threshold (USD thousands)", text)
        summary.write_number(11, 1, settings.absolute / 1000, blue)
        summary.write(12, 0, "Percentage threshold", text)
        summary.write_number(12, 1, settings.percent, blue_percent)
        summary.write(13, 0, "Gate", text)
        summary.write(13, 1, settings.threshold_mode, text)
        summary.write(15, 0, "Result includes uploaded revenue less expenses; no EBITDA adjustment is assumed.", text)
        summary.write(16, 0, "Balance-sheet accounts are excluded from P&L result and have no favorable/unfavorable label.", text)
        summary.print_area(0, 0, 17, 5)

        detail = sheet("Account detail", ["Account", "Account name", "Department", "Type", "Current", "Budget", "Prior",
                                           "vs budget", "% budget", "vs prior", "% prior", "Material", "Budget impact", "Prior impact"])
        detail.set_column(0, 0, 12)
        detail.set_column(1, 1, 29)
        detail.set_column(2, 3, 18)
        detail.set_column(4, 10, 17)
        detail.set_column(11, 13, 18)
        for r, row in enumerate(result.to_dict("records"), 5):
            excel = r + 1
            detail.write_row(r, 0, [row[k] for k in ["account", "account_name", "department", "account_type"]], text)
            for c, key in enumerate(["current", "budget", "prior"], 4):
                detail.write_number(r, c, row[key] / 1000, blue)
            for delta_col, pct_col, base_col, key in [(7, 8, "F", "budget"), (9, 10, "G", "prior")]:
                delta_letter = "H" if key == "budget" else "J"
                detail.write_formula(r, delta_col, f"=E{excel}-{base_col}{excel}", number, row[f"{key}_delta"] / 1000)
                cache = row[f"{key}_pct"]
                cache = "" if pd.isna(cache) else cache
                detail.write_formula(r, pct_col,
                                     f'=IF({base_col}{excel}=0,"",{delta_letter}{excel}/ABS({base_col}{excel}))', percent, cache)
            detail.write(r, 11, "YES" if row["material"] else "", text)
            detail.write_row(r, 12, [row["budget_direction"], row["prior_direction"]], text)
        detail.autofilter(4, 0, 4 + len(result), 13)
        detail.conditional_format(5, 11, 4 + len(result), 11, {"type": "text", "criteria": "containing", "value": "YES",
                                  "format": wb.add_format({"bg_color": "#FFF1D6", "font_color": "#775000"})})
        detail.print_area(0, 0, 4 + len(result), 13)

        for by, name in [("department", "Department view"), ("account", "Account view")]:
            ws = sheet(name, [by.title(), "Type", "Current", "Prior", "Budget", "vs budget", "vs prior",
                              "% budget", "% prior", "Material"])
            ws.set_column(0, 1, 25)
            ws.set_column(2, 6, 19)
            ws.set_column(7, 9, 17)
            grouped = rollup(result, by, settings)
            for r, row in enumerate(grouped.to_dict("records"), 5):
                ws.write_row(r, 0, [row[by], row["account_type"]], text)
                for c, key in enumerate(["current", "prior", "budget", "budget_delta", "prior_delta"], 2):
                    ws.write_number(r, c, row[key] / 1000, blue)
                for c, key in [(7, "budget_pct"), (8, "prior_pct")]:
                    if row[key] is not None and not pd.isna(row[key]):
                        ws.write_number(r, c, row[key], percent)
                ws.write(r, 9, "YES" if row["material"] else "", text)
            ws.print_area(0, 0, r, 9)
        commentary = sheet("Commentary", ["Account / department", "Rules commentary — review before use"])
        commentary.set_column(0, 0, 38)
        commentary.set_column(1, 1, 115)
        for r, row in enumerate(result[result.material].to_dict("records"), 5):
            commentary.write(r, 0, f"{row['account_name']} / {row['department']}", wrap)
            commentary.write(r, 1, row["commentary"], wrap)
            commentary.set_row(r, 78)
        if llm_draft:
            ws = sheet("Optional AI draft", ["Unverified AI draft — reconcile against account detail"])
            ws.set_column(0, 0, 120)
            ws.write(5, 0, llm_draft, wrap)
            ws.set_row(5, 300)
    return output.getvalue()


def export_files(result, settings, directory, llm_draft=None):
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    (directory / "Flux analysis.xlsx").write_bytes(workbook(result, settings, llm_draft))
    # JSON preserves exact input strings; Excel/CSV exports neutralize formula injection.
    safe = result.copy()
    for col in safe.select_dtypes(include="object"):
        safe[col] = safe[col].map(lambda v: "'" + v if isinstance(v, str) and v.lstrip().startswith(("=", "+", "-", "@")) else v)
    safe.to_csv(directory / "Flux analysis.csv", index=False)
    payload = {"settings": settings.__dict__, "summary": overview(result),
               "rows": result.to_dict("records"), "llm_draft": llm_draft}
    (directory / "Flux analysis.json").write_text(json.dumps(clean(payload), indent=2, allow_nan=False), encoding="utf-8")
    return directory
