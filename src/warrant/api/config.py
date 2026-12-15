from functools import cached_property
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="WARRANT_", env_file=ROOT / ".env", extra="ignore")

    var_dir: Path = ROOT / "var"
    collect: bool = False
    session_ttl_s: int = 1800
    max_events: int = 20_000
    step_up_ttl_s: int = 300
    step_up_attempts: int = 3
    model_dir: Path = ROOT / "models"
    results_path: Path = ROOT / "eval" / "results.json"
    data_dir: Path = ROOT / "data"
    web_dist: Path = ROOT / "web" / "dist"
    cors_origins: str = "http://localhost:5173"

    @cached_property
    def db_path(self) -> Path:
        return self.var_dir / "warrant.db"

    @cached_property
    def approval_file(self) -> Path:
        return self.var_dir / "approval_token"

    @cached_property
    def keys_dir(self) -> Path:
        return self.var_dir / "keys"

    @cached_property
    def agents_file(self) -> Path:
        """JSON object: keyid -> {"key": base64url Ed25519 public key, "agent": name}."""
        return self.var_dir / "agents.json"
