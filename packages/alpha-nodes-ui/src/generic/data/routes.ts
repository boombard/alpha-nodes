/**
 * The API path table, mirrored from `alpha_nodes/web/routes.py` (one constant per route; `{...}`
 * are path parameters, filled by `routePath`). A vitest test compares this table with
 * `fixtures/routes.json`, a dump of the Python module, so the two cannot drift.
 * See documentation/design/frontend.md, Server.
 */
export const API = "/api";
export const CAMPAIGNS = "/api/campaigns";
export const CAMPAIGN = "/api/campaigns/{campaign_id}";
export const CAMPAIGN_TABLE = "/api/campaigns/{campaign_id}/table";
export const PORTFOLIO = "/api/campaigns/{campaign_id}/portfolio";
export const ORDERS = "/api/campaigns/{campaign_id}/orders";
export const HOLDINGS_IMPORT = "/api/campaigns/{campaign_id}/holdings/import";
export const HOLDINGS_CONFIRM = "/api/campaigns/{campaign_id}/holdings/confirm";
export const ACCOUNTS = "/api/accounts";
export const ACCOUNT = "/api/accounts/{account_id}";
export const COMPANY = "/api/campaigns/{campaign_id}/companies/{candidate}";
export const CAMPAIGN_EVENTS = "/api/campaigns/{campaign_id}/events";
export const BACKTESTS = "/api/backtests";
export const BACKTEST = "/api/backtests/{backtest_id}";
export const RUNS = "/api/runs";
export const RUN = "/api/runs/{run_id}";
export const RUN_EVENTS = "/api/runs/{run_id}/events";
export const GLOSSARY = "/api/glossary";
export const GLOSSARY_SNAPSHOT = "/api/glossary/{content_hash}";
export const CAMPAIGN_GLOSSARY = "/api/campaigns/{campaign_id}/glossary";
export const RUN_GLOSSARY = "/api/runs/{run_id}/glossary";

/** Every route constant by name, in the shape of `fixtures/routes.json`. */
export const ROUTES: Record<string, string> = {
  API, CAMPAIGNS, CAMPAIGN, CAMPAIGN_TABLE, PORTFOLIO, ORDERS, HOLDINGS_IMPORT, HOLDINGS_CONFIRM, ACCOUNTS, ACCOUNT, COMPANY, CAMPAIGN_EVENTS, BACKTESTS, BACKTEST, RUNS, RUN, RUN_EVENTS,
  GLOSSARY, GLOSSARY_SNAPSHOT, CAMPAIGN_GLOSSARY, RUN_GLOSSARY,
};
