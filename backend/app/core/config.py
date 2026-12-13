from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

PRODUCT_VERSION = "0.8.0-dev"
PRODUCT_STAGE = "V0.8_MARKET_COVERAGE_CANDIDATE"

ROOT = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="VC_", env_file=ROOT / ".env", extra="ignore")

    database_url: str = ""
    host: str = "127.0.0.1"
    port: int = 3000
    http_timeout: float = Field(35, gt=0, le=90)
    request_interval: float = Field(0.5, ge=0.25)
    quote_provider: Literal["ths", "ifind", "tencent"] = "ths"
    ifind_free_confirmed: bool = False
    ifind_refresh_token: SecretStr = SecretStr("")
    local_model: str = ""
    mobile_token: SecretStr = SecretStr("")
    run_daily_worker: bool = False
    daily_worker_budget: int = Field(12, ge=0, le=40)
    cache_hours: int = Field(12, ge=0)
    data_dir: Path = ROOT / "data"

    @property
    def db_url(self) -> str:
        return self.database_url or f"sqlite:///{(self.data_dir / 'valuecompass.sqlite3').as_posix()}"


@lru_cache
def settings() -> Settings:
    return Settings()
