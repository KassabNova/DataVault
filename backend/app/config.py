from pathlib import Path

from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    database_url: str = "sqlite+aiosqlite:///./data/store.db"
    # Root for large local data: TCGCSV files and archives, image mirror (E7).
    data_dir: Path = Path("./data")
    # E7: image mirror root. Empty = <data_dir>/images. In Docker it's its own host bind mount (TCG_IMAGES_HOST_DIR),
    # shared read-only with nginx, so the ~40 GB of images can live on the large disk without moving the database.
    images_dir: Path | None = None
    default_locale: str = "es"
    currency: str = "MXN"
    # Kept only as the initial default; the live value is the `usd_to_mxn`
    # setting edited on the admin Settings page.
    usd_to_mxn: float = 17.5
    sync_schedule_hours: int = 6
    # Contact address sent in the User-Agent of TCGCSV and image downloads.
    contact_email: str = "ckassabandre@gmail.com"

    # Environment: development | test | production. Production refuses to
    # start without a real TCG_SECRET_KEY.
    env: str = "development"
    secret_key: str = ""
    # Base URL for links in emails (set-password, order status).
    public_base_url: str = "http://localhost"
    # Nightly backups (E6 R5): a folder on a second disk with a .tcg-backup-disk
    # marker. Same-device backups are refused unless explicitly allowed (tests).
    backup_dir: Path | None = None
    backup_allow_same_device: bool = False
    # Optional off-site copy after the local backup, e.g. "b2:sector-seven" (rclone remote).
    rclone_remote: str = ""
    # Calendar day for reports and the sales history (app.store_time).
    store_timezone: str = "America/Mexico_City"
    # Email: "file" writes .eml files to data/outbox; "brevo" uses Brevo's HTTP
    # API (key in backend/.env); "smtp" sends through any SMTP relay.
    email_backend: str = "file"
    brevo_api_key: str = ""
    email_from: str = "Sector Seven <hola@sectorseven.mx>"
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    # E19 Mercado Pago (Checkout API, Orders). Test and production apps have different credentials; the access
    # token and webhook secret stay in backend/.env, the public key goes to the browser (MercadoPago.js).
    mp_access_token: str = ""
    mp_public_key: str = ""
    mp_webhook_secret: str = ""
    mp_api_base: str = "https://api.mercadopago.com"
    mp_state_id: str = "MX-JAL"          # payer location sent with every order (Zapopan)
    mp_pending_days: int = 3             # how long an OXXO / SPEI payment can be paid (payment expiration_time)
    # Addresses allowed to set CF-Connecting-IP (the cloudflared container / localhost).
    trusted_proxies: str = "127.0.0.1,::1"
    # Comma-separated origins allowed to call the API from a browser (E0 R4.5).
    # The site and API share one host, so this is only for dev servers.
    cors_origins: str = "http://localhost:5173"

    class Config:
        env_prefix = "TCG_"
        # Local secrets (git-ignored). Real environment variables win.
        env_file = Path(__file__).resolve().parent.parent / ".env"
        extra = "ignore"


settings = Settings()

OLD_DEFAULT_SECRET = "tcg-store-secret-change-in-production"
_DEV_SECRET = "dev-only-secret-not-for-production-use-0123456789"


def secret_key() -> str:
    """The token signing key. Outside development and test it must be set and
    must not be the old hardcoded default (E0 R3.2)."""
    key = settings.secret_key
    if key and key != OLD_DEFAULT_SECRET:
        return key
    if settings.env in ("development", "test"):
        return _DEV_SECRET
    raise RuntimeError("TCG_SECRET_KEY must be set (and not the old default) when TCG_ENV=" + settings.env)
