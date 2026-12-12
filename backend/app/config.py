from pathlib import Path

from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    database_url: str = "sqlite+aiosqlite:///./data/store.db"
    # Root for large local data: TCGCSV files and archives, image mirror (E7).
    data_dir: Path = Path("./data")
    default_locale: str = "es"
    currency: str = "MXN"
    # Kept only as the initial default; the live value is the `usd_to_mxn`
    # setting edited on the admin Settings page.
    usd_to_mxn: float = 17.5
    sync_schedule_hours: int = 6
    # Contact address sent in the User-Agent of TCGCSV and image downloads.
    contact_email: str = "ckassabandre@gmail.com"

    class Config:
        env_prefix = "TCG_"


settings = Settings()
