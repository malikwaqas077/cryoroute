from __future__ import annotations

from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="CRYOROUTE_", env_file=None, extra="ignore")

    base_path: str = "/cryoroute"
    frontend_dist: Path = ROOT / "frontend" / "dist"
    results_dir: Path = ROOT / "backend" / "results"
    assistant_daily_limit: int = 40
    assistant_model: str = "claude-sonnet-5-5"
    plan_time_limit_s: float = 6.0
    log_level: str = "INFO"


settings = Settings()
