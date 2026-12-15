# External agent tooling integration notes

These tools support the development workflow; they are not runtime market-data
providers and are not required for the Streamlit dashboard to start.

## Frankensurf — optional listing-page discovery

Repository: https://github.com/yail259/frankensurf

The adapter at src/mse_quant/ingestion/frankensurf_discovery.py calls the
Frankensurf Python read() method to extract candidate PDF links from a configured
listing page. It rejects failed or poor/partial page receipts and restricts
candidate links to the listing host unless an explicit allowed host is configured.

Install only in a compatible Python >=3.12 environment:

    python -m pip install -r requirements-frankensurf.txt

Use it only after manually confirming the actual MSE listing URL and its access
policy. The adapter does not download PDF bytes or parse records. Retrieval,
archiving/checksum, and parsing still use the existing mse_scraper.fetch and
mse_pdf_parser flow. Candidate discovery never changes source status to verified.

Frankensurf requires Python >=3.12 and includes browser-related dependencies.
It is intentionally not added to the base dashboard requirements or Railway
build until the service runtime and resource budget are checked.

## ICM — coding-agent memory, not app storage

Repository: https://github.com/rtk-ai/icm

ICM is a local long-term memory tool for coding agents/editors. It can preserve
project decisions, source-verification notes, parser fixes, and deployment
troubleshooting context on the developer workstation. It is not a DuckDB
replacement and must not store production market-data rows.

Keep secrets and credentials out of agent memory. Treat recalled notes as
context to verify against repository code/runbooks, not as proof of a live source
or model validity. Install ICM using upstream instructions for the local agent;
do not install its Rust CLI in the Railway dashboard container.

## Agent Orchestrator — development coordination

Repository: https://github.com/OrchestratorInc/agent-orchestrator

Agent Orchestrator is a desktop coding-agent coordination environment, not a
Python dependency or a service embedded in Streamlit. If used locally, split
development work into bounded tasks (source verification, parser audits,
feature/model evaluation, deployment observability) on isolated branches with
review before merge. Autonomous workers must preserve the no-synthetic-data rule.
