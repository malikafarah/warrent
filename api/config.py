"""Settings, read from environment variables / the repo-root .env file (see .env.example)."""
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ROOT / ".env", extra="ignore")

    database_url: str = ""                    # empty -> local SQLite file (no Docker needed)
    redis_url: str = ""                       # empty -> in-process memory
    cors_origins: str = "http://localhost:3000"
    warrant_keep_raw: bool = False            # write raw session files (training-data collection only; DPDP)
    session_ttl_s: int = 1800

    @property
    def db_url(self) -> str:
        if self.database_url:
            # accept plain postgres:// or postgresql:// and use the psycopg3 driver
            u = self.database_url
            for pre in ("postgres://", "postgresql://"):
                if u.startswith(pre):
                    return "postgresql+psycopg://" + u[len(pre):]
            return u
        return f"sqlite:///{ROOT / 'data' / 'warrant.db'}"

    @property
    def origins(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


settings = Settings()
