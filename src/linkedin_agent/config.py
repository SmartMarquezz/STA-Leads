"""Configuration for the LinkedIn agent."""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DATA_DIR = PROJECT_ROOT / "data"
DEFAULT_LEADS_DB = DEFAULT_DATA_DIR / "linkedin_leads.db"
DEFAULT_LEADS_CSV = DEFAULT_DATA_DIR / "leads.csv"
DEFAULT_SPONSORS_CSV = DEFAULT_DATA_DIR / "linkedin_sponsors.csv"
DEFAULT_AGENT_CONFIG = PROJECT_ROOT / "config" / "linkedin_agent.json"


def _env_bool(name: str, default: bool = False) -> bool:
    value = os.getenv(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


@dataclass(frozen=True)
class LinkedInAgentSettings:
    jim_profile_url: str
    feed_url: str
    sponsors_csv_path: Path
    sponsors_json_path: Path | None
    agent_config_path: Path
    leads_db_path: Path
    leads_csv_path: Path
    browser_state_path: Path
    feed_snapshot_path: Path | None
    daily_connection_limit: int
    feed_scroll_count: int
    dry_run: bool
    serper_api_key: str | None
    competitor_lookup: str  # "composite", "serper", "static"
    use_google_sponsors: bool
    log_level: str

    @classmethod
    def from_env(cls) -> LinkedInAgentSettings:
        config_path = Path(os.getenv("LINKEDIN_AGENT_CONFIG", str(DEFAULT_AGENT_CONFIG)))
        file_cfg: dict = {}
        if config_path.exists():
            file_cfg = json.loads(config_path.read_text(encoding="utf-8"))

        data_dir = Path(os.getenv("LINKEDIN_DATA_DIR", str(DEFAULT_DATA_DIR)))
        data_dir.mkdir(parents=True, exist_ok=True)

        sponsors_json = os.getenv("LINKEDIN_SPONSORS_JSON", "").strip()
        feed_snapshot = os.getenv("LINKEDIN_FEED_SNAPSHOT_PATH", "").strip()

        return cls(
            jim_profile_url=os.getenv(
                "LINKEDIN_JIM_PROFILE_URL",
                file_cfg.get("jim_profile_url", "https://www.linkedin.com/in/jim-kwiatkowski/"),
            ).strip(),
            feed_url=os.getenv(
                "LINKEDIN_FEED_URL",
                file_cfg.get("feed_url", "https://www.linkedin.com/feed/"),
            ).strip(),
            sponsors_csv_path=Path(
                os.getenv("LINKEDIN_SPONSORS_CSV", file_cfg.get("sponsors_csv", str(DEFAULT_SPONSORS_CSV)))
            ),
            sponsors_json_path=Path(sponsors_json) if sponsors_json else None,
            agent_config_path=config_path,
            leads_db_path=Path(os.getenv("LINKEDIN_LEADS_DB", str(data_dir / "linkedin_leads.db"))),
            leads_csv_path=Path(os.getenv("LINKEDIN_LEADS_CSV", str(data_dir / "leads.csv"))),
            browser_state_path=Path(
                os.getenv("LINKEDIN_BROWSER_STATE", str(PROJECT_ROOT / "credentials" / "linkedin_state.json"))
            ),
            feed_snapshot_path=Path(feed_snapshot) if feed_snapshot else None,
            daily_connection_limit=int(
                os.getenv("LINKEDIN_DAILY_CONNECTION_LIMIT", file_cfg.get("daily_connection_limit", 25))
            ),
            feed_scroll_count=int(os.getenv("LINKEDIN_FEED_SCROLL_COUNT", file_cfg.get("feed_scroll_count", 8))),
            dry_run=_env_bool("LINKEDIN_DRY_RUN", _env_bool("DRY_RUN", False)),
            serper_api_key=os.getenv("SERPER_API_KEY", "").strip() or None,
            competitor_lookup=os.getenv(
                "LINKEDIN_COMPETITOR_LOOKUP", file_cfg.get("competitor_lookup", "composite")
            ).strip().lower(),
            use_google_sponsors=_env_bool("LINKEDIN_USE_GOOGLE_SPONSORS", file_cfg.get("use_google_sponsors", True)),
            log_level=os.getenv("LOG_LEVEL", "INFO").strip().upper(),
        )


def get_linkedin_settings() -> LinkedInAgentSettings:
    return LinkedInAgentSettings.from_env()
