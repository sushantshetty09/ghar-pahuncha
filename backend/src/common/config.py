"""Runtime configuration read from environment variables."""

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class ModelConfig:
    provider: str
    model_id: str


def get_model_config() -> ModelConfig:
    return ModelConfig(
        provider=os.environ.get("MODEL_PROVIDER", "bedrock"),
        model_id=os.environ.get("MODEL_ID", ""),
    )
