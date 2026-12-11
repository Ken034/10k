from pathlib import Path
from pydantic_settings import BaseSettings

# Resolve the project root .env regardless of where uvicorn is launched from.
_PROJECT_ROOT = Path(__file__).resolve().parents[2]
_ENV_FILE = _PROJECT_ROOT / ".env"


class Settings(BaseSettings):
    database_url: str = "postgresql+asyncpg://postgres:postgres@localhost:5432/sec_analyst"
    sec_user_agent: str = "SEC Analyst App contact@example.com"
    qwen_base_url: str = "https://ws-0exjku32k70c5ir6.ap-southeast-1.maas.aliyuncs.com/api/v1"
    qwen_api_key: str = ""
    qwen_model: str = "qwen-plus"
    prefetch_enabled: bool = True
    environment: str = "production"

    # Public URL of the frontend (used in magic links and unsubscribe pages).
    frontend_base_url: str = "http://localhost:5173"
    frontend_origins: str = "http://localhost:5173,http://localhost:4173"
    api_base_url: str = "http://localhost:8000"

    # Auth / sessions
    session_secret: str = "dev-insecure-session-secret-change-me"
    session_cookie_name: str = "comlb_session"
    session_ttl_days: int = 30
    magic_link_ttl_minutes: int = 15
    magic_link_rate_limit: int = 3
    cookie_secure: bool = False
    cookie_samesite: str = "lax"

    # Mail
    mailer: str = "dryrun"  # dryrun | smtp | resend
    mail_from: str = "COMLB Reports <reports@localhost>"
    mail_dryrun_dir: str = ""
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_username: str = ""
    smtp_password: str = ""
    smtp_use_tls: bool = True
    resend_api_key: str = ""
    unsubscribe_secret: str = ""

    # Filing watcher
    watcher_enabled: bool = True
    watcher_hour: int = 6
    watcher_lookback_days: int = 30
    chromium_bin: str = ""

    # Weekly screen job (Render Cron calls POST /api/jobs/weekly-screen)
    cron_token: str = ""
    # Anonymous feed identity for visitors without a magic-link session.
    anon_cookie_name: str = "comlb_anon"
    feed_exploration_ratio: float = 0.18

    class Config:
        env_file = str(_ENV_FILE)


settings = Settings()
