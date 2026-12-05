from io import BytesIO
import json

from openpyxl import load_workbook

from flux.core import Settings, analyze
from flux.export import export_files, workbook


def test_excel_formulas_caches_and_alignment(data):
    result = analyze(data)
    raw = workbook(result, Settings())
    values = load_workbook(BytesIO(raw), data_only=True)
    formulas = load_workbook(BytesIO(raw), data_only=False)
    assert values["Management summary"]["B8"].value == 360
    for r, row in enumerate(result.to_dict("records"), 6):
        assert values["Account detail"][f"H{r}"].value == row["budget_delta"] / 1000
        assert formulas["Account detail"][f"H{r}"].value == f"=E{r}-F{r}"
        for c in ["E", "F", "G", "H", "J"]:
            cell = formulas["Account detail"][f"{c}{r}"]
            assert cell.alignment.horizontal == "right"
            assert cell.font.name == "Arial"
            assert cell.number_format == '#,##0.0_);(#,##0.0);"–"_)'
    for sheet in formulas:
        assert sheet.sheet_view.showGridLines is False
    assert formulas["Account detail"].freeze_panes == "C6"


def test_json_zero_base_is_null_and_csv_injection_safe(data, tmp_path):
    data.loc[data.scenario == "budget", "amount"] = 0
    data.loc[data.account == "4000", "account_name"] = '=HYPERLINK("https://invalid.example")'
    result = analyze(data)
    export_files(result, Settings(), tmp_path)
    content = (tmp_path / "Flux analysis.json").read_text()
    assert "NaN" not in content
    assert json.loads(content)["rows"][0]["budget_pct"] is None
    assert "'=HYPERLINK" in (tmp_path / "Flux analysis.csv").read_text()
    wb = load_workbook(tmp_path / "Flux analysis.xlsx", data_only=False)
    cells = [cell for row in wb["Account detail"] for cell in row if str(cell.value).startswith("=HYPERLINK")]
    assert cells and all(cell.data_type == "s" for cell in cells)


def test_ai_draft_kept_separate(data):
    wb = load_workbook(BytesIO(workbook(analyze(data), Settings(), "Unverified test draft")))
    assert wb["Optional AI draft"]["A6"].value == "Unverified test draft"
    assert "Rules commentary" in wb["Commentary"]["B5"].value
