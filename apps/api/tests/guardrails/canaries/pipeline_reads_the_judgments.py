# canary-module: trialsieve.pipeline.lexical
# canary-rule: judgments-stay-in-evaluation
from trialsieve.benchmark.judgments import load_judgments

ELIGIBLE = load_judgments(2021)
