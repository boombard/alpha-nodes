# Geography reference data

Committed so tests stay offline. Regenerate with `uv run python scripts/build_geography.py`
(the only sanctioned network use). Loaded and validated by `alpha_nodes/geography.py`; design in
`documentation/design/finance/README.md`, Geography.

| File | Source | Retrieved | Rows |
| --- | --- | --- | --- |
| `countries.csv` | UN Statistics Division M49 overview, English table: https://unstats.un.org/unsd/methodology/m49/overview/ | 2026-12-02 | 248 |
| `mics.csv` | ISO 10383 MIC list (ACTIVE rows only): https://www.iso20022.org/sites/default/files/ISO10383_MIC/ISO10383_MIC.csv (linked from https://www.iso20022.org/market-identifier-codes) | 2026-12-02 | 2304 |
| `eu.csv` | EU member states (27), pages 1-2 of https://european-union.europa.eu/principles-countries-history/eu-countries_en, mapped to ISO codes through the M49 names | 2026-12-02 | 27 |
| `country_overrides.csv` | Hand-maintained (not generated) | n/a | 1 |
| `regions.yaml` | Hand-maintained named regions | n/a | 12 |

## Notes

- `TW` (Taiwan) is not in M49. `country_overrides.csv` adds it with UN region Asia and
  sub-region Eastern Asia.
- Antarctica (`AQ`) has no M49 region or sub-region; both are null.
- `mics.csv` keeps MIC, operating MIC, ISO country and market name. A segment MIC (e.g. `PURE`)
  resolves to its own country column.
- Country codes in `regions.yaml` must be quoted (`"NO"`, not `NO`: YAML reads it as false).
