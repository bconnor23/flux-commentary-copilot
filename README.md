# Flux Commentary Copilot

**A finance consulting portfolio demo by Brendan Connor.** Turn two periods of actuals and a current-period budget into a reconciled variance review, a formatted Excel workpaper, and a management commentary draft.

The calculation engine and rules commentary run locally without an API key. An optional OpenAI-compatible endpoint can draft an additional executive narrative from material rows. It never owns the calculations.

All included financial data is **entirely synthetic**. The scenario is a fictional, PE-backed industrial manufacturer with a $120m annual revenue baseline. No employer, client, portfolio company or other real company's financial records were used.

## Start in two minutes

Python 3.10–3.12 recommended. Run from the repository root:

```bash
python -m venv .venv
source .venv/bin/activate
# Windows PowerShell: .venv\Scripts\Activate.ps1
python -m pip install -e '.[dev]'

flux analyze 'samples/Synthetic industrial P&L.csv' \
  --current 2026-10 --prior 2026-09 --output outputs

streamlit run app.py
```

Open the localhost address printed by Streamlit. The synthetic example loads automatically. Upload your own normalized CSV/XLSX or adjust the periods, materiality and sign convention in the sidebar. The app has commentary, account detail, department comparisons, and Excel download views.

The CLI writes `Flux analysis.xlsx`, `Flux analysis.csv`, and `Flux analysis.json`. No API calls occur unless you pass `--llm` or explicitly request an AI draft in the UI. Merely setting a key does not enable AI drafting.

## See the work

Screenshots below were generated locally from a real CLI run and the saved XLSX, using synthetic data. Workbook images are rendered previews, not captures from Microsoft Excel. No hosted demo is required.

![Actual CLI output rendered locally](docs/CLI%20run.png)

![Management summary from the saved Excel export](docs/Excel%20summary.png)

![Account detail showing favorable and unfavorable variances](docs/Excel%20detail.png)

[Open the synthetic example workbook](docs/Example%20analysis.xlsx)

The sample's October revenue is **$10.15m**, versus a **$10.30m** budget. Reported P&L result is **$360k**, **$555k below budget**. Seven of twenty account/department combinations cross the default materiality thresholds. The raw-material, labor and maintenance notes describe deliberately invented operating events; the professional-fees variance deliberately has no driver note.

## Input contract

Supply one long-form file containing the three comparison buckets. For XLSX, Flux reads the **first worksheet**, with headers in row 1. It consumes numeric cell values, not formulas without cached values. Do not include subtotal rows alongside their details.

| Column | Meaning | Example |
| --- | --- | --- |
| `account` | Stable string account ID; leading zeros preserved | `5100` |
| `account_name` | One consistent name per account | `Direct labor` |
| `account_type` | `revenue`, `expense`, `asset`, `liability`, `equity` | `expense` |
| `department` | Stable department label | `Fabrication` |
| `period` | Exact period label; ISO year-month recommended | `2026-10` |
| `scenario` | `actual` or `budget`, lowercase | `actual` |
| `amount` | Plain numeric dollars; no symbols or thousands separators | `1200000` |
| `driver` | Optional supplied explanation, explicitly treated as unverified | `Weekend overtime` |

```csv
account,account_name,account_type,department,period,scenario,amount
5100,Direct labor,expense,Fabrication,2026-09,actual,1080000
5100,Direct labor,expense,Fabrication,2026-10,budget,1100000
5100,Direct labor,expense,Fabrication,2026-10,actual,1200000
```

Each selected account/department needs a current actual, prior actual and current budget. A genuinely new or closed balance needs **explicit zero rows**. Missing coverage raises an error. Repeated account/department/period/scenario lines are aggregated; this supports transaction-level imports but does not detect accidentally repeated source files. Account names and types must remain consistent. Unselected periods and prior-period budgets are ignored after schema validation.

Combine separate source files into this schema before running Flux. Wide ERP exports need reshaping and account mapping first. Trial balances are supported as mapped account balances; Flux does not infer debit/credit signs, validate a complete trial-balance tie-out, or convert cumulative YTD balances into monthly activity.

### Sign convention

`--convention normal` is the default: revenue, expense and normal balance-sheet balances are positive. Reversals can be negative.

For a signed trial balance with debits positive and credits negative, use `--convention debit-positive`. Flux reverses revenue, liability and equity signs before comparing periods. It leaves assets and expenses unchanged. Never mix conventions in one import.

## Calculation and commentary policy

| Measure | Definition |
| --- | --- |
| Budget variance | Current actual − current budget |
| Prior-period flux | Current actual − prior actual |
| Percentage change | Dollar change ÷ absolute comparison balance |
| Revenue profit impact | Dollar change |
| Expense profit impact | Negative dollar change |
| Balance-sheet movement | No favorable/unfavorable or profit-impact claim |

Inputs are rounded **half away from zero to cents** before integer aggregation. Defaults are **$25,000 and 5%**, both inclusive. `--threshold-mode both` requires both gates; `either` requires one. Each comparison is evaluated separately. Either comparison can flag a row. An unchanged balance never flags, even with zero thresholds.

For a zero comparison balance, percentage is undefined (JSON `null`, Excel blank). A nonzero change from zero passes the percentage gate, while the selected dollar gate still applies in `both` mode. Negative comparison balances use their absolute value as the denominator.

Detail is analyzed at account/department level. Separate account and department views recompute percentages and materiality on aggregated balances, keeping account types separate. They can reveal movements spread across individually small accounts; material detail counts and drafts refer to the detail level. The UI's department profit-impact chart nets revenue and expense impacts explicitly.

The reported P&L result is uploaded revenue less uploaded expenses. The sample includes depreciation. **This is not an EBITDA calculation.** Amounts use one currency and comparable period lengths; Flux does not translate currencies or infer seasonality, volume/price, mix, working-capital drivers or forecast effects.

Rules commentary states the amount, comparison and financial direction. If a material movement lacks a supplied cause, it says so:

> Professional fees / Corporate was $65,000 above budget (65.0%; unfavorable); $65,000 above prior period (65.0%; unfavorable). Driver not provided. Confirm the cause with the department owner before the management review.

## Excel deliverable

Five sheets provide a management summary, account/department detail, department and account rollups, and material rules commentary. Optional AI drafts receive their own sixth sheet.

- Arial, navy section headers, restrained highlighting, frozen panes and print settings.
- USD thousands, consistent precision, right-aligned numbers and accounting formats that reserve closing-parenthesis width for positive values. Negatives use parentheses; zeros use dashes.
- Blue hardcoded financial values and black formulas. Detail variances and percentages have formulas with cached results, so readers can inspect results without recalculation.
- This is an **analysis snapshot**. Rollups, flags, narrative and summary inputs do not recalculate from edited detail cells. Refresh the entire report through Flux after source or threshold changes.

## Optional AI draft

The optional adapter uses the Chat Completions request/response shape supported by OpenAI-compatible services. No provider SDK is required. Choose a model that supports the configured request parameters (`temperature`, `max_tokens`). A model's capabilities and retention terms depend on the provider.

```bash
# Supply secrets through your shell or secret manager; do not commit them.
export OPENAI_API_KEY='your-key'
export OPENAI_MODEL='your-compatible-model-id'
export OPENAI_BASE_URL='https://api.openai.com/v1'  # optional default

flux analyze 'samples/Synthetic industrial P&L.xlsx' \
  --current 2026-10 --prior 2026-09 --llm --output outputs
```

`.env.example` documents the variables; Flux does not automatically load `.env` files. Only explicitly enabled AI drafting sends data externally. The payload includes account/department labels and financial figures for at most 40 material detail rows. It excludes driver notes and nonmaterial rows. HTTPS is required except for HTTP on localhost. Redirects are rejected. Requests use a 30-second timeout, a bounded response and no automatic retries.

AI output is **unverified**, can contain errors, and never replaces the deterministic rules commentary. The system prompt prohibits invented causes and treats labels as data, but prompting cannot guarantee factual accuracy. The CLI saves rules exports before making an optional API request, so a provider failure leaves usable outputs and returns exit status 2. Review the provider's data handling terms before transmitting confidential data. Mocked API tests make no paid or external requests.

## Tests and local verification

```bash
pytest -q
flux sample --output samples  # deterministic regeneration of both input formats
python -m compileall -q flux app.py
```

Tests cover exact cent aggregation, CSV/XLSX equivalence, missing coverage, mapping conflicts, negative and zero bases, inclusive thresholds, sign normalization, aggregate materiality, rules commentary, Excel formulas/caches/alignment, formula-injection defenses, CLI failures, and optional API boundaries. GitHub Actions installs the project on Python 3.10 and 3.12 and runs the suite plus a sample XLSX smoke check. The workflow is supplied locally and has not been run on GitHub.

**Build-environment verification:** 53 tests passed; one Streamlit UI test was skipped because the offline build environment had no Streamlit installation and package downloads were unavailable. CLI and all five workbook sheets were exercised; each workbook sheet was rendered for review. The UI source compiles, but its runtime/layout has not been verified here. Installing the project dependencies enables the included `AppTest` UI check. No live LLM call was made.

## Design and boundaries

```text
CSV / XLSX → validate + normalize cents → account / department comparisons
                                        ├─ materiality + rules commentary
                                        ├─ account / department rollups
                                        ├─ Excel / CSV / JSON
                                        └─ optional API → separate unverified draft
```

`flux/core.py` owns calculations; `flux/sample.py` owns the synthetic scenario; `flux/export.py` owns workbook and snapshot output; `flux/llm.py` owns the explicit API boundary. The CLI and Streamlit UI share the same engine.

This is a single-user local demo, not a hardened multiuser financial system. Imports are limited to 100,000 rows, $1 trillion per row and $10 trillion of absolute input amounts; the UI also limits uploads to 10 MB. XLSX files should come from trusted sources. Uploaded files are processed in memory by the UI; generated exports contain the imported information. CSV exports neutralize leading spreadsheet formula characters, and XLSX writes imported strings as literal text. JSON preserves original labels. `.gitignore` excludes keys, virtual environments, generated outputs and local run logs. There is no authentication, ERP connector, database, telemetry integration, payment flow or automatic outbound message.

Local git only. No remote, deployment, hosted app or publication is configured. MIT licensed. For advisory and implementation conversations, use Brendan Connor's profile associated with this repository; no contact details are invented in this demo.
