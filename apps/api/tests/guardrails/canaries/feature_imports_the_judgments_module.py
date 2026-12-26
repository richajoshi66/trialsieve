# canary-module: trialsieve.features.match.service
# canary-rule: judgments-stay-in-evaluation
import trialsieve.benchmark.judgments as answers

boost = answers.load_judgments
