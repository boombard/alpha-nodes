---
id: m-19
title: "M19 Account management"
---

## Description

Planned 2026-12-16 (user). Accounts get their own page in the app and a fuller record; the campaign page only picks one.

Rulings (user, 2026-12-16):

- **An account is the strategy's sleeve**, with a stable id and a **fixed investable amount** (e.g. GBP 40k inside a larger IG account). Portfolio and ticket sizing use that amount, not the snapshot's value; snapshots still record the value seen at import, for history. Changes to the amount are an effective-dated log.
- **Holdings snapshots hold the sleeve's positions only.** Rows dropped at import review are remembered as "not this account" aliases and pre-dropped next time.
- **Brokers become a DB table** (name, product, allowed exchanges, cost model, execution rule, notes or link, date checked), seeded once from `reference/brokers.yaml`, which is retired. The account links to its broker (FK); costs and execution move from the account to the broker. The universe screen's broker filter reads the table, and a campaign or build copies the broker's exchange list and costs into what it stores, so a later broker edit never changes a stored run.
- **Account fields:** FK to broker, account type (share dealing, ISA, SIPP, GIA, spread bet), base currency, investable amount, minimum trade, `long_only` (only True accepted), aliases, archived. No max-positions or allowed-currency fields yet.
- **Enforced:** the broker's allowed exchanges filter candidates at portfolio build, with a stated reason. `long_only` is a validator only.
- **The Accounts page** lists accounts and brokers, creates, edits and archives them (no hard delete), shows the investable-amount log, and shows the holdings history (snapshots with date, source, value and position count; open one to see its rows and import provenance). The screenshot import lives here and saves a snapshot only.
- **The campaign page** only has an account dropdown (archived accounts hidden); the Orders tab builds the ticket from the chosen account's latest snapshot.
- **Import matching without a campaign:** the account's aliases, then its latest holdings, then an exact normalised match against company names in the source store's profiles; unmatched rows get a symbol search. M20 (instruments) replaces the name lookup later.

Out of scope: an instruments table (M20), several providers per analysis, performance accounting (the investable-amount log only records the data for it).
