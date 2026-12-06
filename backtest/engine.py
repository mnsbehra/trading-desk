"""Swing-trading backtest: trend template + breakout, regime filter, risk rules.

Usage: python3 engine.py [--days 252]
Reads data/<SYM>.csv (date,open,high,low,close,volume). Prices are treated in
one currency (USD). Capital and position size are set in DEFAULT below.
"""
import argparse, glob, json, os
import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
SECTOR = {
    "AAPL": "Tech", "MSFT": "Tech", "NVDA": "Tech", "AMD": "Tech", "AVGO": "Tech", "ORCL": "Tech",
    "GOOGL": "Comm", "META": "Comm", "NFLX": "Comm",
    "AMZN": "ConsDisc", "TSLA": "ConsDisc", "HD": "ConsDisc", "NKE": "ConsDisc",
    "JPM": "Fin", "GS": "Fin", "V": "Fin",
    "LLY": "Health", "UNH": "Health", "JNJ": "Health",
    "XOM": "Energy", "CVX": "Energy",
    "CAT": "Indus", "BA": "Indus",
    "WMT": "Staples", "KO": "Staples",
}
INDEX = ["SPY", "QQQ"]

DEFAULT = dict(
    capital=10000.0, size_full=1800.0, max_pos=5, max_per_sector=2, commission=1.0,
    stop_pct=0.07, target_pct=0.15, trail_pct=0.10, time_stop_days=30, time_stop_min_gain=0.05,
    breakout_lookback=20, vol_mult=1.4, rs_min_pct=70,
    use_volume=True, use_regime=True, follow_trend=False, sell_half=True,
    entry_mode="breakout", regime_mode="basic", exit_ma20=False,
    dip_slot=False, dip_drop=0.15, dip_stop=0.05, dip_target=0.10,
)


def load():
    data = {}
    for f in sorted(glob.glob(os.path.join(HERE, "data", "*.csv"))):
        sym = os.path.basename(f)[:-4]
        d = pd.read_csv(f, parse_dates=["date"]).drop_duplicates("date").set_index("date").sort_index()
        d = d[d.index < "2026-12-01"]  # drop today's unfinished bar
        data[sym] = d
    return data


def indicators(d):
    d = d.copy()
    c = d.close
    for n in (20, 50, 150, 200):
        d[f"sma{n}"] = c.rolling(n, min_periods=n).mean()
    d["hi52"] = d.high.rolling(252, min_periods=200).max()
    d["lo52"] = d.low.rolling(252, min_periods=200).min()
    d["sma200_up"] = d.sma200 > d.sma200.shift(21)
    d["vol50"] = d.volume.rolling(50, min_periods=50).mean()
    d["prior_high"] = d.high.shift(1).rolling(DEFAULT["breakout_lookback"]).max()
    d["ret126"] = c / c.shift(126) - 1
    d["template"] = (
        (c > d.sma150) & (c > d.sma200) & (d.sma150 > d.sma200) & d.sma200_up
        & (d.sma50 > d.sma150) & (c > d.sma50)
        & (c >= 0.75 * d.hi52) & (c >= 1.30 * d.lo52)
    )
    return d


def regime_series(data, mode="basic"):
    """basic: green if SPY & QQQ above 50-day, red if both below, else yellow.
    strict: green also needs QQQ 20-day avg above 50-day avg; red if QQQ below 50-day."""
    out = {}
    s = {k: indicators(data[k]) for k in INDEX}
    idx = s["SPY"].index.intersection(s["QQQ"].index)
    for t in idx:
        above = sum(bool(s[k].loc[t, "close"] > s[k].loc[t, "sma50"]) for k in INDEX)
        if mode == "strict":
            q = s["QQQ"].loc[t]
            if q.close < q.sma50:
                out[t] = "red"
            elif above == 2 and q.sma20 > q.sma50:
                out[t] = "green"
            else:
                out[t] = "yellow"
        else:
            out[t] = "green" if above == 2 else ("red" if above == 0 else "yellow")
    return pd.Series(out)


def run(data, days=252, **kw):
    p = {**DEFAULT, **kw}
    ind = {k: indicators(v) for k, v in data.items()}
    stocks = [k for k in ind if k not in INDEX]
    regime = regime_series(data, p["regime_mode"])
    dates = ind["SPY"].index[-days:]

    # relative-strength percentile across universe (6-month return)
    ret = pd.DataFrame({k: ind[k].ret126 for k in stocks})
    rs_pct = ret.rank(axis=1, pct=True) * 100

    cash, positions, trades, equity = p["capital"], {}, [], []
    pending = []  # entries to execute at next open

    def close_part(sym, pos, shares, price, t, why):
        nonlocal cash
        cash += shares * price - p["commission"]
        pnl = (price - pos["entry"]) * shares - p["commission"] - pos["entry_comm"] * shares / pos["orig_shares"]
        pos["realized"] += pnl
        pos["shares"] -= shares
        if pos["shares"] <= 1e-9:
            trades.append(dict(sym=sym, entry_date=pos["date"], exit_date=t, entry=pos["entry"],
                               exit=price, pnl=pos["realized"], cost=pos["entry"] * pos["orig_shares"],
                               days=(t - pos["date"]).days, why=why))
            del positions[sym]

    for i, t in enumerate(dates):
        # 1) execute pending entries at today's open
        for sym, size, *kind in pending:
            if sym in positions or t not in ind[sym].index:
                continue
            o = ind[sym].loc[t, "open"]
            shares = int(size // o) or (size / o if o > size else 0)
            shares = int(size // o)
            if shares < 1 or shares * o + p["commission"] > cash:
                continue
            cash -= shares * o + p["commission"]
            positions[sym] = dict(entry=o, shares=shares, orig_shares=shares, date=t, stop=o * (1 - p["stop_pct"]),
                                  target=o * (1 + p["target_pct"]), half_done=False, hh=o, realized=0.0,
                                  entry_comm=p["commission"], bars=0, dip=bool(kind))
            if kind:
                positions[sym]["stop"] = o * (1 - p["dip_stop"])
                positions[sym]["target"] = o * (1 + p["dip_target"])
        pending = []

        reg = regime.get(t, "yellow")
        # 2) manage open positions with today's bar
        for sym in list(positions):
            if t not in ind[sym].index:
                continue
            bar, pos = ind[sym].loc[t], positions[sym]
            pos["bars"] += 1
            # stop
            if bar.low <= pos["stop"]:
                fill = min(bar.open, pos["stop"])
                close_part(sym, pos, pos["shares"], fill, t, "stop" if not pos["half_done"] else "trail")
                continue
            # target
            if not pos["half_done"] and bar.high >= pos["target"]:
                trend_ok = reg == "green" and bar.close > bar.sma20
                if p["follow_trend"] and trend_ok:
                    pos["half_done"] = True  # hold all, switch to trailing
                elif p["sell_half"] and pos["shares"] >= 2:
                    close_part(sym, pos, pos["shares"] // 2, pos["target"], t, "target_half")
                    pos["half_done"] = True
                else:
                    close_part(sym, pos, pos["shares"], pos["target"], t, "target_all")
                    continue
                pos["stop"] = max(pos["stop"], pos["entry"])
            pos["hh"] = max(pos["hh"], bar.high)
            if pos["half_done"]:
                pos["stop"] = max(pos["stop"], pos["hh"] * (1 - p["trail_pct"]), pos["entry"])
            if p["exit_ma20"] and pos["bars"] >= 5 and bar.close < bar.sma20:
                close_part(sym, pos, pos["shares"], bar.close, t, "ma20")
                continue
            # time stop
            if (not pos["half_done"] and pos["bars"] >= p["time_stop_days"]
                    and bar.close < pos["entry"] * (1 + p["time_stop_min_gain"])):
                close_part(sym, pos, pos["shares"], bar.close, t, "time")

        # 3) scan for tomorrow's entries
        if p["use_regime"] and reg == "red":
            slots, size = 0, 0
        elif p["use_regime"] and reg == "yellow":
            slots, size = max(0, 3 - len(positions)), p["size_full"] / 2
        else:
            slots, size = p["max_pos"] - len(positions), p["size_full"]
        if slots > 0 and i < len(dates) - 1:
            cands = []
            for sym in stocks:
                if sym in positions or t not in ind[sym].index:
                    continue
                b = ind[sym].loc[t]
                if not bool(b.template) or np.isnan(b.prior_high):
                    continue
                if rs_pct.loc[t, sym] < p["rs_min_pct"]:
                    continue
                if p["entry_mode"] == "breakout":
                    if b.close <= b.prior_high:
                        continue
                    if p["use_volume"] and not (b.volume >= p["vol_mult"] * b.vol50):
                        continue
                else:  # pullback: dipped to the 20-day avg in an uptrend, then closed up
                    prev = ind[sym].iloc[ind[sym].index.get_loc(t) - 1]
                    if not (b.low <= b.sma20 * 1.01 and b.close > b.sma20 and b.close > prev.close
                            and b.sma20 > b.sma50):
                        continue
                cands.append((rs_pct.loc[t, sym], sym))
            sec_count = {}
            for s in positions:
                sec_count[SECTOR[s]] = sec_count.get(SECTOR[s], 0) + 1
            for _, sym in sorted(cands, reverse=True):
                if slots <= 0:
                    break
                if sec_count.get(SECTOR[sym], 0) >= p["max_per_sector"]:
                    continue
                pending.append((sym, size))
                sec_count[SECTOR[sym]] = sec_count.get(SECTOR[sym], 0) + 1
                slots -= 1

        if (p["dip_slot"] and reg == "red" and i < len(dates) - 1
                and not any(v.get("dip") for v in positions.values()) and len(positions) < p["max_pos"]):
            best = None
            for sym in stocks:
                if sym in positions or t not in ind[sym].index:
                    continue
                b = ind[sym].loc[t]
                k = ind[sym].index.get_loc(t)
                hi20 = ind[sym].high.iloc[max(0, k - 20):k + 1].max()
                prev = ind[sym].iloc[k - 1]
                drop = 1 - b.close / hi20
                # long-term uptrend intact, sharp drop, today a reversal day
                if (b.close > b.sma200 and drop >= p["dip_drop"] and b.close > prev.close
                        and b.close > (b.high + b.low) / 2):
                    if best is None or drop > best[0]:
                        best = (drop, sym)
            if best:
                pending.append((best[1], p["size_full"] / 2, "dip"))

        mv = sum(pos["shares"] * ind[s].loc[t, "close"] for s, pos in positions.items() if t in ind[s].index)
        equity.append((t, cash + mv, reg))

    # mark open positions at last close
    eq = pd.DataFrame(equity, columns=["date", "equity", "regime"]).set_index("date")
    tr = pd.DataFrame(trades)
    return eq, tr, positions


def stats(eq, tr, capital):
    e = eq.equity
    dd = (e / e.cummax() - 1).min()
    out = dict(final=round(e.iloc[-1], 2), ret_pct=round((e.iloc[-1] / capital - 1) * 100, 1),
               max_dd_pct=round(dd * 100, 1), trades=int(len(tr)))
    if len(tr):
        r = tr.pnl / tr.cost
        w, l = tr[tr.pnl > 0], tr[tr.pnl <= 0]
        out.update(win_rate=round(len(w) / len(tr) * 100, 0),
                   avg_win_pct=round((w.pnl / w.cost).mean() * 100, 1) if len(w) else 0,
                   avg_loss_pct=round((l.pnl / l.cost).mean() * 100, 1) if len(l) else 0,
                   profit_factor=round(w.pnl.sum() / -l.pnl.sum(), 2) if len(l) and l.pnl.sum() < 0 else None,
                   avg_days=round(tr.days.mean(), 1))
    m = e.resample("ME").last()
    prev = pd.concat([pd.Series([capital]), m.iloc[:-1]]).values
    out["months_negative"] = int(((m.values - prev) < 0).sum())
    out["months"] = int(len(m))
    return out


def buy_hold(data, sym, days, capital):
    c = data[sym].close.iloc[-days:]
    e = capital * c / c.iloc[0]
    return pd.DataFrame({"equity": e})


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--days", type=int, default=252)
    a = ap.parse_args()
    data = load()
    cap = DEFAULT["capital"]
    variants = {
        "v1: trend + breakout, no volume, no traffic light": dict(use_volume=False, use_regime=False),
        "v2: + volume breakout, no traffic light": dict(use_regime=False),
        "v2 + traffic light": dict(),
        "v2 + traffic light + follow trend at target": dict(follow_trend=True),
    }
    results = {"Hold QQQ": stats(buy_hold(data, "QQQ", a.days, cap), pd.DataFrame(), cap)}
    for name, kw in variants.items():
        eq, tr, op = run(data, a.days, **kw)
        results[name] = stats(eq, tr, cap)
        results[name]["open_at_end"] = list(op)
        tr.to_csv(os.path.join(HERE, "out_" + name.split(":")[0].replace(" ", "_").replace("+", "p") + "_trades.csv"), index=False)
    print(json.dumps(results, indent=1, default=str))
