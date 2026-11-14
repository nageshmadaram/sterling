from pydantic import field_validator
from pydantic_settings import BaseSettings
from typing import List
from urllib.parse import urlsplit


class Settings(BaseSettings):
    environment: str = "development"
    real_public_data: bool = True
    default_underlying: str = "NIFTY"
    log_level: str = "INFO"
    log_json: bool = False  # opt-in structured JSON logging (Phase 2 observability)
    database_url: str = ""       # SQLAlchemy URL; empty → dedicated sqlite file (Postgres-ready)
    use_sqlalchemy: bool = False  # Phase 5 dual-write flag (default OFF)
    enable_event_bus: bool = False  # Phase 3 live event bus + agents wiring (default OFF)
    cors_origins: List[str] = ["http://localhost:5173", "http://localhost:3000"]
    exchange_adapter: str = "zerodha"  # the only adapter in this build

    # Comma-separated strategies the Snapback/Supertrend lane subsystem lets
    # ORIGINATE new exposure (app.core.focus; blank = both). This is not the
    # production allowlist, which is app.core.release_scope and also covers Gamma
    # Unwind. Retired engines keep managing, reconciling and exiting what they hold.
    sterling_focused_strategies: str = ""

    max_contracts: int = 10
    max_position_pct: float = 0.05
    default_capital: float = 100_000.0

    # TrueData market-data credentials/configuration. Credentials are loaded
    # from environment/.env and are never committed to the repository.
    truedata_username: str = ""
    truedata_password: str = ""
    truedata_auth_url: str = "https://auth.truedata.in/token"
    truedata_history_base_url: str = "https://history.truedata.in"
    truedata_market_api_base_url: str = "https://api.truedata.in"
    truedata_timeout_seconds: float = 30.0

    @field_validator("cors_origins", mode="before")
    @classmethod
    def _parse_cors(cls, v):
        if isinstance(v, str):
            stripped = v.strip()
            if stripped.startswith("["):
                import json
                try:
                    return json.loads(stripped)
                except Exception:
                    pass
            return [s.strip().strip('"\'') for s in stripped.split(",") if s.strip()]
        return v

    @field_validator("cors_origins", mode="after")
    @classmethod
    def _require_explicit_trusted_origins(cls, origins: List[str]) -> List[str]:
        """Never turn an operator typo or wildcard into credentialed CORS trust.

        Canonical public web can use same-origin fetch without CORS.
        Cross-origin browser clients must be listed explicitly as complete
        scheme + authority, without userinfo, path, query or fragment.
        """
        valid: List[str] = []
        for value in origins:
            if not isinstance(value, str):
                raise ValueError("CORS origins must be explicit URI strings")
            origin = value.strip()
            try:
                parsed = urlsplit(origin)
                hostname = (parsed.hostname or "").lower()
                port = parsed.port  # raises ValueError for malformed ports
            except ValueError:
                raise ValueError("Invalid CORS origin") from None
            local = hostname in {"localhost", "127.0.0.1", "::1"}
            authority = parsed.netloc
            if (
                not origin
                or "*" in origin
                or origin.lower() == "null"
                or parsed.scheme not in {"http", "https"}
                or (parsed.scheme == "http" and not local)
                or not hostname
                or parsed.username is not None
                or parsed.password is not None
                or parsed.path
                or parsed.query
                or parsed.fragment
                or any(char.isspace() for char in origin)
                or not authority
            ):
                raise ValueError("CORS origin must be an explicit trusted HTTPS origin")
            if origin not in valid:
                valid.append(origin)
        return valid

    model_config = {
        "env_file": ".env",
        "env_file_encoding": "utf-8",
        "extra": "ignore",
    }


settings = Settings()
