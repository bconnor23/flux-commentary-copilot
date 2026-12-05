"""Run with: streamlit run app.py"""
from pathlib import Path

import pandas as pd
import streamlit as st

from flux.core import Settings, analyze, money, overview, read_input, rollup
from flux.export import workbook
from flux.sample import sample_data

st.set_page_config(page_title="Flux | Commentary Copilot", page_icon="📊", layout="wide")
st.markdown("""<style>
    .block-container {padding-top:2.6rem; max-width:1440px}
    h1 {letter-spacing:-1.6px; font-weight:750!important}
    [data-testid="stMetric"] {background:white; border:1px solid #DEE5ED; padding:20px;
      border-radius:12px; font-variant-numeric:tabular-nums}
    [data-testid="stMetricLabel"] {color:#607387}
    .eyebrow {color:#087F8C; font-weight:700; letter-spacing:2px; font-size:12px}
    .intro {color:#607387; font-size:18px; margin-bottom:24px}
    footer {visibility:hidden}
    </style>""", unsafe_allow_html=True)
st.markdown('<div class="eyebrow">FLUX / FINANCE INTELLIGENCE</div>', unsafe_allow_html=True)
st.title("Make the movement clear.")
st.markdown('<div class="intro">Variance analysis and management commentary, with the numbers attached.</div>',
            unsafe_allow_html=True)

with st.sidebar:
    st.header("Analysis controls")
    st.caption("Local analysis · no API key required")
    upload = st.file_uploader("Upload trial balance or P&L", type=["csv", "xlsx"])
    st.caption("No file? The synthetic $120m industrial company is loaded below.")
    try:
        df = read_input(upload, upload.name) if upload is not None else sample_data()
    except (ValueError, OSError) as exc:
        st.error(str(exc))
        st.stop()
    periods = sorted(df.loc[df.scenario == "actual", "period"].unique(), reverse=True)
    if len(periods) < 2:
        st.error("Provide actuals for at least two periods.")
        st.stop()
    current = st.selectbox("Current period", periods, index=0)
    prior = st.selectbox("Prior period", periods, index=1)
    absolute = st.number_input("Dollar materiality (USD)", min_value=0, value=25000, step=5000)
    percent = st.number_input("Percentage materiality (%)", min_value=0.0, value=5.0, step=1.0)
    gate = st.selectbox("Threshold gate", ["both", "either"])
    convention = st.selectbox("Amount convention", ["normal", "debit-positive"])
    st.caption("Normal: revenue and expenses positive. Debit-positive: credits negative. Both gates use inclusive thresholds.")
    with st.expander("Input schema"):
        st.code("account, account_name, account_type,\ndepartment, period, scenario, amount")
        st.caption("scenario: actual or budget. One current budget and two actual periods. Explicit zeros required for missing balances.")

try:
    settings = Settings(current, prior, absolute, percent / 100, gate, convention)
    result = analyze(df, settings)
except ValueError as exc:
    st.error(str(exc))
    st.stop()
totals = overview(result)
now, budget = totals["current"], totals["budget"]
st.caption(("SYNTHETIC DEMO · Fictional PE-backed industrial company · " if upload is None else "UPLOADED DATA · ") +
           f"{current} vs {prior} and {current} budget · USD")
cols = st.columns(4)
def millions(value):
    return f"(${abs(value)/1e6:,.2f}m)" if value < 0 else f"${value/1e6:,.2f}m"


cols[0].metric("Revenue", millions(now['revenue']), f"{(now['revenue']-budget['revenue'])/1000:+,.0f}k USD vs budget")
cols[1].metric("Reported P&L result", millions(now['result']),
               f"{(now['result']-budget['result'])/1000:+,.0f}k USD vs budget")
cols[2].metric("Material movements", str(int(result.material.sum())), f"of {len(result)} account / department rows", delta_color="off")
cols[3].metric("Drafting mode", "Rules only", "Local and deterministic", delta_color="off")
st.write("")


def styled(frame):
    amounts = [c for c in ["current", "prior", "budget", "budget_delta", "prior_delta",
                           "budget_impact", "prior_impact"] if c in frame.columns]
    percentages = [c for c in ["budget_pct", "prior_pct"] if c in frame.columns]
    formats = {c: lambda v: "n.a." if pd.isna(v) else money(v) for c in amounts}
    formats.update({c: lambda v: "n.a." if pd.isna(v) else f"({abs(v):.1%})" if v < 0 else f"{v:.1%}"
                    for c in percentages})
    return frame.style.format(formats, na_rep="n.a.").set_properties(
        subset=amounts + percentages, **{"text-align": "right", "font-variant-numeric": "tabular-nums"})


tabs = st.tabs(["Management commentary", "Account detail", "Department view", "Method & export"])
with tabs[0]:
    left, right = st.columns([1.6, 1])
    with left:
        st.subheader("What needs attention")
        st.caption("Ranked by the larger absolute movement against budget or prior period. Driver notes are unverified.")
        material = result[result.material]
        if material.empty:
            st.success("No movements meet the selected materiality thresholds.")
        for row in material.to_dict("records"):
            with st.container(border=True):
                st.markdown(f"**{row['account_name']} · {row['department']}**")
                st.write(row["commentary"])
    with right:
        st.subheader("Profit impact vs budget")
        st.caption("Revenue less expenses. USD thousands. Balance-sheet movements excluded.")
        impact = result[result.account_type.isin(["revenue", "expense"])].groupby("department").budget_impact.sum() / 1000
        st.bar_chart(impact, color="#087F8C", horizontal=True)
        st.info("The draft states what changed. A cause appears only when an input driver note is supplied.")
        st.download_button("Download formatted Excel", workbook(result, settings), "Flux analysis.xlsx",
                           "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", use_container_width=True)
with tabs[1]:
    st.subheader("Trace every movement")
    st.dataframe(styled(result.drop(columns=["commentary", "driver"])), hide_index=True, use_container_width=True)
with tabs[2]:
    st.subheader("Department comparison")
    st.caption("Revenue, expense and balance-sheet account types stay separate to avoid misleading net totals.")
    st.dataframe(styled(rollup(result, "department", settings)), hide_index=True, use_container_width=True)
with tabs[3]:
    st.subheader("Built for review")
    st.write("Variance = current − comparison. Percentage = variance ÷ absolute comparison. "
             "A zero comparison has no meaningful percentage; a nonzero movement passes the percentage gate. "
             "An unchanged balance is never material. Each comparison is tested separately; either comparison can flag a row.")
    st.write("Revenue increases and expense decreases are favorable. Balance-sheet accounts are movements only. "
             "The P&L result is the uploaded revenue less uploaded expenses; it is not assumed to be EBITDA.")
    st.caption("The workbook is an analysis snapshot with cached variance formulas. Rerun Flux after source changes.")
    if Path("samples/Synthetic industrial P&L.csv").exists():
        st.download_button("Download synthetic input", Path("samples/Synthetic industrial P&L.csv").read_bytes(),
                           "Synthetic industrial P&L.csv", "text/csv")
    st.divider()
    st.subheader("Optional AI executive draft")
    st.write("This sends up to 40 material rows (account labels and financial figures) to the configured provider. "
             "Driver notes and nonmaterial rows are excluded. Review provider terms before using confidential data.")
    consent = st.checkbox("I approve sending the material financial rows to the configured API for this draft.")
    if st.button("Generate optional AI draft", disabled=not consent):
        from flux.llm import draft_optional
        try:
            with st.spinner("Drafting from material movements…"):
                narrative = draft_optional(result)
            st.warning("Unverified AI draft. Reconcile against the deterministic account detail before use.")
            st.write(narrative)
            st.download_button("Download Excel with AI draft", workbook(result, settings, narrative), "Flux analysis.xlsx")
        except ValueError as exc:
            st.error(str(exc))
st.caption("FLUX COMMENTARY COPILOT · Brendan Connor · Synthetic portfolio demo · Review drafts before use")
