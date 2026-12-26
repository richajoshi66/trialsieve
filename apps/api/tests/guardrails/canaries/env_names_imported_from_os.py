# canary-module: trialsieve.pipeline.lexical
# canary-rule: env-only-in-settings
from os import getenv

LIMIT = int(getenv("TRIALSIEVE_TOP_K_RETRIEVE", "200"))
