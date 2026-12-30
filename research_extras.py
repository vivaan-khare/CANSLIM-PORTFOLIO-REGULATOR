"""Add-on for app.py: cool theme, 3 financial statements (₹ crore + glossary), institutional ownership, news."""
import re
import time
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from io import StringIO

import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import plotly.io as pio
import requests
import streamlit as st

UA = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/124 Safari/537.36"}
CR = 1e7  # 1 crore = 10 million

# ============================== design ==============================
CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;600;800&display=swap');
html, body, [class*="css"] { font-family: 'Inter', sans-serif; }
.stApp { background: radial-gradient(1200px 600px at 10% -10%, #12302f 0%, transparent 60%),
                     radial-gradient(900px 500px at 100% 0%, #2a1a4a 0%, transparent 55%), #0b0f17; }
.hero { padding: 6px 0 14px 0; }
.hero h1 { font-weight: 800; font-size: 2.4rem; margin: 0; letter-spacing: -.5px; }
.hero h1 span { background: linear-gradient(90deg,#26a69a,#7c4dff,#ff6e9c); -webkit-background-clip: text;
                -webkit-text-fill-color: transparent; }
.hero p { color: #8b98a9; margin: 2px 0 0 0; }
[data-testid="stMetric"] { background: rgba(255,255,255,.04); border: 1px solid rgba(255,255,255,.08);
    border-radius: 16px; padding: 14px 16px; backdrop-filter: blur(8px); transition: .2s; }
[data-testid="stMetric"]:hover { transform: translateY(-2px); border-color: #26a69a; box-shadow: 0 6px 24px rgba(38,166,154,.18); }
button[data-baseweb="tab"] { border-radius: 999px; padding: 6px 18px; margin-right: 6px; background: rgba(255,255,255,.04); }
button[data-baseweb="tab"][aria-selected="true"] { background: linear-gradient(90deg,#26a69a,#7c4dff); color: #fff; }
[data-baseweb="tab-highlight"], [data-baseweb="tab-border"] { display: none; }
[data-testid="stDataFrame"] { border: 1px solid rgba(255,255,255,.08); border-radius: 14px; overflow: hidden; }
[data-testid="stExpander"] { border: 1px solid rgba(255,255,255,.08); border-radius: 14px; background: rgba(255,255,255,.02); }
.stButton > button { border-radius: 12px; border: 1px solid rgba(255,255,255,.12); transition: .2s; }
.stButton > button:hover { border-color: #26a69a; box-shadow: 0 0 0 3px rgba(38,166,154,.18); }
.stButton > button[kind="primary"] { background: linear-gradient(90deg,#26a69a,#7c4dff); border: 0; }
[data-testid="stSidebar"] { background: rgba(10,14,22,.85); border-right: 1px solid rgba(255,255,255,.06); }
.news { padding: 12px 14px; margin: 8px 0; border-radius: 14px; background: rgba(255,255,255,.04);
        border: 1px solid rgba(255,255,255,.07); transition: .2s; }
.news:hover { border-color: #7c4dff; transform: translateX(3px); }
.news a { color: #e6edf3; font-weight: 600; text-decoration: none; }
.news small { color: #8b98a9; }
.pill { display:inline-block; padding:3px 12px; border-radius:999px; font-weight:600; font-size:.85rem; }
</style>
"""


def setup():
    st.markdown(CSS, unsafe_allow_html=True)
    pio.templates["cool"] = go.layout.Template(layout=dict(
        colorway=["#26a69a", "#7c4dff", "#ff6e9c", "#ffb74d", "#64b5f6", "#a5d6a7"],
        paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)", font=dict(family="Inter")))


def hero():
    st.markdown('<div class="hero"><h1>📈 Nifty 500 <span>Research Terminal</span></h1>'
                '<p>CANSLIM · base patterns · relative strength · financials · ownership · news · portfolios</p></div>',
                unsafe_allow_html=True)


# ============================== glossary (what each line item means) ==============================
_G = {
 # ---- income statement
 "Total Revenue": "All sales of goods/services in the period - the top line.",
 "Operating Revenue": "Revenue from core business, excluding other income.",
 "Cost Of Revenue": "Direct cost of making/selling what was sold (materials, direct labour).",
 "Reconciled Cost Of Revenue": "Cost of revenue after standard adjustments for comparability.",
 "Gross Profit": "Revenue minus cost of revenue; money left to cover overheads.",
 "Operating Expense": "Running costs outside production: selling, admin, R&D.",
 "Total Expenses": "All costs charged in the period, operating and non-operating.",
 "Selling General And Administration": "Marketing, sales, salaries and head-office overheads.",
 "Selling And Marketing Expense": "Advertising, distribution and sales-team costs.",
 "General And Administrative Expense": "Overheads: management, legal, rent, accounting.",
 "Salaries And Wages": "Employee pay included in expenses.",
 "Other Gand A": "Other general and administrative costs.",
 "Research And Development": "Spend on developing new products/processes.",
 "Depreciation And Amortization In Income Statement": "Non-cash charge spreading cost of assets over their life.",
 "Depreciation Amortization Depletion Income Statement": "Non-cash charge spreading cost of assets over their life.",
 "Reconciled Depreciation": "Total depreciation and amortisation after adjustments.",
 "Other Operating Expenses": "Operating costs not classified elsewhere.",
 "Operating Income": "Profit from the core business before interest and tax (EBIT-like).",
 "Total Operating Income As Reported": "Operating profit exactly as the company reported it.",
 "Net Non Operating Interest Income Expense": "Interest earned minus interest paid.",
 "Interest Income Non Operating": "Interest earned on cash and investments.",
 "Interest Expense Non Operating": "Interest paid on borrowings.",
 "Interest Income": "Interest earned on cash and investments.",
 "Interest Expense": "Interest paid on borrowings - a debt-burden gauge.",
 "Net Interest Income": "Interest income minus interest expense.",
 "Other Income Expense": "One-offs and non-core gains/losses.",
 "Other Non Operating Income Expenses": "Non-core income or costs (e.g. asset sales, FX).",
 "Special Income Charges": "Unusual one-time gains or charges.",
 "Write Off": "Asset value written down to zero or reduced as a loss.",
 "Gain On Sale Of Security": "Profit from selling investments.",
 "Gain On Sale Of Business": "Profit from selling a business unit.",
 "Pretax Income": "Profit before income tax.",
 "Tax Provision": "Income tax charged for the period.",
 "Tax Rate For Calcs": "Effective tax rate used in calculations.",
 "Tax Effect Of Unusual Items": "Tax impact of one-off items.",
 "Net Income": "Final profit after all expenses and tax - the bottom line.",
 "Net Income Common Stockholders": "Profit attributable to ordinary shareholders.",
 "Net Income Including Noncontrolling Interests": "Profit before splitting with minority shareholders of subsidiaries.",
 "Net Income From Continuing Operation Net Minority Interest": "Profit from ongoing businesses, after minorities.",
 "Net Income Continuous Operations": "Profit from ongoing businesses.",
 "Minority Interests": "Share of subsidiary profit belonging to outside shareholders.",
 "Diluted NI Availto Com Stockholders": "Profit to ordinary holders assuming all convertibles are exercised.",
 "Basic EPS": "Net profit per share (₹), using current shares.",
 "Diluted EPS": "Net profit per share (₹) if all options/convertibles were exercised.",
 "Basic Average Shares": "Average number of shares outstanding.",
 "Diluted Average Shares": "Average shares including potential dilution.",
 "EBIT": "Earnings before interest and tax - operating profit.",
 "EBITDA": "EBIT plus depreciation and amortisation - proxy for operating cash profit.",
 "Normalized EBITDA": "EBITDA excluding unusual items.",
 "Normalized Income": "Net income excluding unusual items.",
 "Total Unusual Items": "Sum of one-off gains/losses.",
 "Total Unusual Items Excluding Goodwill": "One-offs excluding goodwill impairments.",
 "Rent Expense Supplemental": "Rent paid, shown as supplementary data.",
 # ---- balance sheet
 "Total Assets": "Everything the company owns or is owed.",
 "Current Assets": "Assets convertible to cash within a year.",
 "Cash Cash Equivalents And Short Term Investments": "Cash plus very liquid short-term holdings.",
 "Cash And Cash Equivalents": "Cash in hand/bank and near-cash instruments.",
 "Cash Financial": "Cash held in the bank.",
 "Cash Equivalents": "Highly liquid investments maturing within 3 months.",
 "Other Short Term Investments": "Short-term investments such as liquid funds.",
 "Receivables": "Money customers owe the company.",
 "Accounts Receivable": "Credit sales not yet collected.",
 "Gross Accounts Receivable": "Receivables before bad-debt allowance.",
 "Allowance For Doubtful Accounts Receivable": "Provision for receivables unlikely to be paid.",
 "Other Receivables": "Non-trade amounts owed to the company.",
 "Inventory": "Raw materials, work-in-progress and finished goods held for sale.",
 "Raw Materials": "Inputs waiting to enter production.",
 "Work In Process": "Partly made goods.",
 "Finished Goods": "Completed goods ready to sell.",
 "Prepaid Assets": "Expenses paid in advance (insurance, rent).",
 "Other Current Assets": "Other assets due within a year.",
 "Total Non Current Assets": "Long-term assets (plant, investments, intangibles).",
 "Net PPE": "Property, plant and equipment after depreciation.",
 "Gross PPE": "Property, plant and equipment at original cost.",
 "Properties": "Land and buildings owned.",
 "Land And Improvements": "Land and improvements on it.",
 "Buildings And Improvements": "Buildings, factories and their upgrades.",
 "Machinery Furniture Equipment": "Plant, machinery, furniture and fixtures.",
 "Other Properties": "Other fixed assets.",
 "Construction In Progress": "Assets being built, not yet in use.",
 "Leases": "Right-of-use assets under leases.",
 "Accumulated Depreciation": "Total depreciation charged so far on assets.",
 "Goodwill And Other Intangible Assets": "Acquisition premium plus patents, brands, software.",
 "Goodwill": "Premium paid over fair value when acquiring a business.",
 "Other Intangible Assets": "Brands, licences, software, patents.",
 "Investments And Advances": "Long-term investments and loans given.",
 "Long Term Equity Investment": "Stakes held in other companies.",
 "Investmentin Financial Assets": "Investments in bonds, funds and shares.",
 "Available For Sale Securities": "Securities that may be sold before maturity.",
 "Held To Maturity Securities": "Securities the company intends to hold until maturity.",
 "Non Current Deferred Assets": "Long-term tax or expense benefits to be realised later.",
 "Non Current Deferred Taxes Assets": "Future tax savings from timing differences.",
 "Other Non Current Assets": "Other long-term assets.",
 "Total Liabilities Net Minority Interest": "Everything the company owes.",
 "Current Liabilities": "Obligations due within a year.",
 "Payables And Accrued Expenses": "Bills owed to suppliers plus accrued costs.",
 "Payables": "Amounts owed to suppliers and others.",
 "Accounts Payable": "Unpaid supplier bills.",
 "Total Tax Payable": "Taxes owed but not yet paid.",
 "Income Tax Payable": "Income tax owed.",
 "Interest Payable": "Interest accrued but unpaid.",
 "Dividends Payable": "Declared dividends not yet paid.",
 "Current Accrued Expenses": "Costs incurred but not yet billed/paid.",
 "Current Debt And Capital Lease Obligation": "Debt and lease payments due within a year.",
 "Current Debt": "Borrowings due within a year.",
 "Other Current Borrowings": "Other short-term loans.",
 "Commercial Paper": "Short-term unsecured borrowing.",
 "Current Capital Lease Obligation": "Lease payments due within a year.",
 "Pensionand Other Post Retirement Benefit Plans Current": "Employee retirement obligations due soon.",
 "Current Provisions": "Amounts set aside for expected near-term costs.",
 "Other Current Liabilities": "Other obligations due within a year.",
 "Current Deferred Liabilities": "Cash received for services not yet delivered.",
 "Current Deferred Revenue": "Customer advances to be earned within a year.",
 "Total Non Current Liabilities Net Minority Interest": "Obligations due after a year.",
 "Long Term Debt And Capital Lease Obligation": "Long-term borrowings plus lease obligations.",
 "Long Term Debt": "Borrowings due after a year.",
 "Long Term Capital Lease Obligation": "Lease obligations due after a year.",
 "Non Current Deferred Liabilities": "Long-term deferred taxes/revenue owed.",
 "Non Current Deferred Taxes Liabilities": "Tax to be paid in future from timing differences.",
 "Non Current Deferred Revenue": "Customer advances earned after a year.",
 "Long Term Provisions": "Amounts set aside for long-term costs.",
 "Employee Benefits": "Obligations to employees (gratuity, leave, pension).",
 "Other Non Current Liabilities": "Other long-term obligations.",
 "Total Equity Gross Minority Interest": "Shareholders' equity plus minority interests.",
 "Stockholders Equity": "Owners' stake: assets minus liabilities (book value).",
 "Common Stock Equity": "Equity attributable to ordinary shareholders.",
 "Capital Stock": "Value of shares issued.",
 "Common Stock": "Face value of ordinary shares issued.",
 "Preferred Stock": "Value of preference shares issued.",
 "Additional Paid In Capital": "Money raised above face value of shares.",
 "Retained Earnings": "Cumulative profits kept in the business.",
 "Other Equity Adjustments": "Miscellaneous equity items.",
 "Gains Losses Not Affecting Retained Earnings": "Unrealised gains/losses (FX, investments) held in reserves.",
 "Minority Interest": "Part of subsidiaries owned by outside shareholders.",
 "Total Capitalization": "Long-term debt plus equity - capital funding the business.",
 "Net Tangible Assets": "Assets minus liabilities minus intangibles.",
 "Tangible Book Value": "Equity excluding goodwill and intangibles.",
 "Invested Capital": "Debt plus equity put into the business.",
 "Working Capital": "Current assets minus current liabilities - short-term liquidity.",
 "Total Debt": "All borrowings plus lease obligations.",
 "Net Debt": "Total debt minus cash; negative means net cash.",
 "Capital Lease Obligations": "Lease commitments treated as debt.",
 "Share Issued": "Total shares issued.",
 "Ordinary Shares Number": "Ordinary shares outstanding.",
 "Treasury Shares Number": "Shares bought back and held by the company.",
 "Total Non Current Liabilities": "Obligations due after a year.",
 "Total Liabilities": "Everything the company owes.",
 # ---- cash flow
 "Operating Cash Flow": "Cash generated by day-to-day business.",
 "Cash Flow From Continuing Operating Activities": "Operating cash from ongoing businesses.",
 "Net Income From Continuing Operations": "Starting profit for the cash flow calculation.",
 "Depreciation And Amortization": "Non-cash charge added back to profit.",
 "Depreciation Amortization Depletion": "Non-cash charge added back to profit.",
 "Deferred Tax": "Tax expensed but not yet paid in cash.",
 "Deferred Income Tax": "Tax expensed but not yet paid in cash.",
 "Stock Based Compensation": "Employee share awards - a non-cash cost.",
 "Asset Impairment Charge": "Non-cash write-down of an asset's value.",
 "Provision And Write Off Of Assets": "Non-cash provisions and write-offs added back.",
 "Operating Gains Losses": "Non-cash gains/losses removed from profit.",
 "Gain Loss On Sale Of Business": "Profit/loss on business sale, removed from operating cash.",
 "Gain Loss On Sale Of PPE": "Profit/loss on asset sale, removed from operating cash.",
 "Unrealized Gain Loss On Investment Securities": "Paper gains/losses removed from cash flow.",
 "Change In Working Capital": "Cash tied up (negative) or freed (positive) by day-to-day items.",
 "Change In Receivables": "Negative = customers paying slower (cash absorbed).",
 "Changes In Account Receivables": "Negative = customers paying slower (cash absorbed).",
 "Change In Inventory": "Negative = inventory building up (cash absorbed).",
 "Change In Payable": "Positive = delaying supplier payments (cash retained).",
 "Change In Account Payable": "Positive = delaying supplier payments (cash retained).",
 "Change In Payables And Accrued Expense": "Positive = more unpaid bills, preserving cash.",
 "Change In Prepaid Assets": "Cash effect of change in prepayments.",
 "Change In Other Working Capital": "Cash effect of other working-capital items.",
 "Change In Other Current Assets": "Cash effect of change in other current assets.",
 "Change In Other Current Liabilities": "Cash effect of change in other current liabilities.",
 "Other Non Cash Items": "Other non-cash adjustments to profit.",
 "Investing Cash Flow": "Cash spent on / received from long-term assets and investments.",
 "Cash Flow From Continuing Investing Activities": "Investing cash from ongoing businesses.",
 "Capital Expenditure": "Money spent on plants, machinery and other fixed assets (capex).",
 "Purchase Of PPE": "Spending on property, plant and equipment.",
 "Sale Of PPE": "Cash from selling fixed assets.",
 "Purchase Of Investment": "Cash spent buying investments.",
 "Sale Of Investment": "Cash from selling investments.",
 "Net Investment Purchase And Sale": "Investments bought minus sold.",
 "Net PPE Purchase And Sale": "Fixed assets bought minus sold.",
 "Purchase Of Business": "Cash spent on acquisitions.",
 "Sale Of Business": "Cash from selling a business.",
 "Net Business Purchase And Sale": "Acquisitions minus disposals.",
 "Purchase Of Intangibles": "Spending on software, licences, patents.",
 "Net Intangibles Purchase And Sale": "Intangibles bought minus sold.",
 "Interest Received CFI": "Interest income received in cash.",
 "Dividends Received CFI": "Dividends received from investments.",
 "Net Other Investing Changes": "Other investing cash movements.",
 "Financing Cash Flow": "Cash raised from / paid to lenders and shareholders.",
 "Cash Flow From Continuing Financing Activities": "Financing cash from ongoing businesses.",
 "Issuance Of Debt": "New borrowings raised.",
 "Long Term Debt Issuance": "New long-term loans raised.",
 "Short Term Debt Issuance": "New short-term loans raised.",
 "Repayment Of Debt": "Loans repaid.",
 "Long Term Debt Payments": "Long-term loans repaid.",
 "Short Term Debt Payments": "Short-term loans repaid.",
 "Net Issuance Payments Of Debt": "Debt raised minus debt repaid.",
 "Net Long Term Debt Issuance": "Long-term debt raised minus repaid.",
 "Net Short Term Debt Issuance": "Short-term debt raised minus repaid.",
 "Common Stock Issuance": "Cash from issuing new shares.",
 "Issuance Of Capital Stock": "Cash from issuing new shares.",
 "Common Stock Payments": "Cash spent on buybacks.",
 "Repurchase Of Capital Stock": "Cash spent buying back shares.",
 "Net Common Stock Issuance": "Shares issued minus bought back.",
 "Net Issuance Payments Of Common Stock": "Shares issued minus bought back.",
 "Cash Dividends Paid": "Dividends paid to shareholders.",
 "Common Stock Dividend Paid": "Dividends paid to ordinary shareholders.",
 "Interest Paid CFF": "Interest paid on borrowings.",
 "Interest Paid Supplemental Data": "Interest actually paid in cash.",
 "Income Tax Paid Supplemental Data": "Income tax actually paid in cash.",
 "Net Other Financing Charges": "Other financing cash movements.",
 "Proceeds From Stock Option Exercised": "Cash received when employees exercise options.",
 "Effect Of Exchange Rate Changes": "Cash impact of currency moves.",
 "Changes In Cash": "Net increase/decrease in cash over the period.",
 "Beginning Cash Position": "Cash at start of period.",
 "End Cash Position": "Cash at end of period.",
 "Free Cash Flow": "Operating cash flow minus capex - cash truly available to owners.",
}
GLOSS = {re.sub(r"[^a-z]", "", k.lower()): v for k, v in _G.items()}
PER_SHARE = re.compile(r"EPS|Shares|Share Issued|Rate|Ratio", re.I)


def explain(name):
    v = GLOSS.get(re.sub(r"[^a-z]", "", name.lower()))
    if v:
        return v
    if name.lower().startswith("change"):
        return "Cash effect of change in this item (negative = cash absorbed)."
    if name.lower().startswith("net "):
        return "Net figure: inflows minus outflows for this item."
    if name.lower().startswith("total "):
        return "Sum of the items beneath it."
    return "Sub-item reported by the company; details are in the annual report notes."


# ============================== financial statements ==============================
def to_ticker(sym):
    s = str(sym).strip().upper()
    return s if s.endswith((".NS", ".BO")) or s.startswith("^") else s + ".NS"


@st.cache_data(ttl=6 * 3600, show_spinner=False)
def get_statements(tk, quarterly):
    import yfinance as yf
    t = yf.Ticker(tk)
    if quarterly:
        d = {"Income Statement": t.quarterly_income_stmt, "Balance Sheet": t.quarterly_balance_sheet,
             "Cash Flow": t.quarterly_cashflow}
    else:
        d = {"Income Statement": t.income_stmt, "Balance Sheet": t.balance_sheet, "Cash Flow": t.cashflow}
    return {k: v for k, v in d.items() if v is not None and not v.empty}


def to_crore(df):
    """Rows -> ₹ crore (EPS / share counts / ratios left as reported). Newest period first."""
    out = df.copy().dropna(how="all")
    out = out.apply(pd.to_numeric, errors="coerce")
    scale = pd.Series([1.0 if PER_SHARE.search(str(i)) else 1 / CR for i in out.index], index=out.index)
    out = out.mul(scale, axis=0).round(2)
    out.columns = [pd.Timestamp(c).strftime("%b %Y") for c in out.columns]
    out.insert(0, "Unit", ["as reported" if PER_SHARE.search(str(i)) else "₹ cr" for i in out.index])
    out.index = [re.sub(r"(?<=[a-z])(?=[A-Z])", " ", str(i)) for i in out.index]   # CamelCase -> words
    return out


def row(df, *names):
    for n in names:
        if n in df.index:
            return df.loc[n].dropna()
    return None


def financials_view(tk):
    q = st.radio("Period", ["Annual", "Quarterly"], horizontal=True, key="fin_period") == "Quarterly"
    with st.spinner("Fetching statements..."):
        try:
            data = get_statements(tk, q)
        except Exception as ex:
            st.error(f"Yahoo returned no statements: {ex}")
            return
    if not data:
        st.warning("No statements available for this symbol.")
        return
    kind = st.segmented_control("Statement", list(data), default=list(data)[0], key="fin_kind") or list(data)[0]
    raw = data[kind]
    tbl = to_crore(raw)
    # headline metrics from the income statement / cash flow
    inc = data.get("Income Statement")
    if inc is not None:
        rev, op, ni = (row(inc, "Total Revenue"), row(inc, "Operating Income"), row(inc, "Net Income"))
        k = st.columns(4)
        if rev is not None and len(rev) > 1:
            k[0].metric("Revenue (₹ cr)", f"{rev.iloc[0] / CR:,.0f}", f"{(rev.iloc[0] / rev.iloc[1] - 1) * 100:+.1f}% vs prior")
        if rev is not None and op is not None:
            k[1].metric("Operating margin", f"{op.iloc[0] / rev.iloc[0] * 100:.1f}%")
        if rev is not None and ni is not None:
            k[2].metric("Net margin", f"{ni.iloc[0] / rev.iloc[0] * 100:.1f}%")
        cf = data.get("Cash Flow")
        fcf = row(cf, "Free Cash Flow") if cf is not None else None
        if fcf is not None:
            k[3].metric("Free cash flow (₹ cr)", f"{fcf.iloc[0] / CR:,.0f}")
    tbl.insert(len(tbl.columns), "What it means", [explain(i) for i in tbl.index])
    st.dataframe(tbl, width="stretch", height=min(760, 38 * len(tbl) + 40),
                 column_config={"What it means": st.column_config.TextColumn(width="large")})
    if inc is not None and rev is not None:
        d = pd.DataFrame({"Revenue": rev / CR, "Net income": (ni if ni is not None else rev * np.nan) / CR}).dropna(how="all")
        d.index = [pd.Timestamp(i).strftime("%b %Y") for i in d.index]
        fig = px.bar(d.iloc[::-1], barmode="group", template="plotly_dark+cool", title="Revenue vs net income (₹ crore)")
        fig.update_layout(height=340, margin=dict(l=10, r=10, t=50, b=10), legend_title="")
        st.plotly_chart(fig, width="stretch")
    st.caption("₹ crore = 10 million rupees. Source: Yahoo Finance (as reported by the company); newest period first.")


# ============================== institutional ownership ==============================
@st.cache_data(ttl=6 * 3600, show_spinner=False)
def shareholding(symbol):
    """Quarterly shareholding pattern (Promoters / FIIs / DIIs / Govt / Public) from screener.in."""
    sym = symbol.replace(".NS", "").replace(".BO", "")
    html = ""
    for path in (f"{sym}/consolidated/", f"{sym}/"):
        r = requests.get(f"https://www.screener.in/company/{path}", headers=UA, timeout=20)
        if r.status_code == 200 and "quarterly-shp" in r.text:
            html = r.text
            break
    m = re.search(r'id="quarterly-shp".*?(<table.*?</table>)', html, re.S)
    if not m:
        return None
    df = pd.read_html(StringIO(m.group(1)))[0]
    df = df.rename(columns={df.columns[0]: "holder"})
    df["holder"] = df["holder"].astype(str).str.replace(r"[\s\xa0+]+$", "", regex=True)
    df = df.set_index("holder")
    pct = df.loc[[i for i in df.index if "shareholders" not in i.lower()]]
    pct = pct.apply(lambda c: pd.to_numeric(c.astype(str).str.replace("%", "").str.replace(",", ""), errors="coerce"))
    return pct.dropna(how="all", axis=1)


def inst_summary(pct):
    """FII+DII % trend and an accumulation / distribution verdict."""
    if pct is None or "FIIs" not in pct.index or "DIIs" not in pct.index:
        return None
    inst = (pct.loc["FIIs"] + pct.loc["DIIs"]).dropna()
    if len(inst) < 2:
        return None
    d = inst.diff().dropna()
    streak = 0
    for v in d.iloc[::-1]:
        if v > 0.05:
            streak += 1
        else:
            break
    dstreak = 0
    for v in d.iloc[::-1]:
        if v < -0.05:
            dstreak += 1
        else:
            break
    if streak >= 2:
        verdict, col = f"Accumulating ({streak} quarters of rising institutional holding)", "#26a69a"
    elif dstreak >= 2:
        verdict, col = f"Distributing ({dstreak} quarters of falling institutional holding)", "#ef5350"
    elif d.iloc[-1] > 0.05:
        verdict, col = "Buying last quarter", "#26a69a"
    elif d.iloc[-1] < -0.05:
        verdict, col = "Selling last quarter", "#ef5350"
    else:
        verdict, col = "Stable", "#ffb74d"
    return dict(inst=float(inst.iloc[-1]), qoq=float(d.iloc[-1]), fii=float(pct.loc["FIIs"].dropna().iloc[-1]),
                dii=float(pct.loc["DIIs"].dropna().iloc[-1]), verdict=verdict, color=col, series=inst)


def enrich_inst(fund, ticker):
    """Used by the app's 'Fetch C/A/I' button: replace Yahoo's patchy 'inst' with FII+DII % (fraction)."""
    try:
        s = inst_summary(shareholding(ticker))
        if s:
            fund["inst"] = s["inst"] / 100
            fund["inst_trend"] = s["verdict"]
        time.sleep(0.4)
    except Exception:
        pass
    return fund


def ownership_view(tk):
    try:
        pct = shareholding(tk)
    except Exception as ex:
        pct = None
        st.warning(f"screener.in lookup failed ({ex}).")
    s = inst_summary(pct)
    if pct is None or s is None:
        st.info("No FII/DII shareholding table found on screener.in for this symbol.")
    else:
        k = st.columns(4)
        k[0].metric("Institutions (FII + DII)", f"{s['inst']:.2f}%", f"{s['qoq']:+.2f} pts QoQ")
        k[1].metric("FIIs", f"{s['fii']:.2f}%")
        k[2].metric("DIIs", f"{s['dii']:.2f}%")
        k[3].metric("Promoters", f"{pct.loc['Promoters'].dropna().iloc[-1]:.2f}%" if "Promoters" in pct.index else "n/a")
        st.markdown(f'<span class="pill" style="background:{s["color"]}22;color:{s["color"]};border:1px solid {s["color"]}">'
                    f'{s["verdict"]}</span>', unsafe_allow_html=True)
        long = pct.T.reset_index(names="Quarter").melt("Quarter", var_name="Holder", value_name="%")
        c1, c2 = st.columns(2)
        f1 = px.bar(long, x="Quarter", y="%", color="Holder", template="plotly_dark+cool", title="Shareholding pattern (%)")
        f2 = px.line(long[long["Holder"].isin(["FIIs", "DIIs"])], x="Quarter", y="%", color="Holder", markers=True,
                     template="plotly_dark+cool", title="FII vs DII holding (%)")
        for f in (f1, f2):
            f.update_layout(height=340, margin=dict(l=10, r=10, t=50, b=10))
        c1.plotly_chart(f1, width="stretch")
        c2.plotly_chart(f2, width="stretch")
        st.caption("Source: screener.in quarterly shareholding (from BSE/NSE filings). FIIs = foreign institutions, "
                   "DIIs = domestic mutual funds, insurers and banks. Rising FII+DII over 2+ quarters is the 'I' in CANSLIM.")
    with st.expander("Yahoo Finance institutional holders (often empty for Indian stocks)"):
        try:
            import yfinance as yf
            t = yf.Ticker(tk)
            mh, ih = t.major_holders, t.institutional_holders
            if mh is not None and not mh.empty:
                st.dataframe(mh, width="stretch")
            if ih is not None and not ih.empty:
                st.dataframe(ih, width="stretch", hide_index=True)
            if (mh is None or mh.empty) and (ih is None or ih.empty):
                st.write("Nothing returned.")
        except Exception as ex:
            st.write(f"Unavailable: {ex}")


# ============================== news search ==============================
@st.cache_data(ttl=600, show_spinner=False)
def google_news(q, days, n=30):
    """Google News RSS - free, no API key."""
    r = requests.get("https://news.google.com/rss/search", headers=UA, timeout=15,
                     params={"q": f"{q} when:{days}d", "hl": "en-IN", "gl": "IN", "ceid": "IN:en"})
    r.raise_for_status()
    return parse_news(r.content, n)


def parse_news(xml_bytes, n=30):
    out = []
    for it in ET.fromstring(xml_bytes).iter("item"):
        src = it.findtext("source") or ""
        title = (it.findtext("title") or "").rsplit(" - ", 1)[0]
        try:
            ts = parsedate_to_datetime(it.findtext("pubDate"))
        except Exception:
            ts = None
        out.append(dict(title=title, link=it.findtext("link"), source=src, ts=ts))
    out.sort(key=lambda x: x["ts"] or datetime.min.replace(tzinfo=timezone.utc), reverse=True)
    return out[:n]


def ago(ts):
    if not ts:
        return ""
    s = (datetime.now(timezone.utc) - ts).total_seconds()
    return f"{int(s // 60)}m ago" if s < 3600 else f"{int(s // 3600)}h ago" if s < 86400 else f"{int(s // 86400)}d ago"


def news_view(default_q):
    c1, c2, c3 = st.columns([4, 1, 1])
    q = c1.text_input("Search news", value=default_q, placeholder="e.g. Acutaas Chemicals results, RBI policy, cement prices",
                      key="news_q")
    days = c2.selectbox("Last", [1, 3, 7, 30], index=2, format_func=lambda d: f"{d} day{'s' if d > 1 else ''}", key="news_d")
    nse = c3.checkbox("+ 'NSE stock'", value=bool(default_q), key="news_nse")
    if not q.strip():
        st.info("Type a company, sector or topic.")
        return
    try:
        items = google_news(q + (" NSE stock" if nse else ""), days)
    except Exception as ex:
        st.error(f"News fetch failed: {ex}")
        return
    if not items:
        st.info("No articles found - widen the time window.")
    for i in items:
        st.markdown(f'<div class="news"><a href="{i["link"]}" target="_blank">{i["title"]}</a><br>'
                    f'<small>{i["source"]} · {ago(i["ts"])}</small></div>', unsafe_allow_html=True)


# ============================== tab entry point ==============================
def research_tab(selected=None):
    default = (selected or "").replace(".NS", "")
    sym = st.text_input("Company symbol (NSE)", value=default, placeholder="e.g. ACUTAAS, TCS, HAL", key="res_sym").strip()
    if not sym:
        st.info("Enter an NSE symbol - or select a stock in the Screener tab first.")
        return
    tk = to_ticker(sym)
    from terminal_extras import chart_pro, get_ohlc
    with st.expander(f"📈 {sym.upper()} price chart", expanded=True):
        chart_pro(get_ohlc(tk), sym.upper(), key="res_chart")
    a, b, c = st.tabs(["📑 Financial statements", "🏦 Institutional ownership", "📰 News"])
    with a:
        financials_view(tk)
    with b:
        ownership_view(tk)
    with c:
        news_view(sym)
