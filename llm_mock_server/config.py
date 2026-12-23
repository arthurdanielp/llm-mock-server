import os
from pathlib import Path
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

Name = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9._/-]+$")]
Milliseconds = Annotated[int, Field(ge=0)]


class Settings(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, hide_input_in_errors=True)


class Scenario(Settings):
    delay_ms: Milliseconds = 0


class Reply(Scenario):
    content: str
    chunk_size: int = Field(default=8, ge=1)
    chunk_delay_ms: Milliseconds = 0


class Failure(Scenario):
    status: Literal[400, 401, 429, 500, 503]
    message: str = Field(min_length=1)


class Config(Settings):
    models: list[Name] = Field(min_length=1)
    default_scenario: Name
    scenarios: dict[Name, Reply | Failure]

    @model_validator(mode="after")
    def check_references(self):
        if len(set(self.models)) != len(self.models):
            raise ValueError("Duplicate model names")
        if self.default_scenario not in self.scenarios:
            raise ValueError("Unknown default scenario")
        return self


def load_config() -> Config:
    path = Path(os.getenv("LLM_MOCK_CONFIG", Path(__file__).with_name("default.json")))
    data = Config.model_validate_json(path.read_bytes())
    override = os.getenv("LLM_MOCK_DEFAULT_SCENARIO")
    if override is not None:
        if override not in data.scenarios:
            raise ValueError("Unknown LLM_MOCK_DEFAULT_SCENARIO")
        data.default_scenario = override
    return data
