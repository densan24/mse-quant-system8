# External tooling runbook addendum

See [docs/EXTERNAL_AGENT_TOOLING.md](docs/EXTERNAL_AGENT_TOOLING.md) for integration boundaries.

## Frankensurf candidate discovery

1. Manually confirm the genuine MSE report listing URL and access policy.
2. In Python >=3.12, install `requirements-frankensurf.txt`.
3. Use `discover_report_urls(listing_url, link_regex=...)` from `mse_quant.ingestion.frankensurf_discovery` to inspect candidates.
4. Manually select the candidate corresponding to the trading date.
5. Retrieve bytes with the audited `mse_scraper.fetch`, archive/checksum, parse with `mse_pdf_parser`, and inspect rejected lines.
6. Mark a source verified only after live retrieval and parsing have been audited. This adapter does not do that automatically.

Do not install the optional dependency on Railway without checking its Python runtime (>=3.12), memory footprint, and browser requirements.
