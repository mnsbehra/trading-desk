# Trading desk

A rule-based swing-trading process for US stocks, run with Claude and an Interactive Brokers account. Claude suggests and explains; a human decides and places every order. Not financial advice.

## Contents

| Path | What |
|---|---|
| `rules/trading-desk-rules.md` | The full rulebook (also saved as a Claude skill) |
| `backtest/engine.py` | Python backtest of the rules (needs daily CSVs in `backtest/data/`, not included) |
| `dashboard/index.html` | The dashboard page (Claude Data artifact) |
| `automation/` | Prompts for the daily brief and weekly review scheduled tasks |
| `BACKLOG.md` | Planned improvements |
| `private/` | Personal settings - **never committed** (see `.gitignore`) |

## Rules in one screen

- **Traffic light** - RED: QQQ below its 50-day average. GREEN: QQQ and SPY above their 50-day averages and QQQ's 20-day above its 50-day. Otherwise YELLOW.
- **Green**: up to 5 positions at full size. **Yellow**: max 3, half size. **Red**: no normal buys; one dip-slot trade at half size.
- **Normal entry**: stock passes the trend template, dips to its 20-day average and closes back above it.
- **Dip slot (red only)**: still above its 200-day, down 15%+ from its 20-day high, closes up in the top half of the day. Stop -5%, target +10%.
- **Risk**: stop -7% as a real stop order at entry; max 2 per sector; no new buy within 5 trading days of earnings; target +15%; exit after 30 trading days if gain < 5%.

## Routine

- Daily brief before the US open: traffic light, positions vs stops, scan, earnings check, 0-3 ideas with case for and against.
- Weekly review on Sundays: rule-breaks, results, tax set-aside, what next week allows.

## Backtest (Dec 2025 - Nov 2026, 25 large caps)

| Version | Return | Worst drop |
|---|---|---|
| Hold QQQ | +6.3% | -19.9% |
| v3 rules | +1.7% | -4.7% |
| v3 + dip slot (current) | +1.1% | -6.0% |

Main lesson: the traffic light roughly halved the drawdowns. One year and hand-picked stocks, so a sanity check, not a forecast.

## Changelog

- **v4 (2026-12-08)** - daily brief adds a fundamentals screen (ROE, margin, revenue growth, P/E), a 3-day news check that blocks setups on bad news, risk-based sizing (1% of account, fractional shares), a "quality on sale" info list and scorekeeping of every suggestion; new evening check at 19:03 Helsinki.
- **v3.1 (2026-12-06)** - daily scanner now uses an IBKR "pullback zone" screen (US stocks over $10B, uptrend, within 2% of the 20-day average) instead of the year's top performers; screener EMA filters documented as percent; dashboard tolerates missing 200-day values and the brief must write valid JSON (null, never NaN); dashboard, automation prompts and backlog added to the repo.
- **v3 + dip slot (2026-12-01)** - pullback entries, stricter traffic light, half-size dip slot on red days.
- **v2** - breakout + volume confirmation + basic traffic light.
- **v1** - trend template + 20-day breakout.
