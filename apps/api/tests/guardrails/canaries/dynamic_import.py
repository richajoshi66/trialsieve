# canary-module: trialsieve.features.match.service
# canary-rule: no-dynamic-imports
import importlib

repository = importlib.import_module("trialsieve.features.trials.repository")
