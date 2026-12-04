import os
import ssl
from pathlib import Path
from datetime import timedelta
from dotenv import load_dotenv

# Backend directory
BASE_DIR = Path(__file__).resolve().parent

# Load environment variables
load_dotenv(BASE_DIR / ".env")

# Supabase SSL certificate
SSL_CERT_PATH = BASE_DIR / "supabase-ca.crt"

class Config:
    # Supabase PostgreSQL database
    SQLALCHEMY_DATABASE_URI = os.getenv("DATABASE_URL")
    if SQLALCHEMY_DATABASE_URI and SQLALCHEMY_DATABASE_URI.startswith(("postgres://", "postgresql://")):
        # A plain URL (as hosts and Supabase show it) -> use the pg8000 driver (it accepts the SSL context below).
        SQLALCHEMY_DATABASE_URI = "postgresql+pg8000://" + SQLALCHEMY_DATABASE_URI.split("://", 1)[1]

    SQLALCHEMY_TRACK_MODIFICATIONS = False

    # JWT authentication
    JWT_SECRET_KEY = os.getenv("JWT_SECRET_KEY")

    JWT_ACCESS_TOKEN_EXPIRES = timedelta(hours=8)

    # React frontend
    FRONTEND_ORIGIN = os.getenv(
        "FRONTEND_ORIGIN",
        "http://localhost:5173"
    )

    # PostgreSQL SSL configuration. Production (Render etc.): put the contents of Supabase's
    # CA certificate in the DB_CA_CERT environment variable. Locally the supabase-ca.crt file
    # is used if present. Without either (local Docker PostgreSQL, tests) no custom SSL is set up.
    SQLALCHEMY_ENGINE_OPTIONS = {"pool_pre_ping": True}
    _ca_pem = (os.getenv("DB_CA_CERT") or "").replace("\\n", "\n").strip()
    if _ca_pem:
        SQLALCHEMY_ENGINE_OPTIONS["connect_args"] = {
            "ssl_context": ssl.create_default_context(cadata=_ca_pem)
        }
    elif SSL_CERT_PATH.exists():
        SQLALCHEMY_ENGINE_OPTIONS["connect_args"] = {
            "ssl_context": ssl.create_default_context(cafile=str(SSL_CERT_PATH))
        }