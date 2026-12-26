# canary-module: trialsieve.ingest.load
# canary-rule: env-only-in-settings
import os as system

CORPUS = system.getenv("TRIALSIEVE_CORPUS_DIR", "data/raw")
