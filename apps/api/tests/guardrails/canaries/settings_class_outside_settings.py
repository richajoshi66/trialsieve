# canary-module: trialsieve.pipeline.config
# canary-rule: env-only-in-settings
from pydantic_settings import BaseSettings


class PipelineSettings(BaseSettings):
    top_k: int = 30
