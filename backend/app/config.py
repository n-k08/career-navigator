import os
from pathlib import Path

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parents[2]
load_dotenv(PROJECT_ROOT / ".env")
_data_path = Path(os.getenv("DATA_DIR", "data"))
DATA_DIR = (_data_path if _data_path.is_absolute() else PROJECT_ROOT / _data_path).resolve()
DATA_DIR.mkdir(parents=True, exist_ok=True)
DATABASE_URL = os.getenv("DATABASE_URL", f"sqlite:///{DATA_DIR / 'careerpilot.db'}")
if DATABASE_URL.startswith("sqlite:///") and not DATABASE_URL.startswith("sqlite:////"):
    _db_path = Path(DATABASE_URL.removeprefix("sqlite:///"))
    if not _db_path.is_absolute():
        DATABASE_URL = "sqlite:///" + str((PROJECT_ROOT / _db_path).resolve())
APP_ENV = os.getenv("APP_ENV", "development")
SECRET_KEY = os.getenv("SECRET_KEY", "")
if not SECRET_KEY:
    if APP_ENV == "production":
        raise RuntimeError("SECRET_KEY must be set in production")
    secret_file = DATA_DIR / ".secret"
    if not secret_file.exists():
        import secrets

        secret_file.write_text(secrets.token_urlsafe(64))
    SECRET_KEY = secret_file.read_text().strip()
if len(SECRET_KEY) < 32:
    raise RuntimeError("SECRET_KEY must contain at least 32 characters")
COOKIE_SECURE = os.getenv("COOKIE_SECURE", "false").lower() == "true"
if APP_ENV == "production" and not COOKIE_SECURE:
    raise RuntimeError("Production requires COOKIE_SECURE=true and HTTPS")
