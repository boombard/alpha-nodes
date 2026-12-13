---
id: m-17
title: "M17 Monthly order ticket"
---

## Description

Planned 2026-12-13 (user, TASK-219). Turns the MVP's portfolio into a monthly batch of orders the user places by hand on IG UK share dealing. The user drops screenshots of their IG positions into the app, confirms the parsed holdings, and gets the sell and buy order ticket at once.

**Depends on M16 (MVP) only.** It starts once TASK-214, the M16 demo gate, is Done, and it does not wait on M12 or M13 or anything else. M13's backtest reads the fill assumption from it: fill at the execution-day close plus cost.

- **Re-size on the trading day.** The stored target weights stay fixed; the trades are re-sized at the latest closes against the current holdings.
- **Orders are Day marketable limits.** A buy is set a little above the last close and a sell a little below. The offset is half the mean daily range over 20 sessions, kept between 0.2% and 2%. There are no stops and no resting limits. The level is shown in the unit the IG ticket uses. Sells are placed first.
- **Holdings come from screenshots.** One guard-railed Haiku call transcribes them; name matching and the price cross-check involve no AI; the user confirms before anything is written.
- **The app gets its first write actions**, scoped to this flow (design/frontend.md).

Tasks: TASK-220 → TASK-221 → TASK-224 → TASK-225 → TASK-222 (demo gate). TASK-223 (research, low priority) can run once TASK-220 is done. Design: design/finance/portfolio.md (Orders, Holdings import), design/frontend.md (Server).

**Demo gate:** on the MVP campaign's portfolio, the user drops real screenshots of their IG positions into the Portfolio tab, resolves any flagged rows, accepts, and gets a ticket whose GB and US limit levels the IG order ticket accepts as typed. A real monthly batch is then placed from it.
