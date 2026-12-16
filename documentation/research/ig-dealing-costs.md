# IG UK share-dealing costs for the trade list (TASK-205)

**Date checked:** 2026-12-12. **Use case:** one hand-placed monthly batch of about 15 to 30 orders, GBP 50,000 account
(assumed, user ruling 2026-12-12), max weight 10 %, so single orders are well under GBP 25,000. Feeds the `CostModel` in
`portfolio.cost` (design/finance milestone m-16, TASK-203) and the optimiser's cost term. Not signed in anywhere; public pages only.

**Sources (all fetched 2026-12-12):**
- IG help, charges and fees (dated "September 28, 2026"; commission table "Effective 1 April 2025"):
  https://www.ig.com/uk/help-and-support/investments-c4a66529/share-dealing-and-isas-58c5d97a/fees-and-charges-7aa72ae2/what-are-igs-share-dealing-and-isa-charges-and-fees-47b3c7ea
- IG help, currency conversion fees (dated "September 28, 2026"):
  https://www.ig.com/uk/help-and-support/investments-c4a66529/share-dealing-and-isas-58c5d97a/fees-and-charges-7aa72ae2/what-are-igs-currency-conversion-fees-for-share-dealing-78fe3522
- IG investing charges: https://www.ig.com/uk/about-us/charges/investing
- IG share dealing: https://www.ig.com/uk/investments/share-dealing ("Figures correct as of 8/10/2026", day/month order ambiguous)
- IG US shares guide: https://www.ig.com/uk/shares/how-to-buy-trade-shares/trade-us-shares-in-the-uk (no date)
- GOV.UK, tax when you buy shares: https://www.gov.uk/tax-buy-shares
- Not read: IG's comparison page (`origin-www.ig.com/uk/investments/share-dealing/comparison`, connection reset twice). A search snippet
  of it quoted tiers (free or GBP 3 on 3+ trades a month; standard GBP 8 UK and GBP 10 US) that no fetched page repeats; treat as stale and re-check before relying on any commission.

## 1. Commission per trade

- **Default ("instant FX conversion") setting: UK shares GBP 0, US shares GBP 0, EU shares EUR 0** (help article, charges page). Phone dealing is extra (UK GBP 40, US and EU GBP 50) and irrelevant here.
- **Manual FX conversion** (not the default): UK GBP 3, US 3 cents per share with a USD 15 minimum; no EU rate given.
- Rates are quoted as valid up to a GBP 25,000 trade consideration.
- No dependence on account type (GIA, ISA, JISA, SIPP: "no commission or annual fees" per the summarised pages) and no subscription found.
- **Conflict, and a cost risk:** the US shares guide says US trades are free only with 3 or more US trades in the previous calendar month, otherwise GBP 10 per trade. The help article has no such rule. The comparison page snippet has the same shape for UK and US (free or GBP 3 on 3+ trades a month; otherwise GBP 8 UK, GBP 10 US). Both sources point to a trade-frequency rule, so the GBP 0 default-setting claim is **unconfirmed for low-frequency months, for UK as well as US trades**. **Settled 2026-12-16: real fills show commission 0 (see "Checked against real fills" below), so the frequency rule did not apply.**
- **Worst case:** GBP 10 per US order, which is 20 bps on a GBP 5,000 order and 100 bps on a GBP 1,000 order (UK worst case GBP 8 per order). It applies to the first live batch (no prior month at all) and to any month after a US-light month (fewer than 3 US orders). The user holds few positions and trades one monthly batch, so this is plausible, not an edge case. **GBP 0 is the optimistic choice, not the conservative one.** **Settled 2026-12-16: the worst case did not occur; the "Checked against real fills" section below confirms GBP 0 and supersedes the optimistic-versus-conservative reading.**
- **Tier for this user:** the default instant-FX setting, GBP 0 on every venue, so `flat_fee` is 0. The GBP 0 US rate holds only under the 3-trade rule above.

## 2. FX conversion

- **0.7 % on top of the exchange rate** (rate x 1.007), charged on the converted amount; not itemised on statements (currency-conversion help article, charges page).
- Applies to every non-GBP trade (US, and EUR trades on XETR, XAMS, XWBO) and to deposits or withdrawals that need conversion.
- **Conflict:** the US shares guide says "just 0.5 %". Two of the three newer pages say 0.7 %; use 0.7 %. A round trip pays it twice (buy and sell), so a round trip is 140 bps. `CostModel.fx_bps` on main only says "FX bps", with no per-side or round-trip definition; **applying it to both buys and sells ("per side") is this note's reading**, since the contract is silent.

## 3. Other charges

- Platform fee, custody and inactivity fee: Free (investing charges page). The US guide says "there may be other charges, including custody fees" without an amount; unresolved, assumed 0.
- **PTM levy (UK):** GBP 1.00 in the table, GBP 1.50 in the footnote (from 2 Dec 2024); applies only to trades of GBP 10,000 or more. At GBP 50,000 with a 10 % cap a single order is at most about GBP 5,000, so it never applies. Costed 0.
- **US Section 31 fee:** 0.00051 % on sells (about 0.005 bps); negligible. No TAF mentioned.
- SIPP admin (GBP 210 a year, Pathlines) and shareholder services (GBP 100 plus VAT) are account choices, out of scope.
- Interest on cash (4.0 % AER up to GBP 100,000, needs activity in the last 30 days) is a benefit, not modelled.
- No market-data fee found.

## 4. European venues and transaction taxes

- **Commission:** IG gives a single "EU shares" rate (EUR 0 instant FX). No page lists Xetra, Amsterdam or Vienna separately, and none says which countries carry commission. Treated as GBP 0 on XETR, XAMS and XWBO.
- **UK (XLON):** stamp duty reserve tax 0.5 % on electronic purchases, no charge on sells (GOV.UK; IG table lists 0.5 % on buys, minimum GBP 5 for non-CREST). 50 bps on buys. GOV.UK: 1.5 % applies to depositary-receipt transfers (not our listings). Newly listed companies get SDRT relief for 3 years (ignored; conservative).
- **Ireland** (1 % stamp duty, 1.25 % ITP levy) is on IG's table but not on our broker list; flagged for the universe if Irish listings are ever added.
- **DE, NL, AT:** IG lists no transaction tax and none of the fetched pages mention a financial transaction tax there. Germany, the Netherlands and Austria have no general share FTT to our knowledge, but that is not from a source fetched here; **assumed 0 and unverified**. France and Italy FTT are not on our broker list.
- GOV.UK: foreign shares bought outside the UK do not normally attract UK stamp duty or SDRT.

## 5. Spread / execution cost

IG publishes **no spread, price-improvement or execution-quality figure** for share dealing; only "best possible price" marketing. The lab's assumptions are kept
(`runs/m9_lab.yaml`, `lab.markets[*].cost`): GB about 10 bps each way (60 bps buy = 50 stamp + 10 spread; sell 10), US 10 bps each way, DE 15 bps each way.
NL and AT have no lab figure; assumed 15 bps, the DE figure, for mid-cap European venues with thinner books.

## CostModel for the MVP config

`CostModel` (TASK-203) has `fx_bps` as a single float, not per country. It is added to every trade whose listing country is not GB, as a per-side cost, so it
is a single value below (a per-country `fx_bps` would be a contract change, left to the coordinator). `flat_fee` is in GBP.

```yaml
portfolio:
  cost:
    source: documentation/research/ig-dealing-costs.md
    buy_bps:             # published: GB stamp duty 50. assumed: all spreads
      GB: 60             # 50 SDRT (published) + 10 spread (assumed, m9_lab)
      DE: 15             # 0 tax (assumed, unverified) + 15 spread (assumed, m9_lab)
      NL: 15             # 0 tax (assumed, unverified) + 15 spread (assumed, DE figure)
      AT: 15             # 0 tax (assumed, unverified) + 15 spread (assumed, DE figure)
      US: 10             # 0 tax + 10 spread (assumed, m9_lab)
    sell_bps:
      GB: 10             # spread (assumed)
      DE: 15
      NL: 15
      AT: 15
      US: 10             # plus about 0.005 bps Section 31 fee (published, ignored)
    flat_fee:            # published GBP 0 commission, default instant-FX setting; confirmed by real fills (user ruling 2026-12-16, supersedes the worst-case 8.0 / 10.0 of 2026-12-13)
      GB: 0.0
      DE: 0.0
      NL: 0.0
      AT: 0.0
      US: 0.0            # confirmed by real fills 2026-12-16 (commission 0 on every order, first batch included); the GBP 10 / GBP 8 worst case did not occur
    fx_bps: 70           # published 0.7 % on the converted amount (0.5 % on one page); "per side" is this note's reading, applied to buys and sells, round trip 140 bps
```

**Published:** GBP 0 commission (default FX setting), 0.7 % FX fee, 50 bps UK SDRT on buys, PTM levy not reached, custody and platform fees free.
**Assumed:** every spread and zero tax on DE/NL/AT. GBP 0 commission on UK and US trades, first assumed unconfirmed for low-frequency months (the US guide and the comparison page pointed to a trade-frequency rule, worst cases GBP 10 per US order and GBP 8 per UK order), is **confirmed by real fills, first batch included** ("Checked against real fills (2026-12-16)").

## Checked against real fills (2026-12-16)

The user's first live batch at IG UK (14-15 Dec 2026: 9 US buys, 5 EUR buys on XETR, XAMS and XWBO, GB buys and sells, 2 US sells; 29 fills) was checked against this note.

- **Commission is 0 on every fill**, including the first batch, which has no prior month of trades. So the trade-frequency rule (GBP 10 per US order, GBP 8 per UK order) did not apply: `flat_fee` is 0 for every country (user ruling 2026-12-16, replacing the worst-case ruling of 2026-12-13).
- **UK stamp duty reserve tax 0.5 % on buys is confirmed**: a GBP 3,651.48 buy was charged 18.26 and a GBP 422.63 buy 2.11. AIM shares are SDRT-exempt (the AIM buys had charges 0). That exemption is not modelled, so `buy_bps` GB (60) overstates the cost of AIM names by 50 bps.
- **US sells** carried a regulatory charge of 0.07 and 0.13 (the SEC fee), negligible and still ignored.
- **FX markup is not itemised** but is built into the conversion rate. Against the 1-minute yfinance mid, USD buys paid +72 to +73 bps, the EUR buy +71 bps, and a USD sell received -69 bps, so about 70-73 bps per side. `fx_bps: 70` is confirmed.
- Spreads (the bps in the CostModel block) are still assumed; this check does not measure them separately from the FX markup.
