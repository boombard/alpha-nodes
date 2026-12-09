# yfinance screen fixtures

`screen_gb.json` (5,795 quotes) and `screen_ch.json` (601) are `YFScreenPayload`s
(`alpha_nodes/providers/yfinance/screen.py`) recorded live on **2026-11-30** with yfinance 1.8.0 by
`uv run python packages/alpha_nodes/scripts/record_yfinance_fixtures.py --screen gb ch`
(`fetch_screen(country)`: 250 per page, sorted by ticker; written as `model_dump_json()`). Never hand-edit; findings are in `documentation/design/finance/providers.md`, "yfinance screen".

`screen_DE_XETR.json` (2,381 quotes, 10 pages, drift 0) is the venue-scoped screen of entity `DE:XETR`
(`fetch_screen("DE:XETR")`), recorded live on **2026-12-05** with yfinance 1.8.0 (TASK-88). A venue
fixture is named `screen_<CC>_<MIC>.json` and is recorded by
`uv run python packages/alpha_nodes/scripts/record_yfinance_fixtures.py --screen DE:XETR`.
