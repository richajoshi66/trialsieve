# canary-module: trialsieve.features.match.service
# canary-rule: no-relative-imports
from ..trials import repository

rows = repository.all()
