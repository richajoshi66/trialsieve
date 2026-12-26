# canary-module: trialsieve.features.match.service
# canary-rule: env-only-in-settings
import os

TOP_K = int(os.environ["TRIALSIEVE_TOP_K_VERDICT"])
