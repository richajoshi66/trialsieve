# canary-module: trialsieve.features.trials.service
# canary-rule: http-only-in-adapters
import httpx


def fetch(nct_id: str) -> bytes:
    return httpx.get(f"https://clinicaltrials.gov/api/v2/studies/{nct_id}").content
