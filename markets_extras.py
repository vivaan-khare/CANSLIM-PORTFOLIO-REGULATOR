"""Commodities, mutual funds and bonds for the dashboard."""
from datetime import date, datetime

import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import requests
import streamlit as st

from terminal_extras import TERMS, chart_pro, get_ohlc, hdr

TERMS.update({
 "Commodity futures": "Global benchmark futures from Yahoo (COMEX/NYMEX/ICE) in US dollars. MCX prices differ slightly (rupee, duty, taxes).",
 "NAV": "Net asset value: price of one mutual fund unit, published daily after market close.",
 "CAGR": "Compounded annual growth rate: the steady yearly return that would produce the same total gain.",
 "XIRR": "Annualised return for investments made on different dates, such as monthly SIPs.",
 "Volatility (annualised)": "Standard deviation of daily returns scaled to a year. Higher = bumpier ride.",
 "Max drawdown": "Worst peak-to-trough fall in the period: what holding through the bad patch would have cost.",
 "Sharpe ratio": "Excess return over a 6.5% risk-free rate divided by volatility. Higher = better return per unit of risk.",
 "SIP": "Systematic investment plan: fixed amount invested every month regardless of market level.",
 "Yield curve": "Yields across maturities. Normally upward sloping; inverted (short > long) has historically preceded slowdowns.",
 "YTM": "Yield to maturity: annual return if you buy at the current price and hold to maturity.",
 "Macaulay duration": "Weighted average time (years) to receive the bond's cash flows.",
 "Modified duration": "Approx. % price change for a 1% change in yield. 5 = about 5% price move per 1% yield move.",
 "Convexity": "Curvature correction to duration: gains from falling yields exceed losses from rising yields.",
 "Current yield": "Annual coupon divided by current price.",
})
UA = {"User-Agent": "Mozilla/5.0"}

# ============================== commodities ==============================
COMM = {"Gold": "GC=F", "Silver": "SI=F", "Platinum": "PL=F", "Palladium": "PA=F", "Copper": "HG=F", "Aluminium": "ALI=F",
        "Crude Oil (WTI)": "CL=F", "Brent Crude": "BZ=F", "Natural Gas": "NG=F", "Heating Oil": "HO=F", "Gasoline (RBOB)": "RB=F",
        "Wheat": "ZW=F", "Corn": "ZC=F", "Soybeans": "ZS=F", "Soybean Oil": "ZL=F", "Cotton": "CT=F", "Sugar": "SB=F", "Coffee": "KC=F",
        "Cocoa": "CC=F", "Orange Juice": "OJ=F", "Live Cattle": "LE=F", "Lean Hogs": "HE=F"}
CAT = {**{k: "Metals" for k in ("Gold", "Silver", "Platinum", "Palladium", "Copper", "Aluminium")},
       **{k: "Energy" for k in ("Crude Oil (WTI)", "Brent Crude", "Natural Gas", "Heating Oil", "Gasoline (RBOB)")}}
PROXIES = {"GOLDBEES (India gold ETF)": "GOLDBEES.NS", "SILVERBEES (India silver ETF)": "SILVERBEES.NS",
           "LIQUIDBEES (India liquid ETF)": "LIQUIDBEES.NS", "TLT (US 20Y+ bonds)": "TLT", "IEF (US 7-10Y bonds)": "IEF",
           "SHY (US 1-3Y bonds)": "SHY"}


@st.cache_data(ttl=300, show_spinner=False)
def closes(tks, period="2y"):
    import yfinance as yf
    c = yf.download(list(tks), period=period, auto_adjust=True, progress=False)["Close"]
    return (c.to_frame(tks[0]) if isinstance(c, pd.Series) else c).ffill()


def ret_table(c, names):
    rows = []
    for nm, t in names.items():
        if t not in c or c[t].dropna().size < 30:
            continue
        s = c[t].dropna()
        r = lambda n: (s.iloc[-1] / s.iloc[-1 - n] - 1) * 100 if len(s) > n else np.nan
        hi, lo = s.iloc[-252:].max(), s.iloc[-252:].min()
        rows.append({"Name": nm, "Price": s.iloc[-1], "1D %": r(1), "1W %": r(5), "1M %": r(21), "3M %": r(63), "6M %": r(126),
                     "1Y %": r(252), "52w range %": (s.iloc[-1] - lo) / (hi - lo) * 100 if hi > lo else np.nan, "ticker": t})
    return pd.DataFrame(rows)


def pct_cfg(cols):
    return {c: st.column_config.NumberColumn(format="%+.1f") for c in cols} | {
        "Price": st.column_config.NumberColumn(format="%.2f"),
        "52w range %": st.column_config.ProgressColumn(min_value=0, max_value=100, format="%.0f%%",
                                                       help="0% = at 52-week low, 100% = at 52-week high")}


def commodities_view():
    hdr("Commodities", "Commodity futures")
    cat = st.radio("Category", ["All", "Energy", "Metals", "Agriculture"], horizontal=True, key="cm_cat")
    names = {k: v for k, v in COMM.items() if cat == "All" or CAT.get(k, "Agriculture") == cat}
    c = closes(tuple(COMM.values()) + ("INR=X",))
    df = ret_table(c, names)
    if df.empty:
        st.warning("No commodity data returned.")
        return
    cols = ["1D %", "1W %", "1M %", "3M %", "6M %", "1Y %"]
    st.dataframe(df.drop(columns="ticker"), hide_index=True, width="stretch", column_config=pct_cfg(cols))
    if "INR=X" in c and "GC=F" in c and "SI=F" in c:
        fx = c["INR=X"].dropna().iloc[-1]
        k = st.columns(3)
        k[0].metric("USD/INR", f"{fx:.2f}")
        k[1].metric("Gold ≈ ₹ per 10 g", f"{c['GC=F'].dropna().iloc[-1] / 31.1035 * 10 * fx:,.0f}",
                    help="International price × USD/INR. Excludes import duty and 3% GST, so Indian retail prices are higher.")
        k[2].metric("Silver ≈ ₹ per kg", f"{c['SI=F'].dropna().iloc[-1] / 31.1035 * 1000 * fx:,.0f}",
                    help="International price × USD/INR. Excludes import duty and GST.")
    pick = st.selectbox("Chart", list(names), key="cm_pick")
    chart_pro(get_ohlc(COMM[pick]), f"{pick} (USD)", key=f"cm_chart_{pick}")
    sel = st.multiselect("Compare (rebased to 100)", list(COMM), default=["Gold", "Silver", "Crude Oil (WTI)"], key="cm_cmp")
    if sel:
        n = pd.DataFrame({k: c[COMM[k]].dropna() for k in sel}).dropna()
        n = n / n.iloc[0] * 100
        g = px.line(n, template="plotly_dark+cool")
        g.update_layout(height=340, title="Relative performance (2Y)", margin=dict(l=10, r=10, t=50, b=10), legend_title="")
        st.plotly_chart(g, width="stretch")
    st.markdown("**India-listed proxies & bond ETFs**")
    p = ret_table(closes(tuple(PROXIES.values())), PROXIES)
    if not p.empty:
        st.dataframe(p.drop(columns="ticker"), hide_index=True, width="stretch", column_config=pct_cfg(cols))
    st.caption("Source: Yahoo Finance (benchmark futures, USD). MCX prices differ (rupee, duty, taxes). Gold/silver ₹ figures are indicative.")


# ============================== mutual funds (mfapi.in) ==============================
@st.cache_data(ttl=3600, show_spinner=False)
def mf_search(q):
    r = requests.get("https://api.mfapi.in/mf/search", params={"q": q}, headers=UA, timeout=20)
    r.raise_for_status()
    return r.json()


@st.cache_data(ttl=3600, show_spinner=False)
def mf_nav(code):
    r = requests.get(f"https://api.mfapi.in/mf/{code}", headers=UA, timeout=30)
    r.raise_for_status()
    return parse_nav(r.json())


def parse_nav(js):
    df = pd.DataFrame(js["data"])
    s = pd.Series(pd.to_numeric(df["nav"], errors="coerce").values, index=pd.to_datetime(df["date"], format="%d-%m-%Y")).dropna()
    return js.get("meta", {}), s.sort_index()


def fund_stats(s, rf=0.065):
    r = s.pct_change().dropna()
    cagr = lambda y: ((s.iloc[-1] / s.iloc[-1 - int(y * 252)]) ** (1 / y) - 1) * 100 if len(s) > int(y * 252) else np.nan
    ab = lambda n: (s.iloc[-1] / s.iloc[-1 - n] - 1) * 100 if len(s) > n else np.nan
    vol = r.iloc[-756:].std() * np.sqrt(252)
    n = min(756, len(s) - 1)
    ann = (s.iloc[-1] / s.iloc[-1 - n]) ** (252 / n) - 1
    dd = (s / s.cummax() - 1).min() * 100
    return {"NAV": s.iloc[-1], "1M %": ab(21), "6M %": ab(126), "1Y %": ab(252), "3Y CAGR %": cagr(3), "5Y CAGR %": cagr(5),
            "Volatility %": vol * 100, "Max drawdown %": dd, "Sharpe": (ann - rf) / vol if vol else np.nan}


def xirr(cfs):
    t0 = cfs[0][0]
    f = lambda r: sum(a / (1 + r) ** ((d - t0).days / 365) for d, a in cfs)
    lo, hi = -0.99, 10.0
    if f(lo) * f(hi) > 0:
        return np.nan
    for _ in range(120):
        mid = (lo + hi) / 2
        lo, hi = (mid, hi) if f(lo) * f(mid) > 0 else (lo, mid)
    return (lo + hi) / 2


def sip_sim(s, amount, years):
    s = s[s.index >= s.index[-1] - pd.DateOffset(years=years)]
    m = s.groupby([s.index.year, s.index.month]).head(1)
    units = (amount / m).sum()
    cfs = [(d.date(), -amount) for d in m.index] + [(s.index[-1].date(), units * s.iloc[-1])]
    return amount * len(m), units * s.iloc[-1], xirr(cfs)


def funds_view():
    hdr("Mutual funds", "NAV", "CAGR", "XIRR", "SIP", "Volatility (annualised)", "Max drawdown", "Sharpe ratio")
    st.session_state.setdefault("mf_sel", {})
    sel = st.session_state["mf_sel"]
    c1, c2 = st.columns([2, 3])
    q = c1.text_input("Search fund name", placeholder="e.g. parag parikh flexi, nifty 50 index direct", key="mf_q")
    if q.strip():
        try:
            res = mf_search(q.strip())[:40]
        except Exception as e:
            res = []
            c2.error(f"mfapi.in search failed: {e}")
        if res:
            names = {r["schemeName"]: r["schemeCode"] for r in res}
            pick = c2.selectbox("Results", list(names), key="mf_pick")
            if c2.button("➕ Add to comparison (max 4)") and len(sel) < 4:
                sel[str(names[pick])] = pick
                st.rerun()
        elif q.strip():
            c2.info("No match.")
    if not sel:
        st.info("Search for a fund and add it. Tip: pick 'Direct - Growth' schemes for the cleanest NAV history.")
        return
    cols = st.columns(len(sel))
    series, rows = {}, []
    for (code, name), col in zip(list(sel.items()), cols):
        try:
            meta, s = mf_nav(code)
        except Exception as e:
            col.error(f"{code}: {e}")
            continue
        series[name[:38]] = s
        rows.append({"Fund": name[:60], "Category": meta.get("scheme_category", ""), **fund_stats(s)})
        if col.button(f"✖ {name[:28]}", key=f"rm_{code}"):
            sel.pop(code)
            st.rerun()
    if not rows:
        return
    df = pd.DataFrame(rows)
    st.dataframe(df, hide_index=True, width="stretch", column_config={
        c: st.column_config.NumberColumn(format="%.2f") for c in df.columns if c not in ("Fund", "Category")})
    n = pd.DataFrame(series).dropna()
    if len(n) > 10:
        n = n / n.iloc[0] * 100
        f = px.line(n, template="plotly_dark+cool", title="Growth of 100 (common period)")
        f.update_layout(height=360, margin=dict(l=10, r=10, t=50, b=10), legend_title="")
        st.plotly_chart(f, width="stretch")
    st.markdown("**SIP simulator** (first fund in the list)")
    a, b = st.columns(2)
    amt = a.number_input("Monthly SIP (₹)", 500, 1000000, 10000, 500, key="sip_amt")
    yrs = b.slider("Years", 1, 10, 5, key="sip_yrs")
    nm0, s0 = next(iter(series.items()))
    inv, val, x = sip_sim(s0, amt, yrs)
    k = st.columns(4)
    k[0].metric("Invested", f"₹{inv:,.0f}")
    k[1].metric("Value today", f"₹{val:,.0f}")
    k[2].metric("Gain", f"₹{val - inv:,.0f}", f"{(val / inv - 1) * 100:+.1f}%")
    k[3].metric("XIRR", f"{x * 100:.1f}%" if x == x else "n/a")
    st.caption("Source: mfapi.in (AMFI NAV data). Past returns do not guarantee future returns. Not advice.")


# ============================== bonds ==============================
@st.cache_data(ttl=3600, show_spinner=False)
def fred(sid):
    df = pd.read_csv(f"https://fred.stlouisfed.org/graph/fredgraph.csv?id={sid}", index_col=0, parse_dates=True)
    return pd.to_numeric(df.iloc[:, 0], errors="coerce").dropna()


def bond_calc(face, cpn, ytm, years, freq):
    n, y, c = max(int(round(years * freq)), 1), ytm / 100 / freq, face * cpn / 100 / freq
    k = np.arange(1, n + 1)
    cf = np.full(n, c)
    cf[-1] += face
    pv = cf / (1 + y) ** k
    price = pv.sum()
    mac = (k / freq * pv).sum() / price
    conv = (pv * k * (k + 1)).sum() / (price * (1 + y) ** 2 * freq ** 2)
    return price, mac, mac / (1 + y), conv


def yields_view():
    hdr("Bonds & yields", "Yield curve", "YTM")
    try:
        ser = {n: fred(s) for n, s in {"3M": "DGS3MO", "2Y": "DGS2", "5Y": "DGS5", "10Y": "DGS10", "30Y": "DGS30"}.items()}
        curve = pd.Series({k: v.iloc[-1] for k, v in ser.items()})
        spread = ser["10Y"].iloc[-1] - ser["2Y"].iloc[-1]
        k = st.columns(4)
        k[0].metric("US 10Y yield", f"{curve['10Y']:.2f}%")
        k[1].metric("US 2Y yield", f"{curve['2Y']:.2f}%")
        k[2].metric("10Y - 2Y spread", f"{spread:+.2f} pts", "inverted" if spread < 0 else "normal", delta_color="inverse" if spread < 0 else "normal",
                    help=TERMS["Yield curve"])
        try:
            ind = fred("INDIRLTLT01STM")
            k[3].metric("India 10Y (monthly)", f"{ind.iloc[-1]:.2f}%", f"as of {ind.index[-1]:%b %Y}", delta_color="off",
                        help="OECD monthly series via FRED, so it lags the live G-Sec yield (check RBI/CCIL for the live number).")
        except Exception:
            ind = None
        a, b = st.columns(2)
        f = go.Figure(go.Scatter(x=list(curve.index), y=curve.values, mode="lines+markers", line_color="#7c4dff"))
        f.update_layout(template="plotly_dark+cool", height=330, title="US Treasury yield curve (latest, %)", margin=dict(l=10, r=10, t=50, b=10))
        a.plotly_chart(f, width="stretch")
        h = pd.DataFrame({"US 10Y": ser["10Y"], "US 2Y": ser["2Y"]}).dropna().iloc[-1300:]
        g = px.line(h, template="plotly_dark+cool", title="US 10Y vs 2Y (5Y)")
        g.update_layout(height=330, margin=dict(l=10, r=10, t=50, b=10), legend_title="")
        b.plotly_chart(g, width="stretch")
        if ind is not None:
            i = px.line(ind.iloc[-180:], template="plotly_dark+cool", title="India 10Y government bond yield (monthly, %)")
            i.update_layout(height=300, showlegend=False, margin=dict(l=10, r=10, t=50, b=10))
            st.plotly_chart(i, width="stretch")
    except Exception as e:
        st.warning(f"Yield data (FRED) unavailable: {e}")
    hdr("Bond calculator", "YTM", "Current yield", "Macaulay duration", "Modified duration", "Convexity")
    a, b, c, d, e = st.columns(5)
    face = a.number_input("Face value", 100.0, 1e7, 1000.0, 100.0, key="b_face")
    cpn = b.number_input("Coupon % p.a.", 0.0, 30.0, 7.5, 0.25, key="b_cpn")
    ytm = c.number_input("Yield (YTM) %", 0.1, 30.0, 7.0, 0.1, key="b_ytm")
    yrs = d.number_input("Years to maturity", 0.5, 50.0, 10.0, 0.5, key="b_yrs")
    fq = e.selectbox("Coupons / year", [1, 2, 4], index=1, key="b_fq")
    price, mac, mod, conv = bond_calc(face, cpn, ytm, yrs, fq)
    k = st.columns(5)
    k[0].metric("Price", f"{price:,.2f}", f"{(price / face - 1) * 100:+.1f}% vs face", delta_color="off")
    k[1].metric("Current yield", f"{face * cpn / 100 / price * 100:.2f}%")
    k[2].metric("Macaulay duration", f"{mac:.2f} yrs")
    k[3].metric("Modified duration", f"{mod:.2f}")
    k[4].metric("Convexity", f"{conv:.1f}")
    up, dn = bond_calc(face, cpn, ytm + 1, yrs, fq)[0], bond_calc(face, cpn, max(ytm - 1, 0.01), yrs, fq)[0]
    st.caption(f"Yield +1% → price {up:,.2f} ({(up / price - 1) * 100:+.1f}%) · Yield -1% → price {dn:,.2f} ({(dn / price - 1) * 100:+.1f}%). "
               "Falling yields help more than rising yields hurt: that asymmetry is convexity.")


CATALOG = pd.DataFrame([
 ("Treasury Bills (91/182/364-day)", "Govt of India", "RBI Retail Direct, banks, primary dealers", "Discount instruments, no coupon; gain taxed as interest",
  "Sovereign", "High", "RBI auction results; CCIL"),
 ("Dated G-Secs (5-40 yr)", "Govt of India", "RBI Retail Direct, NSE/BSE (secondary)", "Coupon taxed at slab; capital gains per holding period",
  "Sovereign", "High (benchmarks) / Medium", "NSE bond board; CCIL; RBI"),
 ("State Development Loans (SDLs)", "State governments", "RBI Retail Direct, NSE/BSE", "Coupon taxed at slab", "Quasi-sovereign", "Medium", "RBI auctions; NSE bond board"),
 ("Sovereign Gold Bonds (secondary market)", "Govt of India", "NSE/BSE secondary market (check if new tranches are open)",
  "Interest taxable; maturity capital gains exempt for original holders", "Sovereign + gold price", "Low-Medium", "NSE listed prices"),
 ("RBI Floating Rate Savings Bonds", "RBI / Govt", "Designated banks (offline, check availability)", "Interest taxable; rate resets periodically", "Sovereign", "None (locked)", "RBI notifications"),
 ("PSU bonds (REC, PFC, IRFC, NHAI, HUDCO...)", "Public sector companies", "NSE/BSE secondary, SEBI-registered bond platforms", "Interest taxed at slab",
  "AAA-type, quasi-sovereign", "Medium-Low", "NSE bond board; rating agency reports"),
 ("Tax-free PSU bonds (older issues)", "PSUs", "NSE/BSE secondary only", "Interest exempt from income tax", "AAA-type", "Low", "NSE bond board"),
 ("Corporate bonds / NCDs", "Companies", "NSE/BSE, bond platforms, public issues", "Interest taxed at slab", "Varies, read the rating", "Low-Medium", "Rating agencies; exchange filings"),
 ("Bond & gilt ETFs (Bharat Bond, G-Sec ETFs, LiquidBees)", "Fund houses", "Any broker (NSE)", "Taxed per fund-tax rules in force; verify", "Depends on portfolio", "High", "Yahoo / NSE prices"),
 ("Debt mutual funds (liquid, gilt, target-maturity)", "AMCs", "Fund apps, broker, direct plans", "Taxed per fund-tax rules in force; verify", "Depends on portfolio", "High (T+1/T+2)", "mfapi.in NAV (Funds tab)"),
 ("Small savings (PPF, NSC, KVP, SCSS, SSY, post office deposits)", "Govt of India", "Post office / banks", "Varies by scheme (PPF interest exempt)", "Sovereign", "Locked / penalties", "Rates reset quarterly: indiapost.gov.in, nsiindia.gov.in"),
 ("Bank & corporate fixed deposits", "Banks / NBFCs", "Bank / NBFC", "Interest taxed at slab", "Bank: DICGC cover up to ₹5 lakh; NBFC: read rating", "Low (premature penalty)", "Bank websites"),
], columns=["Instrument", "Issuer", "Where to buy", "Tax on returns (verify current rules)", "Credit risk", "Liquidity", "Public data source"])
DEBT_ETFS = {"LiquidBees": "LIQUIDBEES.NS", "Bharat Bond Apr-2030": "EBBETF0430.NS", "Bharat Bond Apr-2031": "EBBETF0431.NS",
             "Bharat Bond Apr-2032": "EBBETF0432.NS", "Bharat Bond Apr-2033": "EBBETF0433.NS", "LIC MF G-Sec ETF": "LICNETFGSC.NS",
             "US 20Y+ Treasuries (TLT)": "TLT", "US 7-10Y Treasuries (IEF)": "IEF", "US 1-3Y Treasuries (SHY)": "SHY"}


@st.cache_data(ttl=120, show_spinner=False)
def nse_bonds(kind):
    s = requests.Session()
    s.headers.update({"User-Agent": UA["User-Agent"], "Accept": "application/json, text/plain, */*", "Referer": "https://www.nseindia.com/"})
    s.get("https://www.nseindia.com", timeout=15)
    r = s.get("https://www.nseindia.com/api/liveBonds-traded-on-cm", params={"type": kind}, timeout=20)
    r.raise_for_status()
    return pd.DataFrame(r.json().get("data", []))


def buyable_view():
    hdr("What you can buy (India)", "YTM")
    st.dataframe(CATALOG, hide_index=True, width="stretch", height=480)
    st.caption("Descriptive reference only: rates, minimum tickets and tax rules change, so confirm on the issuer / RBI Retail Direct / your broker "
               "before investing. No yields are quoted here on purpose; use the live sources below.")
    st.markdown("**Live prices of listed debt ETFs** (Yahoo)")
    c = closes(tuple(DEBT_ETFS.values()))
    t = ret_table(c, DEBT_ETFS)
    if not t.empty:
        st.dataframe(t.drop(columns="ticker"), hide_index=True, width="stretch",
                     column_config=pct_cfg(["1D %", "1W %", "1M %", "3M %", "6M %", "1Y %"]))
    miss = [k for k, v in DEBT_ETFS.items() if v not in c or c[v].dropna().size < 30]
    if miss:
        st.caption("No Yahoo data for: " + ", ".join(miss) + " (ticker may differ; check on NSE).")
    pick = st.selectbox("Chart an ETF", [k for k in DEBT_ETFS if k not in miss] or list(DEBT_ETFS), key="de_pick")
    chart_pro(get_ohlc(DEBT_ETFS[pick]), pick, key=f"de_{pick}")


def board_view():
    hdr("NSE bond board (best effort)", "YTM")
    st.link_button("Open NSE bonds page", "https://www.nseindia.com/market-data/bonds-traded-in-capital-market")
    kind = st.selectbox("Segment", ["gsec", "sdl", "tbill", "corpbond"], key="nb_kind",
                        help="Segment codes are best-guess; if one errors, use the NSE page link.")
    try:
        df = nse_bonds(kind)
        if df.empty:
            st.info("NSE returned no rows for this segment right now.")
        else:
            st.dataframe(df, hide_index=True, width="stretch")
    except Exception as e:
        st.warning(f"NSE did not return data ({type(e).__name__}). NSE blocks many cloud servers; this usually works only when the app "
                   "runs on your own PC. Use the NSE page link instead.")


def tbill_view():
    hdr("T-bill & tax tools", "YTM")
    a, b, c = st.columns(3)
    y = a.number_input("T-bill cut-off yield % p.a.", 0.1, 20.0, 6.5, 0.05, key="tb_y")
    d = b.selectbox("Tenor (days)", [91, 182, 364], index=2, key="tb_d")
    amt = c.number_input("Maturity value you want (₹)", 10000, 10 ** 8, 100000, 10000, key="tb_amt")
    price = 100 / (1 + y / 100 * d / 365)
    cost = amt * price / 100
    k = st.columns(4)
    k[0].metric("Price per ₹100", f"{price:.4f}")
    k[1].metric("You pay today", f"₹{cost:,.0f}")
    k[2].metric("Profit at maturity", f"₹{amt - cost:,.0f}")
    k[3].metric("Effective annual return", f"{((100 / price) ** (365 / d) - 1) * 100:.2f}%")
    st.markdown("**Tax-equivalent yield**")
    a, b = st.columns(2)
    slab = a.slider("Your tax slab %", 0, 40, 30, key="tx_slab")
    fy = b.number_input("Tax-free bond yield %", 0.0, 15.0, 5.5, 0.1, key="tx_free")
    st.metric("A tax-free bond at that yield equals a taxable yield of", f"{fy / (1 - slab / 100):.2f}%",
              help="Compare with taxable bonds, FDs and G-Secs, whose interest is taxed at your slab.")
    st.metric("Post-tax return of the T-bill / G-Sec at the yield above", f"{y * (1 - slab / 100):.2f}%")
    st.caption("T-bill price uses simple bond-equivalent yield: price = 100 / (1 + yield × days / 365). Ignores surcharge/cess and any taxation changes.")


def bonds_view():
    a, b, c, d = st.tabs(["Yields & calculator", "What you can buy", "NSE bond board", "T-bill & tax tools"])
    with a:
        yields_view()
    with b:
        buyable_view()
    with c:
        board_view()
    with d:
        tbill_view()


def markets_tab():
    a, b, c = st.tabs(["🛢️ Commodities", "💼 Mutual funds", "🏛️ Bonds"])
    with a:
        try:
            commodities_view()
        except Exception as e:
            st.error(f"Commodity data failed: {e}")
    with b:
        funds_view()
    with c:
        bonds_view()
