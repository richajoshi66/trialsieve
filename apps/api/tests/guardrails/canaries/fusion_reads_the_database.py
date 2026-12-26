# canary-module: trialsieve.pipeline.fuse
# canary-rule: scoring-is-pure
from sqlalchemy import text

BOOST = text("SELECT nct_id FROM trials WHERE status = 'Recruiting'")
