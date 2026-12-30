"""
Strict wrapper around YOUR base_checker.py (its rules and evaluators are reused untouched).

A base is reported only if ALL of these hold:
  1. Every required rule of the pattern passes (a borderline / unknown required rule counts as a fail).
  2. Price is actionable: from 15% below the pivot up to the 5% buy-zone ceiling (not already broken out and extended).
  3. No new high above the base top since the base formed (otherwise the pattern is finished).
  4. Close is above the base low.
  5. Stage 2 trend: close above a 200-day average that is rising, and within 15% of the 52-week high.
Otherwise the answer is "no base", with the closest candidate and the reasons it was rejected.
"""
import numpy as np

LABEL = {"CUP WITH HANDLE": "Cup with handle", "CUP (handle not formed yet)": "Cup (no handle yet)",
         "DOUBLE BOTTOM": "Double bottom", "FLAT BASE": "Flat base", "HIGH TIGHT FLAG": "High tight flag"}
EXTENDED_MARKERS = ("Extended", "New high above")


def candidates(bc, df, idx):
    """Every cup / double-bottom candidate (one per swing high) plus the flat base and high tight flag."""
    vol50 = float(df["Volume"].iloc[-51:-1].mean())
    n = len(df)
    highs = df["High"].values[-(65 * bc.BAR + 30):]
    off = n - len(highs)
    peaks = [p + off for p in bc.swing_points(highs, 10, "high") if n - 1 - (p + off) >= 40]
    res = [bc.eval_cup(df, idx, p, vol50) for p in peaks] + [bc.eval_double_bottom(df, idx, p, vol50) for p in peaks]
    res += [bc.eval_flat(df, idx, vol50), bc.eval_htf(df, idx, vol50)]
    return [r for r in res if r is not None], vol50


def strict_fails(bc, df, r):
    R = bc.RULES
    fails = [f"{c.label}: {c.detail}" if c.detail else c.label for c in r.checks if c.required and (c.ok is None or not bool(c.ok))]
    close = float(df["Close"].iloc[-1])
    gap = close / r.pivot - 1
    if gap > R["buy_zone"]:
        fails.append(f"Extended: close is {gap:.0%} above the pivot (base already broken out)")
    elif gap < -0.15:
        fails.append(f"Price is {abs(gap):.0%} below the pivot (too far from a breakout)")
    seg = df.loc[r.start_date:]
    if len(seg) > 2 and float(seg["High"].iloc[1:-1].max()) > r.base_high * 1.03:
        fails.append("New high above the base top since it formed (pattern finished)")
    if close < r.base_low:
        fails.append("Close is below the base low")
    if close < 0.85 * float(df["High"].iloc[-252:].max()):
        fails.append("Price is more than 15% below its 52-week high")
    sma = df["Close"].rolling(200).mean()
    if len(df) < 221 or not (close > sma.iloc[-1] and sma.iloc[-1] >= sma.iloc[-21]):
        fails.append("Not in a stage-2 uptrend (needs close above a rising 200-day average)")
    return fails, gap


def stage_of(gap, vr, bo_vol):
    if gap < -0.05:
        return "Forming"
    if gap < 0:
        return "Near pivot"
    return "Breakout on volume" if vr >= bo_vol else "Breakout (volume not confirmed)"


def scan(bc, df, idx):
    cands, vol50 = candidates(bc, df, idx)
    out = dict(best=None, found=[], strict=None, kind=None, why=[], completed=False, gap=np.nan, vr=np.nan,
               stage="No base", days_since_pivot=np.nan)
    if not cands:
        return out
    out["best"] = bc.best_of(cands)
    fam = {}
    for r in cands:
        fam.setdefault(LABEL.get(r.name, r.name).split(" (")[0].split(" with")[0], []).append(r)
    out["found"] = [bc.best_of(v) for v in fam.values()]
    passed, closest = [], None
    for r in cands:
        fails, gap = strict_fails(bc, df, r)
        if not fails:
            passed.append((r, gap))
        elif closest is None or (len(fails), -r.ratio) < (closest[1], -closest[0].ratio):
            closest = (r, len(fails), fails, gap)
    vr = float(df["Volume"].iloc[-1] / vol50) if vol50 > 0 else np.nan
    out["vr"] = vr
    if passed:                                   # most specific pattern first, then most rules checked
        r, gap = max(passed, key=lambda x: (bc.SPECIFICITY.get(x[0].name, 0), x[0].score[1]))
        out.update(strict=r, kind=LABEL.get(r.name, r.name), gap=gap, stage=stage_of(gap, vr, bc.RULES["breakout_vol"]))
        if gap >= 0:
            below = np.where(df["Close"].values < r.pivot)[0]
            out["days_since_pivot"] = float(len(df) - 1 - (below[-1] if len(below) else 0))
    elif closest is not None:
        r, _, fails, gap = closest
        out.update(why=[f"Closest candidate: {LABEL.get(r.name, r.name)}"] + fails, gap=gap)
        if all(f.startswith(EXTENDED_MARKERS) for f in fails):
            out.update(completed=True, stage="Post-breakout (extended)")
    return out
