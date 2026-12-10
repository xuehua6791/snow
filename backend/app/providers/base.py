from dataclasses import dataclass
from datetime import datetime
from typing import Protocol


@dataclass(frozen=True)
class Call:
    dataset: str
    publisher: str
    function: str
    arguments: dict[str, str]
    variant: str = ""


@dataclass(frozen=True)
class Response:
    version: str
    retrieved_at: datetime
    rows: list[dict]
    cached: bool = False


class FetchError(Exception):
    pass


class Provider(Protocol):
    def fetch(self, call: Call, *, refresh: bool = False) -> Response: ...
