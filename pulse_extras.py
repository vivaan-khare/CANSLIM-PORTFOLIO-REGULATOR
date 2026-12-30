"""Home 'market pulse / crisis monitor' page and market-wide industry + peer analysis."""
import re
from concurrent.futures import ThreadPoolExecutor
from io import StringIO

import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import requests
import streamlit as st

from research_extras import ago, google_news
from terminal_extras import TERMS, UA, chart_pro, get_ohlc, hdr

CSS = """<style>
.pcard { background: rgba(255,255,255,.04); border: 1px solid rgba(255,255,255,.08); border-radius: 14px; padding: 10px 12px;
         margin-bottom: 10px; transition: .2s; animation: fadeup .5s ease both; }
.pcard:hover { border-color: #26a69a; transform: translateY(-2px); }
.pn { font-size: .72rem; color: #8b98a9; letter-spacing: 1px; } .pv { font-family: 'JetBrains Mono', monospace; font-size: 1.25rem; font-weight: 700; }
.pc { font-family: 'JetBrains Mono', monospace; font-size: .8rem; font-weight: 700; }
.dot { display:inline-block; width:9px; height:9px; border-radius:50%; margin-right:6px; }
.sig { display:inline-block; margin: 3px 8px 3px 0; padding: 4px 10px; border-radius: 999px; font-size: .78rem;
       background: rgba(255,255,255,.05); border: 1px solid rgba(255,255,255,.08); font-family: 'JetBrains Mono', monospace; }
.flag { color:#ef5350; font-weight:800; font-size:.72rem; margin-right:6px; } .move { color:#ffb74d; font-weight:800; font-size:.72rem; margin-right:6px; }
.alertbox { border-left: 3px solid #ef5350; }
</style>"""
TERMS.update({"Market stress score": "0-100 composite of 10 simple signals (volatility, trend, drawdown, currency, oil, dollar, yield curve, gold, breadth). "
              "Each is OK / warning / alarm; the score is the share of the maximum. Thresholds are rules of thumb, not official indicators.",
              "India VIX": "NSE's expected-volatility index. Under ~15 is calm; above ~22 signals fear.",
              "Market breadth": "Share of stocks above their 50/200-day averages. Narrow breadth under a rising index is a warning sign."})

CARDS = [("NIFTY 50", "^NSEI"), ("SENSEX", "^BSESN"), ("BANK NIFTY", "^NSEBANK"), ("INDIA VIX", "^INDIAVIX"), ("S&P 500", "^GSPC"),
         ("NASDAQ", "^IXIC"), ("DOW", "^DJI"), ("NIKKEI", "^N225"), ("HANG SENG", "^HSI"), ("FTSE", "^FTSE"), ("DAX", "^GDAXI"),
         ("US VIX", "^VIX"), ("DXY", "DX-Y.NYB"), ("USD/INR", "INR=X"), ("GOLD", "GC=F"), ("BRENT", "BZ=F"), ("US 10Y", "^TNX"),
         ("BTC", "BTC-USD")]
INVERT = {"INDIA VIX", "US VIX"}                       # rising = stress, so colour red
CHART_IDX = {"NIFTY 50": "^NSEI", "SENSEX": "^BSESN", "BANK NIFTY": "^NSEBANK", "S&P 500": "^GSPC", "NASDAQ": "^IXIC"}


@st.cache_data(ttl=120, show_spinner=False)
def pulse_data():
    import yfinance as yf
    t = [x for _, x in CARDS] + ["^IRX"]
    return yf.download(t, period="1y", auto_adjust=True, progress=False)["Close"].ffill()


def spark(s, w=130, h=34):
    v = s.dropna().iloc[-30:].values
    if len(v) < 3:
        return ""
    lo, hi = v.min(), v.max()
    pts = " ".join(f"{i * w / (len(v) - 1):.1f},{h - 2 - (x - lo) / (hi - lo + 1e-9) * (h - 4):.1f}" for i, x in enumerate(v))
    col = "#26a69a" if v[-1] >= v[0] else "#ef5350"
    return f'<svg viewBox="0 0 {w} {h}" width="100%" height="{h}"><polyline fill="none" stroke="{col}" stroke-width="1.6" points="{pts}"/></svg>'


def card(name, s):
    s = s.dropna()
    if len(s) < 3:
        return ""
    last, prev = s.iloc[-1], s.iloc[-2]
    ch = (last / prev - 1) * 100
    good = (ch >= 0) != (name in INVERT)
    return (f'<div class="pcard"><div class="pn">{name}</div><div class="pv">{last:,.2f}</div>'
            f'<div class="pc" style="color:{"#26a69a" if good else "#ef5350"}">{"▲" if ch >= 0 else "▼"} {ch:+.2f}%</div>{spark(s)}</div>')


# ============================== stress monitor ==============================
def risk_signals(c, breadth200=None):
    out = []

    def add(name, txt, lvl, note):
        out.append(dict(name=name, txt=txt, lvl=lvl, note=note))

    def last(t):
        return c[t].dropna()

    def chg(t, n):
        s = last(t)
        return (s.iloc[-1] / s.iloc[-1 - n] - 1) * 100
    tests = [
        ("India VIX", lambda: (lambda v: (f"{v:.1f}", 0 if v < 15 else 1 if v < 22 else 2))(last("^INDIAVIX").iloc[-1]), "<15 calm · 15-22 fear · >22 panic"),
        ("US VIX", lambda: (lambda v: (f"{v:.1f}", 0 if v < 20 else 1 if v < 30 else 2))(last("^VIX").iloc[-1]), "<20 · 20-30 · >30"),
        ("Nifty vs 200DMA", lambda: (lambda s: (f"{(s.iloc[-1] / s.rolling(200).mean().iloc[-1] - 1) * 100:+.1f}%",
                                                0 if s.iloc[-1] > s.rolling(200).mean().iloc[-1] and s.iloc[-1] > s.rolling(50).mean().iloc[-1]
                                                else 1 if s.iloc[-1] > s.rolling(200).mean().iloc[-1] else 2))(last("^NSEI")),
         "above 50&200 ok · below 50 warn · below 200 alarm"),
        ("Nifty drawdown", lambda: (lambda d: (f"{d:.1f}%", 0 if d > -5 else 1 if d > -10 else 2))(
            (last("^NSEI").iloc[-1] / last("^NSEI").iloc[-252:].max() - 1) * 100), "from 52w high: <5% · 5-10% · >10%"),
        ("Nifty 5-day", lambda: (lambda v: (f"{v:+.1f}%", 0 if v > -3 else 1 if v > -5 else 2))(chg("^NSEI", 5)), "> -3% · -3..-5% · < -5%"),
        ("USD/INR 1M", lambda: (lambda v: (f"{v:+.1f}%", 0 if v < 1 else 1 if v < 2.5 else 2))(chg("INR=X", 21)), "rupee weakness <1% · 1-2.5% · >2.5%"),
        ("Brent 1M", lambda: (lambda v: (f"{v:+.0f}%", 0 if abs(v) < 10 else 1 if abs(v) < 25 else 2))(chg("BZ=F", 21)), "oil swing <10% · 10-25% · >25%"),
        ("Dollar (DXY) 1M", lambda: (lambda v: (f"{v:+.1f}%", 0 if v < 2 else 1 if v < 4 else 2))(chg("DX-Y.NYB", 21)), "dollar surge <2% · 2-4% · >4%"),
        ("US 10Y-3M curve", lambda: (lambda v: (f"{v:+.2f}", 0 if v > 0 else 1 if v > -.5 else 2))(last("^TNX").iloc[-1] - last("^IRX").iloc[-1]),
         "inverted (<0) warns of slowdown"),
        ("Gold 1M", lambda: (lambda v: (f"{v:+.1f}%", 0 if v < 8 else 1 if v < 15 else 2))(chg("GC=F", 21)), "safe-haven rush <8% · 8-15% · >15%"),
    ]
    for name, fn, note in tests:
        try:
            txt, lvl = fn()
            add(name, txt, lvl, note)
        except Exception:
            pass
    if breadth200 is not None:
        add("% stocks > 200DMA", f"{breadth200:.0f}%", 0 if breadth200 > 60 else 1 if breadth200 > 40 else 2, ">60% healthy · 40-60% · <40% weak")
    return out


def stress_panel(sig):
    if not sig:
        st.info("Not enough data for the stress monitor.")
        return
    score = sum(s["lvl"] for s in sig) / (2 * len(sig)) * 100
    label, col = next((l, c) for t, l, c in [(15, "CALM", "#26a69a"), (35, "WATCHFUL", "#9ccc65"), (55, "ELEVATED", "#ffb74d"),
                                             (75, "STRESS", "#ff7043"), (101, "CRISIS", "#ef5350")] if score < t)
    a, b = st.columns([1, 2])
    g = go.Figure(go.Indicator(mode="gauge+number", value=score, number=dict(suffix="", font=dict(size=40)),
                               title=dict(text=f"MARKET STRESS · <b style='color:{col}'>{label}</b>"),
                               gauge=dict(axis=dict(range=[0, 100]), bar=dict(color=col), bgcolor="rgba(0,0,0,0)",
                                          steps=[dict(range=[0, 15], color="rgba(38,166,154,.25)"), dict(range=[15, 35], color="rgba(156,204,101,.2)"),
                                                 dict(range=[35, 55], color="rgba(255,183,77,.2)"), dict(range=[55, 75], color="rgba(255,112,67,.2)"),
                                                 dict(range=[75, 100], color="rgba(239,83,80,.25)")])))
    g.update_layout(template="plotly_dark+cool", height=250, margin=dict(l=20, r=20, t=60, b=10))
    a.plotly_chart(g, width="stretch")
    colors = {0: "#26a69a", 1: "#ffb74d", 2: "#ef5350"}
    b.markdown("".join(f'<span class="sig" title="{s["note"]}"><span class="dot" style="background:{colors[s["lvl"]]}"></span>'
                       f'{s["name"]} <b>{s["txt"]}</b></span>' for s in sig), unsafe_allow_html=True)
    with b.popover("ℹ️ How is this scored?"):
        st.markdown(TERMS["Market stress score"])


# ============================== news ==============================
TOPICS = {"India markets": "Sensex Nifty stock market India", "Global markets": "global stock markets Wall Street Asia Europe",
          "Central banks": "RBI OR Fed OR ECB interest rate decision", "Oil & commodities": "crude oil OPEC gold prices",
          "Geopolitics": "geopolitical tensions war sanctions markets", "Trade & tariffs": "tariffs trade war exports"}
ALERT = re.compile(r"crash|plunge|plummet|tumbl|slump|sell-?off|panic|crisis|collapse|default|\bwar\b|attack|sanction|emergency|"
                   r"\bban\b|rate (cut|hike)|downgrad|recession|shutdown|halt|circuit|bankrupt|fraud|probe", re.I)
MOVE = re.compile(r"surge|soar|rall(y|ies)|record (high|low)|jump|spike|rout", re.I)


def tag(t):
    return '<span class="flag">⚠ ALERT</span>' if ALERT.search(t) else '<span class="move">⚡ MOVE</span>' if MOVE.search(t) else ""


def news_item(i, box=""):
    st.markdown(f'<div class="news {box}">{tag(i["title"])}<a href="{i["link"]}" target="_blank">{i["title"]}</a><br>'
                f'<small>{i["source"]} · {ago(i["ts"])}</small></div>', unsafe_allow_html=True)


def news_panel():
    hdr("Global news wire", "Market stress score")
    days = st.selectbox("News window", [1, 2, 3], format_func=lambda d: f"last {d} day{'s' if d > 1 else ''}", key="home_news_d")
    data = {}
    for k, q in TOPICS.items():
        try:
            data[k] = google_news(q, days, 10)
        except Exception:
            data[k] = []
    seen, flagged = set(), []
    for k, items in data.items():
        for i in items:
            if ALERT.search(i["title"]) and i["title"] not in seen:
                seen.add(i["title"])
                flagged.append(i)
    if flagged:
        st.markdown("**⚠ Alert wire** (headlines with crisis / policy / shock keywords)")
        for i in sorted(flagged, key=lambda x: x["ts"] or 0, reverse=True)[:8] if all(x["ts"] for x in flagged) else flagged[:8]:
            news_item(i, "alertbox")
    tabs = st.tabs(list(TOPICS))
    for t, (k, items) in zip(tabs, data.items()):
        with t:
            if not items:
                st.info("No headlines (Google News unreachable or nothing in this window).")
            for i in items[:8]:
                news_item(i)


# ============================== home page ==============================
def home_tab(B=None):
    st.markdown(CSS, unsafe_allow_html=True)
    breadth = None
    if B is not None:
        cl = B["D"]["close"]
        last = cl.iloc[-1]
        breadth = (last > cl.rolling(200).mean().iloc[-1]).mean() * 100

    @st.fragment(run_every=180)
    def live():
        try:
            c = pulse_data()
        except Exception as e:
            st.error(f"Market data unavailable: {e}")
            return
        for row in range(0, len(CARDS), 6):
            cols = st.columns(6)
            for col, (n, t) in zip(cols, CARDS[row:row + 6]):
                if t in c:
                    col.markdown(card(n, c[t]), unsafe_allow_html=True)
        hdr("Crisis monitor", "Market stress score", "India VIX", "Market breadth")
        stress_panel(risk_signals(c, breadth))
        if B is not None:
            cl = B["D"]["close"]
            k = st.columns(4)
            k[0].metric("Breadth: > 50DMA", f"{(cl.iloc[-1] > cl.rolling(50).mean().iloc[-1]).mean() * 100:.0f}%", help=TERMS["Market breadth"])
            k[1].metric("Breadth: > 200DMA", f"{breadth:.0f}%")
            k[2].metric("Near 52w high", f"{(cl.iloc[-1] >= cl.iloc[-252:].max() * .98).mean() * 100:.0f}%")
            k[3].metric("Advancers / decliners", f"{int((cl.iloc[-1] > cl.iloc[-2]).sum())} / {int((cl.iloc[-1] < cl.iloc[-2]).sum())}")
        st.caption("Auto-refreshes every 3 minutes · Yahoo Finance data, delayed · thresholds are heuristics, not advice")
    live()
    hdr("Index charts")
    pick = st.segmented_control("Index", list(CHART_IDX), default="NIFTY 50", key="home_idx") or "NIFTY 50"
    chart_pro(get_ohlc(CHART_IDX[pick]), pick, key=f"home_{pick}")
    news_panel()


# ============================== industry + peer analysis (market-wide) ==============================
@st.cache_data(ttl=86400, show_spinner=False)
def market_universe():
    """Nifty Total Market (Nifty 500 + Microcap 250 = ~750 listed companies) with NSE's industry tag."""
    base = "https://www.niftyindices.com/IndexConstituent/"

    def rd(f):
        r = requests.get(base + f, headers={"User-Agent": UA}, timeout=25)
        r.raise_for_status()
        return pd.read_csv(StringIO(r.text))
    try:
        df = rd("ind_niftytotalmarket_list.csv")
    except Exception:
        df = pd.concat([rd("ind_nifty500list.csv"), rd("ind_niftymicrocap250_list.csv")])
    df.columns = [c.strip() for c in df.columns]
    df = df.drop_duplicates("Symbol")
    df["ticker"] = df["Symbol"].str.strip() + ".NS"
    return df[["Company Name", "Industry", "Symbol", "ticker"]].reset_index(drop=True)


def _info(t):
    import yfinance as yf
    try:
        i = yf.Ticker(t).info
    except Exception:
        return {"ticker": t}
    return {"ticker": t, "sub": i.get("industry"), "mcap": i.get("marketCap"), "price": i.get("currentPrice") or i.get("regularMarketPrice"),
            "pe": i.get("trailingPE"), "fpe": i.get("forwardPE"), "pb": i.get("priceToBook"), "evebitda": i.get("enterpriseToEbitda"),
            "roe": i.get("returnOnEquity"), "opm": i.get("operatingMargins"), "npm": i.get("profitMargins"),
            "revg": i.get("revenueGrowth"), "epsg": i.get("earningsGrowth"), "de": i.get("debtToEquity"), "div": i.get("dividendRate")}


@st.cache_data(ttl=6 * 3600, show_spinner=False)
def peer_info(tickers):
    with ThreadPoolExecutor(8) as ex:
        return pd.DataFrame(list(ex.map(_info, tickers)))


@st.cache_data(ttl=3600, show_spinner=False)
def peer_prices(tickers, period="1y"):
    import yfinance as yf
    parts = []
    for i in range(0, len(tickers), 80):
        ch = list(tickers[i:i + 80])
        c = yf.download(ch, period=period, auto_adjust=True, progress=False, threads=True)["Close"]
        parts.append(c.to_frame(ch[0]) if isinstance(c, pd.Series) else c)
    return pd.concat(parts, axis=1).ffill()


def perf(c, n):
    return c.apply(lambda s: (s.dropna().iloc[-1] / s.dropna().iloc[-1 - n] - 1) * 100 if s.dropna().size > n else np.nan)


LOWER_BETTER = {"PE", "Fwd PE", "P/B", "EV/EBITDA", "D/E"}


def scorecard(df, sym, cols):
    row, out = df.loc[sym], []
    for c in cols:
        s, v = df[c].dropna(), row[c]
        if pd.isna(v) or len(s) < 3:
            continue
        good = v < s.median() if c in LOWER_BETTER else v > s.median()
        out.append({"Metric": c, "Company": v, "Peer median": s.median(), "Percentile in peers": (s < v).mean() * 100,
                    "Verdict": ("✅ cheaper / lower" if c in LOWER_BETTER else "✅ stronger") if good else
                               ("⚠️ pricier / higher" if c in LOWER_BETTER else "⚠️ weaker")})
    return pd.DataFrame(out)


def industry_tab(table=None):
    hdr("Industry & peer analysis (market-wide)", "Market breadth")
    try:
        uni = market_universe()
    except Exception as e:
        st.error(f"Could not download the market universe from niftyindices.com ({e}). Upload a CSV with columns "
                 "'Company Name, Industry, Symbol' instead.")
        up = st.file_uploader("Universe CSV", type="csv", key="ind_up")
        if up is None:
            return
        uni = pd.read_csv(up)
        uni["ticker"] = uni["Symbol"].str.strip() + ".NS"
    counts = uni["Industry"].value_counts()
    ind = st.selectbox("Industry", list(counts.index), format_func=lambda i: f"{i} ({counts[i]})", key="ind_pick")
    grp = uni[uni["Industry"] == ind].head(250)
    extra = st.text_input("Add more NSE symbols to compare (comma separated)", key="ind_extra", placeholder="e.g. DIXON, KAYNES")
    tk = list(grp["ticker"]) + [x.strip().upper() + ".NS" for x in extra.split(",") if x.strip()]
    with st.spinner(f"Fetching fundamentals and prices for {len(tk)} companies (first time takes ~30-60 s)..."):
        info = peer_info(tuple(tk))
        px_ = peer_prices(tuple(tk))
    df = info.merge(uni[["ticker", "Company Name", "Symbol"]], on="ticker", how="left")
    df["Symbol"] = df["Symbol"].fillna(df["ticker"].str.replace(".NS", "", regex=False))
    df["Company Name"] = df["Company Name"].fillna(df["Symbol"])
    for lab, n in (("1M %", 21), ("3M %", 63), ("6M %", 126), ("1Y %", 250)):
        df[lab] = df["ticker"].map(perf(px_, n))
    subs = sorted(df["sub"].dropna().unique())
    pick_sub = st.multiselect("Narrow to sub-industry (Yahoo classification)", subs, key="ind_sub",
                              help="NSE's industry tags are broad; Yahoo's are finer and give tighter peer groups.")
    if pick_sub:
        df = df[df["sub"].isin(pick_sub)]
    out = pd.DataFrame({
        "Company": df["Company Name"], "Symbol": df["Symbol"], "Sub-industry": df["sub"], "Mcap ₹cr": df["mcap"] / 1e7, "Price": df["price"],
        "1M %": df["1M %"], "3M %": df["3M %"], "6M %": df["6M %"], "1Y %": df["1Y %"], "PE": df["pe"], "Fwd PE": df["fpe"], "P/B": df["pb"],
        "EV/EBITDA": df["evebitda"], "ROE %": df["roe"] * 100, "Op margin %": df["opm"] * 100, "Net margin %": df["npm"] * 100,
        "Rev growth %": df["revg"] * 100, "EPS growth %": df["epsg"] * 100, "D/E": df["de"], "Div yield %": df["div"] / df["price"] * 100})
    if table is not None:
        out["RS"] = out["Symbol"].map(lambda s: table["RS"].get(s + ".NS", np.nan))
        out["CANSLIM"] = out["Symbol"].map(lambda s: table["score"].get(s + ".NS", np.nan))
    out = out.sort_values("Mcap ₹cr", ascending=False).reset_index(drop=True)
    k = st.columns(4)
    k[0].metric("Companies", len(out))
    k[1].metric("Median PE", f"{out['PE'].median():.1f}")
    k[2].metric("Median ROE", f"{out['ROE %'].median():.1f}%")
    k[3].metric("Median 3M return", f"{out['3M %'].median():+.1f}%")
    fmt = lambda f: st.column_config.NumberColumn(format=f)
    st.dataframe(out, hide_index=True, width="stretch", height=430, column_config={
        "Mcap ₹cr": fmt("%,.0f"), "Price": fmt("%.1f"), **{c: fmt("%+.1f") for c in ("1M %", "3M %", "6M %", "1Y %")},
        **{c: fmt("%.1f") for c in ("PE", "Fwd PE", "P/B", "EV/EBITDA", "ROE %", "Op margin %", "Net margin %", "Rev growth %",
                                    "EPS growth %", "D/E", "Div yield %")},
        "RS": fmt("%.0f"), "CANSLIM": fmt("%d")})
    st.download_button("Download peer table (CSV)", out.to_csv(index=False), f"peers_{ind}.csv")

    a, b = st.columns(2)
    metric = a.selectbox("Rank peers by", [c for c in out.columns[3:] if c not in ("Price",)], index=5, key="ind_metric")
    focus = b.selectbox("Focus company", list(out["Symbol"]), key="ind_focus")
    s = out.dropna(subset=[metric]).sort_values(metric, ascending=False).head(25)
    f = px.bar(s, x="Symbol", y=metric, template="plotly_dark+cool", color=np.where(s["Symbol"] == focus, "focus", "peers"),
               color_discrete_map={"focus": "#7c4dff", "peers": "#26a69a"})
    f.add_hline(y=out[metric].median(), line_dash="dot", annotation_text="peer median")
    f.update_layout(height=340, showlegend=False, margin=dict(l=10, r=10, t=30, b=10))
    a.plotly_chart(f, width="stretch")
    sc = out.dropna(subset=["PE", "ROE %", "Mcap ₹cr"])
    sc = sc[(sc["PE"] > 0) & (sc["PE"] < sc["PE"].quantile(.95))]
    g = px.scatter(sc, x="PE", y="ROE %", size="Mcap ₹cr", hover_name="Company", color=np.where(sc["Symbol"] == focus, "focus", "peers"),
                   color_discrete_map={"focus": "#7c4dff", "peers": "#26a69a"}, template="plotly_dark+cool", title="Valuation vs quality")
    g.update_layout(height=340, showlegend=False, margin=dict(l=10, r=10, t=50, b=10))
    b.plotly_chart(g, width="stretch")

    hdr(f"Peer scorecard: {focus}", "Market breadth")
    card_df = scorecard(out.set_index("Symbol"), focus, ["PE", "Fwd PE", "P/B", "EV/EBITDA", "ROE %", "Op margin %", "Net margin %",
                                                          "Rev growth %", "EPS growth %", "D/E", "3M %", "1Y %"])
    st.dataframe(card_df, hide_index=True, width="stretch", column_config={
        c: st.column_config.NumberColumn(format="%.1f") for c in ("Company", "Peer median", "Percentile in peers")})
    st.caption("Percentile = share of peers with a lower value. For PE, P/B, EV/EBITDA and D/E lower is 'better'; for the rest higher is better. "
               "Yahoo fundamentals can be stale or missing for small caps.")
    top = list(out.sort_values("Mcap ₹cr", ascending=False)["Symbol"].head(6))
    sel = st.multiselect("Compare price performance (rebased to 100)", list(out["Symbol"]), default=list(dict.fromkeys([focus] + top))[:6], key="ind_cmp")
    cols = [x + ".NS" for x in sel if x + ".NS" in px_]
    if cols:
        n = px_[cols].dropna(how="all")
        n = n / n.apply(lambda s: s.dropna().iloc[0]) * 100
        n.columns = [c.replace(".NS", "") for c in n.columns]
        h = px.line(n, template="plotly_dark+cool")
        h.update_layout(height=360, margin=dict(l=10, r=10, t=30, b=10), legend_title="")
        st.plotly_chart(h, width="stretch")
    with st.expander(f"📈 Chart {focus}"):
        chart_pro(get_ohlc(focus + ".NS"), focus, key="ind_chart")

    with st.expander("🌐 Market-wide industry performance heatmap (downloads ~750 stocks, 2-5 minutes)"):
        if st.button("Compute all industries", key="ind_all"):
            with st.spinner("Downloading prices..."):
                allp = peer_prices(tuple(uni["ticker"]), "6mo")
            u = uni.set_index("ticker")
            res = pd.DataFrame({"1M %": perf(allp, 21), "3M %": perf(allp, 63)})
            res["Industry"] = u["Industry"].reindex(res.index)
            agg = res.groupby("Industry").agg(**{"Median 1M %": ("1M %", "median"), "Median 3M %": ("3M %", "median"), "Stocks": ("1M %", "count")})
            agg = agg.sort_values("Median 3M %")
            st.session_state["ind_heat"] = agg
        agg = st.session_state.get("ind_heat")
        if agg is not None:
            f = px.bar(agg.reset_index().melt(["Industry", "Stocks"]), x="value", y="Industry", color="variable", barmode="group",
                       orientation="h", template="plotly_dark+cool", labels={"value": "Median return %"})
            f.update_layout(height=620, legend_title="", margin=dict(l=10, r=10, t=30, b=10))
            st.plotly_chart(f, width="stretch")
    st.caption("Universe: Nifty Total Market (Nifty 500 + Microcap 250, ~750 NSE companies). Add any other listed symbol in the box above.")
