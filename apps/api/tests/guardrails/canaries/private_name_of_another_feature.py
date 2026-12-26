# canary-module: trialsieve.features.match.service
# canary-rule: feature-isolation
# canary-public-api: trials=router,get_trial
from trialsieve.features.trials import repository

rows = repository.all()
