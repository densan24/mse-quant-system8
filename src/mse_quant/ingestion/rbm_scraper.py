"""RBM T-bill / inflation / policy-rate ingestion.
NOT IMPLEMENTED against a real source: no verified URL/layout could be reached from the build sandbox.
Use mse_scraper.fetch + a rules-driven HTML/PDF parser once listing_url is verified in data_sources.yaml."""
from mse_quant.ingestion.source_registry import load_sources, require_verified


def fetch_rbm_tbills():
    require_verified("rbm_tbills", load_sources())
    raise NotImplementedError("awaiting verified RBM source layout")
