"""Options + futures terminal, (?) tooltips on every widget, user guide, animated geek theme, live ticker."""
import math
from datetime import date, datetime

import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import requests
import streamlit as st
from streamlit.delta_generator import DeltaGenerator

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"
INDICES = {"NIFTY", "BANKNIFTY", "FINNIFTY", "MIDCPNIFTY", "NIFTYNXT50"}

# ============================== plain-English terms (shown in ℹ️ popovers, tooltips and the Guide) ==============================
TERMS = {
 "Open Interest (OI)": "Number of contracts still open (not squared off). Rising OI = new money entering; falling OI = positions closing.",
 "Change in OI (ΔOI)": "Today's change in open interest. Big ΔOI at a strike shows where traders are positioning right now.",
 "Volume": "Contracts traded today. High volume with high OI means an actively traded strike.",
 "PCR (Put-Call Ratio)": "Total put OI ÷ total call OI. Above ~1.2 is read as bullish (put writers confident), below ~0.7 bearish. A sentiment gauge, not a signal.",
 "Max pain": "Strike where option buyers collectively lose the most at expiry. Price often gravitates toward it near expiry (a tendency, not a rule).",
 "Implied Volatility (IV)": "Volatility the option price implies for the stock (annualised %). High IV = expensive options, market expects big moves.",
 "ATM / ITM / OTM": "At-the-money: strike ≈ spot. In-the-money: call strike below spot / put strike above. Out-of-the-money: the opposite.",
 "Strike price": "The fixed price at which the option holder can buy (call) or sell (put) the stock.",
 "Expiry": "Last day the contract is alive. NSE stock derivatives expire on the last Tuesday of the month; indices have weekly expiries.",
 "Lot size": "Minimum contract quantity set by NSE. Premium × lot size = cash needed to buy one lot.",
 "LTP / premium": "Last traded price of the option. This is the 'premium' the buyer pays and the seller receives.",
 "Support (max PE OI)": "Strike with the most put OI. Put writers defend it, so it often acts as a floor.",
 "Resistance (max CE OI)": "Strike with the most call OI. Call writers defend it, so it often acts as a ceiling.",
 "Implied move (±)": "ATM straddle price as % of spot: the move the options market expects by expiry (roughly one standard deviation).",
 "Delta": "Option price change per ₹1 move in the stock. Also a rough probability of finishing in-the-money (0 to 1 for calls, -1 to 0 for puts).",
 "Gamma": "How fast delta changes per ₹1 move. Highest for ATM options near expiry.",
 "Theta": "Option value lost per day from time decay (₹ per day). Hurts buyers, helps sellers.",
 "Vega": "Option price change for a 1-point change in IV. Long options gain when IV rises.",
 "Futures basis": "Futures price minus spot. Positive (contango) is normal and reflects cost of carry; negative can signal bearishness or dividend effects.",
 "Cost of carry (annualised)": "Basis converted to an annual % rate. Compare with interest rates: much higher means strong long demand.",
 "Long buildup": "Price up and OI up: fresh buying. Bullish.",
 "Short buildup": "Price down and OI up: fresh selling. Bearish.",
 "Short covering": "Price up and OI down: shorts exiting. Rally may fade once covering ends.",
 "Long unwinding": "Price down and OI down: longs exiting. Weakness from selling, not new shorts.",
 "Straddle": "Buy (or sell) a call and a put at the same strike. Profits from a big move (buy) or no move (sell).",
 "Strangle": "Call and put at different (OTM) strikes. Cheaper than a straddle but needs a bigger move.",
 "Spread": "Buy one option and sell another to cap both cost and profit (bull call, bear put, iron condor).",
 "Payoff at expiry": "Profit or loss of the combined position at expiry for each possible stock price, per the legs you enter.",
 "Breakeven": "Stock price at expiry where the strategy makes neither profit nor loss.",
 "IV smile": "IV plotted across strikes. A steeper left side means the market pays up for downside protection.",
}

HELP = {  # label prefix -> tooltip (applied automatically to every widget with that label)
 "Market (M)": "CANSLIM 'M': is the overall market in a confirmed uptrend? Buying leaders works far better when it is.",
 "Nifty 50": "Latest index level and distance from its 52-week high.",
 "Distribution days": "Heavy-volume down days in the last 25 sessions. 5+ often precedes market weakness.",
 "Rankable stocks": "Stocks with enough history and liquidity to receive an RS rank.",
 "As of": "Date of the last price bar used in all calculations.",
 "Price": "Last close.",
 "RS (pro / v2)": "Relative Strength rank 1-99 vs the Nifty 500 using 3M 40% / 6M 35% / 12M 25% weights. Two scripts compute it slightly differently.",
 "CANSLIM": "Letters passed out of 7: Current earnings, Annual earnings, New highs, Supply/demand, Leader, Institutions, Market. '?' = not yet verified.",
 "Status": "Entry state: BUY ZONE (within 5% of pivot), BREAKOUT, EXTENDED (too far above pivot), or WATCH.",
 "Stop 8% / ATR": "Two stop-loss levels: 8% below price, and an ATR-volatility-based stop.",
 "Size for 1% risk": "Position size (as % of portfolio) so that hitting the stop loses 1% of the portfolio.",
 "Value": "Current market value of holdings.", "Invested": "Total cost of holdings.",
 "Total P&L": "Value minus invested amount, with % return.", "Today": "Change in portfolio value since yesterday's close.",
 "Min CANSLIM score": "Only show stocks passing at least this many of the 7 CANSLIM letters.",
 "Min Relative Strength": "Only show stocks with RS rank at or above this (80+ = market leaders).",
 "Base pattern": "Shown only when a base is really there: cup with handle, double bottom, flat base or high tight flag, with every rule passing and price near the pivot. Otherwise 'No base'.",
 "Base quality": "Valid = every required rule passed, price between 15% below the pivot and +5% above it, in a stage-2 uptrend. None = no base.",
 "Breakout stage": "Forming (>5% below pivot), Near pivot (0-5% below), Breakout on volume or unconfirmed (0-5% above), Post-breakout, or No base.",
 "Breakout volume": "Require volume at least 1.4x average, the usual confirmation of a real breakout.",
 "Pass leader gates": "Passes RS, trend-template and not-extended gates.",
 "In buy zone": "Price within 5% above the 50-day pivot.",
 "Industry": "Filter by industry group.", "Search symbol": "Type part of a ticker.",
 "Rank by": "Sort order of the results table.",
 "Top leaders by RS to fetch": "How many top leaders get their C/A/I fundamentals fetched (slow: ~1 call per stock).",
 "Revenue (₹ cr)": "Total sales in ₹ crore (1 crore = 10 million).", "Operating margin": "Operating profit ÷ revenue.",
 "Net margin": "Net profit ÷ revenue.", "Free cash flow": "Operating cash flow minus capex: cash left for owners.",
 "Institutions (FII + DII)": "Share of the company held by foreign + domestic institutions. Rising over quarters is bullish.",
 "FIIs": "Foreign institutional investors' holding %.", "DIIs": "Domestic institutions (mutual funds, insurers, banks) holding %.",
 "Promoters": "Founders' / controlling group's holding %.",
 "Underlying": "NSE stock or index symbol (e.g. RELIANCE, NIFTY, BANKNIFTY). US tickers work via Yahoo.",
 "Spot": "Current price of the underlying.", "PCR": TERMS["PCR (Put-Call Ratio)"], "Max pain": TERMS["Max pain"],
 "ATM IV": TERMS["Implied Volatility (IV)"], "Implied move": TERMS["Implied move (±)"],
 "Resistance": TERMS["Resistance (max CE OI)"], "Support": TERMS["Support (max PE OI)"],
 "Expiry": TERMS["Expiry"], "Lot size": TERMS["Lot size"], "Strategy": TERMS["Spread"],
 "Strikes around ATM": "How many strikes to show on each side of the at-the-money strike.",
 "Net premium": "Cash you pay (debit) or receive (credit) to open the position, before charges.",
 "Max profit": "Best P&L at expiry within ±15% of spot. 'Unlimited' strategies are capped by this range.",
 "Max loss": "Worst P&L at expiry within ±15% of spot.", "Breakeven": TERMS["Breakeven"],
 "USD/INR": "Rupees per US dollar. A weaker rupee lifts rupee prices of gold, silver and crude.",
 "Gain": "Value today minus total invested.", "XIRR": "Annualised return of the SIP cash flows (monthly buys, final value today).",
 "Value today": "Units accumulated × latest NAV.", "Monthly SIP": "Amount invested on the first trading day of each month.",
 "US 10Y yield": "Benchmark US Treasury yield; drives global bond pricing and equity valuations.",
 "US 2Y yield": "Short-term Treasury yield; tracks expected Fed policy rate.",
 "Current yield": "Annual coupon ÷ current price. Ignores gain/loss at maturity.",
 "Macaulay duration": "Average time (years) to receive the bond's cash flows.",
 "Modified duration": "Approx. % price change for a 1% move in yield.",
 "Convexity": "Curvature correction to duration; higher = more cushion when yields move a lot.",
 "Coupon": "Annual interest as % of face value.", "Face value": "Amount repaid at maturity.",
 "Yield (YTM)": "Yield to maturity: annual return if bought at this price and held to maturity.",
 "Years to maturity": "Time left until the bond repays face value.", "Search fund": "Type part of the scheme name; 'Direct - Growth' plans have the cleanest history.",
 "Chart type": "Candlestick shows open/high/low/close per day; Line shows closing prices only.",
 "Moving averages": "DMA = simple moving average of closing prices. 50/150/200-day are the classic trend lines: price above all three, with 50 > 150 > 200, is an uptrend.",
 "Range": "How much history to display.",
 "Breadth": "Share of Nifty 500 stocks above their moving average / near highs. Healthy rallies are broad.",
 "Near 52w high": "Share of stocks within 2% of their 52-week high.",
 "Advancers": "Stocks up vs down on the last session.",
 "Companies": "Number of companies in the selected industry / filter.",
 "Median PE": "Middle price-to-earnings multiple of the group: what the typical peer trades at.",
 "Median ROE": "Middle return on equity of the group: how profitably the typical peer uses shareholder money.",
 "Median 3M": "Middle 3-month price return of the group.",
 "You pay today": "Discounted price for the maturity value you chose.",
 "Profit at maturity": "Maturity value minus what you pay today.",
 "Effective annual return": "Compounded annual return implied by the discount, usually slightly above the quoted yield.",
 "Post-tax return": "Yield after tax at your slab (interest on T-bills and G-Secs is taxed at slab).",
 "Show Greeks": "Add Delta, Gamma, Theta, Vega (Black-Scholes, 7% rate, no dividends).",
}
_HK = sorted(HELP, key=len, reverse=True)


def help_for(label):
    if not isinstance(label, str):
        return None
    low = label.lower().lstrip("📈📊 ")
    return next((HELP[k] for k in _HK if low.startswith(k.lower())), None)


def patch_help():
    """Add a (?) tooltip to every metric / slider / checkbox / select ... whose label is in HELP."""
    if getattr(DeltaGenerator, "_help_patched", False):
        return
    for name in ("metric", "slider", "checkbox", "multiselect", "selectbox", "number_input", "text_input", "toggle", "radio", "segmented_control"):
        orig = getattr(DeltaGenerator, name)

        def w(self, *a, _o=orig, **k):
            label = a[0] if a else k.get("label", "")
            if k.get("help") is None and (h := help_for(label)):
                k["help"] = h
            return _o(self, *a, **k)
        setattr(DeltaGenerator, name, w)
        setattr(st, name, getattr(st._main, name))
    DeltaGenerator._help_patched = True


def hdr(title, *terms):
    """Section heading with an ℹ️ popover explaining the listed terms."""
    c1, c2 = st.columns([14, 1])
    c1.subheader(title)
    if terms:
        with c2.popover("ℹ️"):
            for t in terms:
                st.markdown(f"**{t}**  \n{TERMS.get(t, HELP.get(t, ''))}")


# ============================== design ==============================
GEEK_CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=JetBrains+Mono:wght@400;700;800&display=swap');
.stApp { background:
   linear-gradient(rgba(38,166,154,.05) 1px, transparent 1px) 0 0/46px 46px,
   linear-gradient(90deg, rgba(124,77,255,.05) 1px, transparent 1px) 0 0/46px 46px,
   radial-gradient(1200px 600px at 10% -10%, #12302f 0%, transparent 60%),
   radial-gradient(900px 500px at 100% 0%, #2a1a4a 0%, transparent 55%), #080c14;
   background-attachment: fixed; animation: gridmove 30s linear infinite; }
@keyframes gridmove { to { background-position: 46px 46px, -46px 46px, 0 0, 0 0, 0 0; } }
[data-testid="stMetricValue"], [data-testid="stDataFrame"], code, .tk, .typed { font-family: 'JetBrains Mono', monospace !important; }
.typed { font-size: 2.1rem; font-weight: 800; color: #e6edf3; text-shadow: 0 0 14px rgba(38,166,154,.7);
         display: inline-block; overflow: hidden; white-space: nowrap; width: 0; border-right: 3px solid #26a69a;
         animation: typing 2.2s steps(20) .2s forwards, caret .8s step-end infinite; }
@keyframes typing { to { width: 20ch; } }
@keyframes caret { 50% { border-color: transparent; } }
.hero p { font-family: 'JetBrains Mono', monospace; font-size: .8rem; letter-spacing: .5px; }
.live { display:inline-block; width:8px; height:8px; border-radius:50%; background:#26a69a; margin-right:8px;
        box-shadow:0 0 0 0 rgba(38,166,154,.7); animation: pulse 1.6s infinite; }
@keyframes pulse { 70% { box-shadow: 0 0 0 9px rgba(38,166,154,0); } 100% { box-shadow: 0 0 0 0 rgba(38,166,154,0); } }
@keyframes fadeup { from { opacity: 0; transform: translateY(10px); } to { opacity: 1; transform: none; } }
[data-testid="stMetric"], [data-testid="stExpander"], .news, [data-testid="stDataFrame"], [data-testid="stPlotlyChart"] {
   animation: fadeup .55s ease both; }
[data-testid="stMetric"]:hover { box-shadow: 0 0 0 1px #26a69a, 0 0 26px rgba(38,166,154,.35); }
.ticker { overflow: hidden; white-space: nowrap; margin: 4px 0 12px; border-top: 1px solid rgba(38,166,154,.35);
          border-bottom: 1px solid rgba(124,77,255,.35); background: rgba(255,255,255,.02); }
.ticker > div { display: inline-block; padding: 7px 0; animation: marquee 55s linear infinite; }
.ticker:hover > div { animation-play-state: paused; }
@keyframes marquee { to { transform: translateX(-50%); } }
.tk { margin-right: 34px; font-size: .82rem; color: #b6c2d1; } .tk b { color: #e6edf3; }
.tk i { font-style: normal; font-weight: 700; } .up { color: #26a69a; } .dn { color: #ef5350; }
.stButton > button[kind="primary"], button[data-baseweb="tab"][aria-selected="true"] { box-shadow: 0 0 18px rgba(124,77,255,.35); }
@media (prefers-reduced-motion: reduce) { * { animation: none !important; } .typed { width: 20ch; } }
</style>
"""

TICKS = {"^NSEI": "NIFTY", "^NSEBANK": "BANKNIFTY", "^BSESN": "SENSEX", "INR=X": "USD/INR", "GC=F": "GOLD",
         "SI=F": "SILVER", "CL=F": "CRUDE", "BZ=F": "BRENT", "^TNX": "US10Y", "BTC-USD": "BTC"}


def setup():
    patch_help()
    st.markdown(GEEK_CSS, unsafe_allow_html=True)


def hero():
    st.markdown('<div class="hero"><div class="typed">&gt; nifty500.terminal</div>'
                '<p><span class="live"></span>LIVE · CANSLIM · BASES · F&amp;O · COMMODITIES · FUNDS · BONDS</p></div>',
                unsafe_allow_html=True)


@st.cache_data(ttl=120, show_spinner=False)
def ticker_data():
    import yfinance as yf
    c = yf.download(list(TICKS), period="5d", auto_adjust=True, progress=False)["Close"].ffill()
    return {t: (float(c[t].iloc[-1]), float(c[t].iloc[-2])) for t in c.columns if c[t].notna().sum() >= 2}


def ticker_bar():
    try:
        d = ticker_data()
    except Exception:
        return
    items = "".join(f'<span class="tk">{TICKS[t]} <b>{p:,.2f}</b> <i class="{"up" if p >= q else "dn"}">'
                    f'{"▲" if p >= q else "▼"}{(p / q - 1) * 100:+.2f}%</i></span>' for t, (p, q) in d.items())
    st.markdown(f'<div class="ticker"><div>{items}{items}</div></div>', unsafe_allow_html=True)


# ============================== data: NSE (primary) / Yahoo (fallback) ==============================
NSE_H = {"User-Agent": UA, "Accept": "application/json, text/plain, */*", "Accept-Language": "en-US,en;q=0.9",
         "Referer": "https://www.nseindia.com/option-chain"}


@st.cache_data(ttl=60, show_spinner=False)
def nse_json(path, symbol):
    s = requests.Session()
    s.headers.update(NSE_H)
    s.get("https://www.nseindia.com", timeout=15)
    s.get("https://www.nseindia.com/option-chain", timeout=15)          # sets the cookies NSE requires
    r = s.get(f"https://www.nseindia.com/api/{path}", params={"symbol": symbol}, timeout=20)
    r.raise_for_status()
    return r.json()


def parse_nse_chain(js):
    rec = js["records"]
    rows = []
    for d in rec["data"]:
        for side in ("CE", "PE"):
            x = d.get(side)
            if x:
                rows.append(dict(expiry=d["expiryDate"], strike=float(d["strikePrice"]), side=side,
                                 oi=x.get("openInterest", 0), doi=x.get("changeinOpenInterest", 0),
                                 vol=x.get("totalTradedVolume", 0), iv=x.get("impliedVolatility", 0),
                                 ltp=x.get("lastPrice", 0)))
    return dict(spot=float(rec["underlyingValue"]), expiries=list(rec["expiryDates"]), df=pd.DataFrame(rows),
                ts=rec.get("timestamp", ""), src="NSE")


def parse_fut(js):
    rows = []
    for s in js.get("stocks", []):
        m = s.get("metadata", {})
        if "Futures" in m.get("instrumentType", ""):
            ti = s.get("marketDeptOrderBook", {}).get("tradeInfo", {})
            rows.append(dict(expiry=m["expiryDate"], ltp=float(m["lastPrice"]), chg_pct=float(m.get("pChange") or 0),
                             vol=m.get("numberOfContractsTraded", 0), oi=ti.get("openInterest", 0),
                             doi=ti.get("changeinOpenInterest", 0), lot=ti.get("marketLot", np.nan),
                             spot=float(s.get("underlyingValue") or np.nan)))
    return pd.DataFrame(rows)


@st.cache_data(ttl=120, show_spinner=False)
def yahoo_chain(sym):
    import yfinance as yf
    t = yf.Ticker(sym)
    rows = []
    for e in t.options[:4]:
        oc = t.option_chain(e)
        ex = datetime.strptime(e, "%Y-%m-%d").strftime("%d-%b-%Y")
        for side, d in (("CE", oc.calls), ("PE", oc.puts)):
            for _, r in d.iterrows():
                rows.append(dict(expiry=ex, strike=float(r["strike"]), side=side, oi=r.get("openInterest") or 0, doi=0,
                                 vol=r.get("volume") or 0, iv=(r.get("impliedVolatility") or 0) * 100, ltp=r.get("lastPrice") or 0))
    if not rows:
        raise ValueError("no options on Yahoo")
    spot = float(t.fast_info["last_price"])
    return dict(spot=spot, expiries=sorted({r["expiry"] for r in rows}, key=lambda x: datetime.strptime(x, "%d-%b-%Y")),
                df=pd.DataFrame(rows), ts="Yahoo (delayed)", src="Yahoo")


# ============================== analytics ==============================
_erf = np.vectorize(math.erf)
N = lambda x: 0.5 * (1 + _erf(np.asarray(x, float) / np.sqrt(2)))


def days_to(exp):
    return max((datetime.strptime(exp, "%d-%b-%Y").date() - date.today()).days, 0)


def greeks(S, K, T, iv_pct, side, r=0.07):
    K = np.asarray(K, float)
    sig = np.where(np.asarray(iv_pct, float) > 0, np.asarray(iv_pct, float) / 100, np.nan)
    T = max(T, 1 / 365)
    d1 = (np.log(S / K) + (r + sig ** 2 / 2) * T) / (sig * np.sqrt(T))
    d2 = d1 - sig * np.sqrt(T)
    pdf = np.exp(-d1 ** 2 / 2) / np.sqrt(2 * np.pi)
    delta = N(d1) if side == "CE" else N(d1) - 1
    base = -S * pdf * sig / (2 * np.sqrt(T))
    theta = (base - r * K * np.exp(-r * T) * N(d2)) / 365 if side == "CE" else (base + r * K * np.exp(-r * T) * N(-d2)) / 365
    return delta, pdf / (S * sig * np.sqrt(T)), theta, S * pdf * np.sqrt(T) / 100


def wide(df, expiry):
    d = df[df["expiry"] == expiry]
    w = d.pivot_table(index="strike", columns="side", values=["oi", "doi", "vol", "iv", "ltp"], aggfunc="first")
    w.columns = [f"{s}_{m}" for m, s in w.columns]
    for s in ("CE", "PE"):
        for m in ("oi", "doi", "vol", "iv", "ltp"):
            if f"{s}_{m}" not in w:
                w[f"{s}_{m}"] = 0.0
    return w.reset_index().fillna(0)


def analytics(w, spot):
    k = w["strike"].values
    pain = [(np.maximum(x - k, 0) * w["CE_oi"].values).sum() + (np.maximum(k - x, 0) * w["PE_oi"].values).sum() for x in k]
    atm = k[np.abs(k - spot).argmin()]
    r = w[w["strike"] == atm].iloc[0]
    ivs = [x for x in (r["CE_iv"], r["PE_iv"]) if x > 0]
    straddle = r["CE_ltp"] + r["PE_ltp"]
    return dict(pcr=w["PE_oi"].sum() / max(w["CE_oi"].sum(), 1), max_pain=float(k[int(np.argmin(pain))]), atm=float(atm),
                atm_iv=float(np.mean(ivs)) if ivs else np.nan, straddle=float(straddle), move=float(straddle / spot * 100),
                res=float(k[w["CE_oi"].values.argmax()]), sup=float(k[w["PE_oi"].values.argmax()]))


def buildup(chg, doi):
    if doi > 0:
        return "Long buildup" if chg >= 0 else "Short buildup"
    return "Short covering" if chg >= 0 else "Long unwinding"


# ============================== shared price chart (candlestick / line + DMAs) ==============================
RANGES = {"3M": 63, "6M": 126, "1Y": 252, "2Y": 504, "Max": 10 ** 6}
DMA_COL = {10: "#90caf9", 20: "#80cbc4", 50: "#ffb74d", 100: "#f06292", 150: "#64b5f6", 200: "#ba68c8"}


@st.cache_data(ttl=900, show_spinner=False)
def get_ohlc(ticker, period="3y"):
    import yfinance as yf
    d = yf.Ticker(ticker).history(period=period, auto_adjust=True)
    if d is None or d.empty:
        return None
    d.index = pd.to_datetime(d.index).tz_localize(None).normalize()
    return d[["Open", "High", "Low", "Close", "Volume"]].dropna(subset=["Close"])


def build_price_fig(df, kind, dmas, days, title="", extra=None):
    from plotly.subplots import make_subplots
    d = df.copy()
    for n in dmas:
        d[f"SMA{n}"] = d["Close"].rolling(n).mean()      # computed on full history, then sliced
    d = d.iloc[-days:]
    fig = make_subplots(rows=2, cols=1, shared_xaxes=True, row_heights=[0.76, 0.24], vertical_spacing=0.03)
    if kind == "Candlestick":
        fig.add_trace(go.Candlestick(x=d.index, open=d["Open"], high=d["High"], low=d["Low"], close=d["Close"], name=title or "Price",
                                     increasing_line_color="#26a69a", decreasing_line_color="#ef5350"), 1, 1)
    else:
        fig.add_trace(go.Scatter(x=d.index, y=d["Close"], name=title or "Close", line=dict(color="#26a69a", width=2)), 1, 1)
    for n in dmas:
        fig.add_trace(go.Scatter(x=d.index, y=d[f"SMA{n}"], name=f"{n}DMA", line=dict(width=1.3, color=DMA_COL.get(n))), 1, 1)
    if d["Volume"].fillna(0).sum() > 0:
        fig.add_trace(go.Bar(x=d.index, y=d["Volume"], showlegend=False,
                             marker_color=np.where(d["Close"] >= d["Open"], "#26a69a", "#ef5350")), 2, 1)
    if extra:
        extra(fig)
    fig.update_layout(template="plotly_dark+cool", height=620, xaxis_rangeslider_visible=False,
                      margin=dict(l=10, r=10, t=30, b=10), legend=dict(orientation="h", y=1.05), hovermode="x unified")
    fig.update_xaxes(rangebreaks=[dict(bounds=["sat", "mon"])])
    return fig


def chart_pro(df, title, key, extra=None, kind="Candlestick", rng="1Y"):
    """Chart with a candlestick/line switch, selectable DMAs and range. Use anywhere a price chart is shown."""
    if df is None or len(df) < 30:
        st.warning(f"No price history for {title}.")
        return
    c1, c2, c3 = st.columns([1.3, 3, 1.2])
    k = c1.segmented_control("Chart type", ["Candlestick", "Line"], default=kind, key=f"{key}_k") or kind
    dm = c2.multiselect("Moving averages (DMA)", list(DMA_COL), default=[50, 150, 200], key=f"{key}_d")
    r = c3.selectbox("Range", list(RANGES), index=list(RANGES).index(rng), key=f"{key}_r")
    st.plotly_chart(build_price_fig(df, k, dm, RANGES[r], title, extra), width="stretch", key=f"{key}_fig")


# ============================== charts ==============================
def _lay(f, h=340):
    f.update_layout(template="plotly_dark+cool", height=h, margin=dict(l=10, r=10, t=50, b=10), legend_title="")
    return f


def oi_charts(w, spot, a):
    c1, c2 = st.columns(2)
    f = go.Figure([go.Bar(x=w["strike"], y=w["CE_oi"], name="Call OI (resistance)", marker_color="#ef5350"),
                   go.Bar(x=w["strike"], y=w["PE_oi"], name="Put OI (support)", marker_color="#26a69a")])
    f.add_vline(x=spot, line_dash="dot", line_color="#fff", annotation_text=f"Spot {spot:,.1f}")
    f.add_vline(x=a["max_pain"], line_dash="dash", line_color="#ffb74d", annotation_text="Max pain", annotation_position="bottom")
    f.update_layout(barmode="group", title="Open interest by strike")
    c1.plotly_chart(_lay(f), width="stretch")
    g = go.Figure([go.Bar(x=w["strike"], y=w["CE_doi"], name="Call ΔOI", marker_color="#ef5350"),
                   go.Bar(x=w["strike"], y=w["PE_doi"], name="Put ΔOI", marker_color="#26a69a")])
    g.update_layout(barmode="group", title="Change in OI by strike")
    c2.plotly_chart(_lay(g), width="stretch")
    nz = w[(w["CE_iv"] > 0) | (w["PE_iv"] > 0)]
    h = go.Figure([go.Scatter(x=nz["strike"], y=nz["CE_iv"].replace(0, np.nan), name="Call IV", mode="lines+markers"),
                   go.Scatter(x=nz["strike"], y=nz["PE_iv"].replace(0, np.nan), name="Put IV", mode="lines+markers")])
    h.add_vline(x=spot, line_dash="dot", line_color="#fff")
    h.update_layout(title="IV smile (%)")
    st.plotly_chart(_lay(h), width="stretch")


def chain_table(w, spot, atm, n, greeks_on, T):
    k = w["strike"].values
    i = int(np.abs(k - atm).argmin())
    v = w.iloc[max(i - n, 0): i + n + 1].copy()
    t = pd.DataFrame({"CE OI": v["CE_oi"], "CE ΔOI": v["CE_doi"], "CE Vol": v["CE_vol"], "CE IV": v["CE_iv"], "CE LTP": v["CE_ltp"]})
    if greeks_on:
        cd, cg, ct, cv = greeks(spot, v["strike"], T, v["CE_iv"], "CE")
        pdl, _, pt, _ = greeks(spot, v["strike"], T, v["PE_iv"], "PE")
        t["CE Δ"], t["CE Γ"], t["CE Θ"], t["Vega"] = cd, cg, ct, cv
    t["Strike"] = v["strike"]
    t[" "] = np.where(v["strike"] == atm, "ATM", "")
    t["PE LTP"], t["PE IV"], t["PE Vol"], t["PE ΔOI"], t["PE OI"] = v["PE_ltp"], v["PE_iv"], v["PE_vol"], v["PE_doi"], v["PE_oi"]
    if greeks_on:
        t["PE Δ"], t["PE Θ"] = pdl, pt
    mx = float(max(v["CE_oi"].max(), v["PE_oi"].max(), 1))
    cfg = {"CE OI": st.column_config.ProgressColumn(max_value=mx, format="%d"),
           "PE OI": st.column_config.ProgressColumn(max_value=mx, format="%d"),
           "Strike": st.column_config.NumberColumn(format="%.1f"),
           "CE IV": st.column_config.NumberColumn(format="%.1f"), "PE IV": st.column_config.NumberColumn(format="%.1f")}
    for c in ("CE Δ", "PE Δ", "CE Γ"):
        cfg[c] = st.column_config.NumberColumn(format="%.3f")
    for c in ("CE Θ", "PE Θ", "Vega"):
        cfg[c] = st.column_config.NumberColumn(format="%.2f")
    st.dataframe(t, hide_index=True, width="stretch", height=min(700, 36 * len(t) + 40), column_config=cfg)


def payoff_view(w, spot, a, lot_default, expiry):
    hdr("Payoff builder", "Payoff at expiry", "Breakeven", "Straddle", "Strangle", "Spread")
    k = list(w["strike"])
    i = k.index(a["atm"])
    at = lambda o: k[min(max(i + o, 0), len(k) - 1)]
    ltp = lambda s, side: float(w.loc[w["strike"] == s, f"{side}_ltp"].iloc[0])
    P = {"Long call": [("Buy", "CE", 0)], "Long put": [("Buy", "PE", 0)],
         "Long straddle": [("Buy", "CE", 0), ("Buy", "PE", 0)], "Short straddle": [("Sell", "CE", 0), ("Sell", "PE", 0)],
         "Long strangle": [("Buy", "CE", 2), ("Buy", "PE", -2)],
         "Bull call spread": [("Buy", "CE", 0), ("Sell", "CE", 2)], "Bear put spread": [("Buy", "PE", 0), ("Sell", "PE", -2)],
         "Iron condor": [("Sell", "CE", 2), ("Buy", "CE", 4), ("Sell", "PE", -2), ("Buy", "PE", -4)]}
    c1, c2 = st.columns([2, 1])
    name = c1.selectbox("Strategy", list(P), key="fo_strat")
    lot = c2.number_input("Lot size", 1, 100000, int(lot_default or 1), key="fo_lot")
    legs = pd.DataFrame([dict(Side=s, Type=t, Strike=at(o), Premium=ltp(at(o), t), Lots=1) for s, t, o in P[name]])
    ed = st.data_editor(legs, num_rows="dynamic", width="stretch", key=f"legs_{name}_{expiry}",
                        column_config={"Side": st.column_config.SelectboxColumn(options=["Buy", "Sell"]),
                                       "Type": st.column_config.SelectboxColumn(options=["CE", "PE"])})
    ed = ed.dropna()
    if ed.empty:
        return
    S = np.linspace(spot * .85, spot * 1.15, 301)
    pnl = np.zeros_like(S)
    for _, r in ed.iterrows():
        sign = 1 if r["Side"] == "Buy" else -1
        intr = np.maximum(S - r["Strike"], 0) if r["Type"] == "CE" else np.maximum(r["Strike"] - S, 0)
        pnl += sign * r["Lots"] * lot * (intr - r["Premium"])
    be = [round(float(S[j] - pnl[j] * (S[j + 1] - S[j]) / (pnl[j + 1] - pnl[j])), 1)
          for j in range(len(S) - 1) if pnl[j] * pnl[j + 1] < 0]
    net = sum((1 if r["Side"] == "Buy" else -1) * r["Premium"] * r["Lots"] * lot for _, r in ed.iterrows())
    m = st.columns(4)
    m[0].metric("Net premium", f"₹{-net:+,.0f}", "credit" if net < 0 else "debit", delta_color="off")
    m[1].metric("Max profit (±15% range)", f"₹{pnl.max():,.0f}")
    m[2].metric("Max loss (±15% range)", f"₹{pnl.min():,.0f}")
    m[3].metric("Breakeven(s)", ", ".join(f"{b:,.0f}" for b in be) or "none")
    f = go.Figure([go.Scatter(x=S, y=np.where(pnl >= 0, pnl, 0), fill="tozeroy", line_color="#26a69a", name="Profit"),
                   go.Scatter(x=S, y=np.where(pnl < 0, pnl, 0), fill="tozeroy", line_color="#ef5350", name="Loss")])
    f.add_vline(x=spot, line_dash="dot", line_color="#fff", annotation_text="Spot")
    f.update_layout(title=f"{name}: P&L at expiry (₹)", xaxis_title="Underlying at expiry")
    st.plotly_chart(_lay(f, 380), width="stretch")
    st.caption("Uses last traded premiums, ignores brokerage/taxes and early exit. Educational, not advice.")


def futures_view(fut, spot):
    hdr("Futures contracts", "Futures basis", "Cost of carry (annualised)", "Long buildup", "Short buildup",
        "Short covering", "Long unwinding", "Open Interest (OI)", "Lot size")
    if fut is None or fut.empty:
        st.info("No futures data (NSE unreachable, or this underlying has no futures).")
        return
    f = fut.copy()
    f["days"] = f["expiry"].map(days_to)
    sp = f["spot"].fillna(spot)
    f["basis"] = f["ltp"] - sp
    f["carry"] = np.where(f["days"] > 0, f["basis"] / sp * 365 / f["days"].clip(lower=1) * 100, np.nan)
    f["signal"] = [buildup(c, d) for c, d in zip(f["chg_pct"], f["doi"])]
    out = f.rename(columns={"expiry": "Expiry", "ltp": "Price", "chg_pct": "Chg %", "basis": "Basis", "carry": "Carry % p.a.",
                            "oi": "OI", "doi": "ΔOI", "vol": "Volume", "lot": "Lot", "days": "Days", "signal": "Signal"})
    st.dataframe(out[["Expiry", "Days", "Price", "Chg %", "Basis", "Carry % p.a.", "OI", "ΔOI", "Volume", "Lot", "Signal"]],
                 hide_index=True, width="stretch",
                 column_config={c: st.column_config.NumberColumn(format="%.2f") for c in ("Price", "Chg %", "Basis", "Carry % p.a.")})
    c1, c2 = st.columns(2)
    c1.plotly_chart(_lay(px.bar(f, x="expiry", y="oi", template="plotly_dark+cool", title="Open interest by expiry")), width="stretch")
    c2.plotly_chart(_lay(px.bar(f, x="expiry", y="basis", template="plotly_dark+cool", title="Basis (futures - spot)")), width="stretch")


def terminal_tab(selected=None):
    c1, c2 = st.columns([2, 1])
    sym = c1.text_input("Underlying (NSE symbol or index)", value=(selected or "").replace(".NS", "") or "NIFTY",
                        key="fo_sym").strip().upper()
    if not sym:
        return
    chain, fut, errs = None, None, []
    with st.spinner(f"Loading {sym} derivatives..."):
        try:
            chain = parse_nse_chain(nse_json("option-chain-indices" if sym in INDICES else "option-chain-equities", sym))
        except Exception as e:
            errs.append(f"NSE option chain: {type(e).__name__}")
        try:
            fut = parse_fut(nse_json("quote-derivative", sym))
        except Exception as e:
            errs.append(f"NSE futures: {type(e).__name__}")
        if chain is None:
            try:
                chain = yahoo_chain(sym)
            except Exception:
                pass
    if chain is None or chain["df"].empty:
        st.error("Could not load an option chain. NSE often blocks cloud servers (Streamlit Cloud); run the app on your own "
                 "PC for Indian F&O, or try a US ticker like AAPL (Yahoo). Details: " + "; ".join(errs))
        return
    spot = chain["spot"]
    idx_map = {"NIFTY": "^NSEI", "BANKNIFTY": "^NSEBANK"}
    with st.expander(f"📈 {sym} chart"):
        chart_pro(get_ohlc(sym if chain["src"] == "Yahoo" else idx_map.get(sym, sym + ".NS")), sym, key="fo_chart")
    expiry = c2.selectbox("Expiry", chain["expiries"], key="fo_exp")
    w = wide(chain["df"], expiry)
    if w.empty:
        st.warning("No contracts for this expiry.")
        return
    a = analytics(w, spot)
    T = days_to(expiry) / 365
    m = st.columns(7)
    m[0].metric("Spot", f"{spot:,.2f}")
    m[1].metric("PCR (OI)", f"{a['pcr']:.2f}", "bullish" if a["pcr"] > 1.2 else "bearish" if a["pcr"] < .7 else "neutral", delta_color="off")
    m[2].metric("Max pain", f"{a['max_pain']:,.0f}")
    m[3].metric("ATM IV", f"{a['atm_iv']:.1f}%" if a["atm_iv"] == a["atm_iv"] else "n/a")
    m[4].metric("Implied move (±)", f"{a['move']:.1f}%", f"to {expiry}", delta_color="off")
    m[5].metric("Resistance (max CE OI)", f"{a['res']:,.0f}")
    m[6].metric("Support (max PE OI)", f"{a['sup']:,.0f}")
    st.caption(f"Source: {chain['src']} · {chain['ts']} · {days_to(expiry)} days to expiry")
    t1, t2, t3, t4 = st.tabs(["Option chain", "OI analysis", "Futures", "Payoff builder"])
    with t1:
        hdr("Option chain", "Open Interest (OI)", "Change in OI (ΔOI)", "Implied Volatility (IV)", "LTP / premium", "ATM / ITM / OTM",
            "Delta", "Gamma", "Theta", "Vega")
        n = st.slider("Strikes around ATM", 3, 40, 12, key="fo_n")
        chain_table(w, spot, a["atm"], n, st.toggle("Show Greeks", False, key="fo_g"), T)
    with t2:
        hdr("OI analysis", "PCR (Put-Call Ratio)", "Max pain", "Support (max PE OI)", "Resistance (max CE OI)", "IV smile")
        oi_charts(w, spot, a)
    with t3:
        futures_view(fut, spot)
    with t4:
        lot = fut["lot"].dropna().iloc[0] if fut is not None and not fut.empty and fut["lot"].notna().any() else 1
        payoff_view(w, spot, a, lot, expiry)


# ============================== guide ==============================
def guide_tab():
    st.markdown("Hover the **(?)** next to any label for a one-line explanation, and click **ℹ️** beside section titles "
                "for term definitions.")
    with st.expander("🚀 Quick start", expanded=True):
        st.markdown("""
1. **Sidebar → Load / refresh Nifty 500 data** (a few minutes the first time). Portfolios, Research, Terminal, Markets and this guide work without it.
2. **Screener**: set filters in the sidebar (score, RS, base pattern, breakout stage). Click a row, then open **Stock detail**.
3. **Fetch C/A/I for top leaders** verifies earnings and institutional letters. Until then the score is capped at 4/7.
4. **Research**: financial statements (₹ crore), institutional ownership trend, news.
5. **Terminal (F&O)**: option chain, OI analysis, futures, payoff builder.
6. **Markets**: commodities, mutual funds (NAV, returns, SIP), bonds (yield curve, bond calculator).
""")
    with st.expander("📊 CANSLIM in one screen"):
        st.markdown("""
| Letter | Meaning | Passes when |
|---|---|---|
| **C** | Current quarterly earnings | EPS growth strong and accelerating |
| **A** | Annual earnings | Multi-year EPS growth with healthy ROE |
| **N** | New highs / new product | Price near 52-week high |
| **S** | Supply & demand | Up-volume exceeds down-volume |
| **L** | Leader | RS rank high (80+) vs the market |
| **I** | Institutional sponsorship | Funds hold it and are adding |
| **M** | Market direction | Index in a confirmed uptrend |

**RS** ranks 1-99 using 3M 40% / 6M 35% / 12M 25% weighted returns. **Status**: *BUY ZONE* within 5% of the pivot, *BREAKOUT* above pivot on volume, *EXTENDED* too far above to chase.
""")
    with st.expander("📐 Base patterns"):
        st.markdown("""
- **Cup with handle**: rounded U-shaped correction then a small pullback; pivot = handle high.
- **Double bottom**: W shape; pivot = the middle peak.
- **Flat base**: tight sideways box (< ~15% deep) after an advance.
- **High tight flag**: stock doubles in weeks then pauses shallowly.
- **Strict mode:** a base is shown only if every required rule passes, price is between 15% below the pivot and +5% above it, no new high has printed above the base top since it formed, and the stock is in a stage-2 uptrend (above a rising 200-day average, within 15% of its 52-week high). Otherwise the screener says **No base**, and the Stock detail tab lists the closest candidate and why it was rejected.
- A pattern whose pivot is already well below price is **finished**: it is not shown as a base.
""")
    with st.expander("🧮 Options & futures glossary"):
        st.table(pd.DataFrame({"Term": list(TERMS), "Meaning": list(TERMS.values())}))
    with st.expander("🛢️ Markets glossary"):
        st.markdown("""
- **Commodity futures (Yahoo)**: global benchmark contracts (COMEX/NYMEX), priced in US dollars. Gold/silver are also shown in approximate ₹ (excludes import duty and GST).
- **NAV**: net asset value per unit of a mutual fund. **CAGR**: compounded annual growth rate. **XIRR**: annualised return for irregular cash flows such as SIPs.
- **Volatility / max drawdown / Sharpe**: annualised standard deviation of returns / worst peak-to-trough fall / excess return per unit of risk (risk-free 6.5%).
- **Yield / YTM**: annual return if a bond is held to maturity. Prices fall when yields rise.
- **Duration**: sensitivity of bond price to yields (a 5-year duration ≈ 5% price change per 1% yield move). **Convexity**: curvature correction to that estimate.
- **Yield curve**: yields across maturities. 10Y minus 2Y below zero (inversion) has historically preceded slowdowns.
""")
    with st.expander("⚠️ Data sources & limits"):
        st.markdown("""
- Prices/fundamentals: Yahoo Finance (delayed, sometimes patchy for Indian stocks). Ownership: screener.in. Options/futures: NSE (often blocked on cloud servers; works best locally). Funds: mfapi.in. US yields and India 10Y (monthly): FRED. News: Google News.
- Portfolios are saved to `portfolios.json`; on Streamlit Cloud this resets when the app restarts.
- Research tool only. Not investment advice.
""")
