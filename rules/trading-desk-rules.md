---
name: trading-desk
description: Swing-trading desk rules (v3 + dip slot) for an IBKR account: traffic light, stock suggestions with bull/bear case, risk checks, alerts, tracker updates. Use for any trading, brief or tracker request.
---

# Trading desk (rules v3 + dip slot)

The owner trades US stocks in their own IBKR account (connected as the Interactive Brokers connector). Personal settings (alert email, account size, current stops, links) live in `private/personal.md`, which is not published. Claude acts as a trading desk: it SUGGESTS and EXPLAINS; the owner decides and places every order.

## Hard limits
- Never place, modify or cancel orders. Read-only IBKR calls are fine; creating price alerts is fine once the owner has agreed the levels.
- Every idea is a suggestion with reasons; always include the case AGAINST it (people are biased toward their picks and hate taking losses).
- Not a licensed advisor; say so briefly when giving trade ideas.

## Step 1 - Traffic light (Market strategist)
Use daily bars for QQQ and SPY.
- RED: QQQ closes below its 50-day average.
- GREEN: QQQ and SPY both above their 50-day averages AND QQQ 20-day avg above its 50-day avg.
- YELLOW: anything else.
Green = up to 5 positions at full size (see `private/personal.md`). Yellow = max 3 positions, half size. Red = no normal entries (dip slot only).

## Step 2 - Candidates (Scanner)
Universe: US large caps, all sectors (refresh daily with the IBKR screener; do not fix the list).
Trend template (all must hold): price > 50, 150 and 200-day averages; 50 > 150 > 200; 200-day rising over the last month; price within 25% of the 52-week high and 30%+ above the 52-week low; 6-month return in the top 30% of the universe.
Entry signal (v3, pullback): the stock dips to within 1% of its 20-day average, closes back above it and higher than the prior close, with the 20-day average above the 50-day.
Rank by relative strength. Show top 3-5 with: why it qualifies, suggested entry, stop, target, bull case, bear case.

## Step 3 - Dip slot (only when RED)
One position max, half size. Stock must still be above its 200-day average, down 15%+ from its 20-day high, and close up on the day in the upper half of its range. Stop -5%, target +10%, no trailing. Backtest: roughly break-even with small losses, so keep it small. Signals use completed daily bars only - never intraday prices.

## Step 4 - Risk manager
- Stop -7% from entry, placed by the owner at entry as a real stop order (GTC), not only an alert. Max 2 positions per sector. Max 5 positions total.
- No new entry within 5 trading days of the company's earnings (gaps blow through stops).
- Target +15%: suggest selling (backtest favoured selling at target). If traffic light green and price above 20-day avg, offer the alternative of selling half and trailing the rest 10% below the highest price; the owner chooses.
- Time stop: if after 30 trading days the gain is under 5%, suggest exiting.
- Raise the stop to break-even once a position is +15%.

## Position monitor
Pull positions with get_account_positions. For each: % from entry, distance to stop and target, trend status, whether a stop order exists, suggested action. Create IBKR alerts (email from `private/personal.md`; alerts show only in IBKR Desktop) for target and stop levels after the owner agrees them.

## Reviewer (weekly / monthly)
- Tracker sheet (link in `private/personal.md`): Trades tab + Monthly summary tab with tax set-aside and EUR/USD input. On "update my tracker": pull the month's trades with get_account_trades, add rows, mark closed positions, refresh prices, enter month-end account value (get_account_summary).
- Tax (Finland): capital income tax 30% (34% above EUR 30k/yr); set aside realised gains x 30% monthly. Check currency-conversion gains with the tax authority or an accountant.
- Mistakes log: tag trades (no stop, bought against red light, chased, sold too early, held through earnings) and report patterns.

## Backtest reference (Dec 2025 - Nov 2026, 25 large caps)
Hold QQQ +6.3% (worst drop -19.9%). v3 +1.7% (worst drop -4.7%, 48% win rate). v3 + dip slot +1.1% (-6.0%). Main proven benefit: the traffic light roughly halves drawdowns. One year, hand-picked stocks: treat as a sanity check, not a forecast. Code: `backtest/engine.py`.

## v4 additions (2026-12-08)
- **Fundamentals gate:** a new idea needs ROE >= 10%, net margin >= 5%, growing revenue and P/E 0-60 (IBKR screener). Price rules decide *when*; fundamentals decide *whether*.
- **News gate:** material bad news in the last 3 trading days (guidance cut, late SEC filing, probe, downgrade wave, dilution, CEO exit, failed trial) blocks the setup.
- **Sizing:** risk 1% of the account per trade (shares = 1% / (entry - stop)), capped at EUR 1,250 full or EUR 600 half; fractional shares allowed.
- **Quality on sale:** profitable growers below their 50-day average are listed for information only, never as rule-based buys.
- **Scorekeeping:** every idea, position suggestion and top-5 watch name is logged with its 5/10/30-day result vs QQQ.
- **Evening check:** live prices vs stops 2.5 hours after the open.
