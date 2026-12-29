from pathlib import Path

import yaml
from pydantic import BaseModel, ConfigDict, Field
from typing import Literal

from .sensitive_data import contains_credentials


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class Inspect(StrictModel):
    pass


class Click(StrictModel):
    x: int = Field(ge=0, lt=320)
    y: int = Field(ge=0, lt=200)


TOOLS = {"inspect_target": Inspect, "click": Click}
Name = Literal["inspect_target", "click"]


class Policy(StrictModel):
    version: int = Field(ge=1, le=1)
    allow: list[Name]
    deny: list[Name]


class UniqueLoader(yaml.SafeLoader):
    def construct_mapping(self, node, deep=False):
        result = super().construct_mapping(node, deep)
        if len(result) != len(node.value):
            raise ValueError("duplicate key")
        return result


def decide(path: Path, name: str, args: dict) -> str:
    if contains_credentials(args):
        return "sensitive_data_detected"
    if name not in TOOLS:
        return "unsupported_tool"
    try:
        TOOLS[name].model_validate(args)
    except ValueError:
        return "invalid_arguments"
    try:
        raw = yaml.load(path.read_text(encoding="utf8"), Loader=UniqueLoader)
        policy = Policy.model_validate(raw)
    except (OSError, ValueError, yaml.YAMLError, RecursionError, TypeError):
        return "invalid_policy"
    if name in policy.deny or name not in policy.allow:
        return "denied"
    return "allow"
