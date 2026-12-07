"""Configuration for the Sangstone bot — env vars only, no secrets in code.

Tokens/keys are read from the environment (or a local .env file, never
committed). Both Telegram and Bale need their own token, and Digikala needs
its own key/panel session.

Cloud deployment: the real Telegram/Bale tokens live in the Secure Vault
as connectors custom.telegram / custom.bale. When USE_VAULT_TOKENS=1,
settings fetch a short-lived surrogate for each token at startup via
dynamic_credential_entry() — the surrogate is swapped for the real token
by the egress proxy, and no real token ever lands in .env, a unit file
or a log. The surrogate colon must stay unencoded in request URLs
(see notifier.py / the connector docs). Nothing here contacts any service
except that surrogate lookup, and only when USE_VAULT_TOKENS=1.
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

# httpx (used by python-telegram-bot and by the Bale sender) parses
# NO_PROXY/no_proxy as URL patterns and crashes on bracketed IPv6
# entries such as "[::1]" that some VM environments set. Normalise
# those two variables to plain hosts; proxy settings themselves are
# left untouched.
for _proxy_var in ("NO_PROXY", "no_proxy"):
    if "[" in os.environ.get(_proxy_var, ""):
        os.environ[_proxy_var] = "localhost,127.0.0.1"

TEHRAN_TZ = "Asia/Tehran"
STORE_NAME = "سنگستوون"
STORE_NAME_EN = "Sangestoon"
BASALAM_SHOP = os.environ.get("BASALAM_SHOP", "javaheri_masih")
BOT_NAME_FA = "پیام‌های دیجی‌کالا"


def _float(name: str, default: float) -> float:
    try:
        return float(os.environ.get(name, default))
    except ValueError:
        return default


def _ids(name: str) -> list[int]:
    raw = os.environ.get(name, "")
    out: list[int] = []
    for part in raw.replace(",", " ").split():
        try:
            out.append(int(part))
        except ValueError:
            continue
    return out


def _vault_surrogate(connector: str) -> str:
    """Fetch a short-lived surrogate token from the Secure Vault.

    Only used when USE_VAULT_TOKENS=1. Returns "" on any failure so the
    caller falls back to the env token / reports a clear error.
    """
    if os.environ.get("USE_VAULT_TOKENS", "").lower() not in ("1", "true", "yes"):
        return ""
    try:
        import sys
        sys.path.insert(0, "/opt/muse/skills/custom-connector-setup/bin")
        from dynamic_credentials import dynamic_credential_entry
        return str(dynamic_credential_entry(connector)["surrogate"]).strip()
    except Exception:
        return ""


@dataclass
class Settings:
    telegram_token: str = field(default_factory=lambda: os.environ.get("TELEGRAM_BOT_TOKEN", "") or _vault_surrogate("custom.telegram"))
    bale_token: str = field(default_factory=lambda: os.environ.get("BALE_BOT_TOKEN", "") or _vault_surrogate("custom.bale"))
    digikala_tokens_file: str = field(default_factory=lambda: os.environ.get(
        # Project-relative, NOT ~-based: under systemd HOME=/root, so ~
        # would resolve to /root and the tokens file would not be found.
        "DIGIKALA_TOKENS_FILE", str(Path(__file__).resolve().parent / "secrets" / "digikala_tokens.json")))
    digikala_seller_code: str = field(default_factory=lambda: os.environ.get("DIGIKALA_SELLER_CODE", ""))
    digikala_api_key: str = field(default_factory=lambda: os.environ.get("DIGIKALA_API_KEY", ""))
    digikala_panel_session: str = field(default_factory=lambda: os.environ.get("DIGIKALA_PANEL_SESSION", ""))
    digikala_panel_base_url: str = field(
        default_factory=lambda: os.environ.get("DIGIKALA_PANEL_BASE_URL", "https://seller.digikala.com")
    )
    basalam_api_key: str = field(default_factory=lambda: os.environ.get("BASALAM_API_KEY", ""))
    # Commission is configurable per store/category; 0.25 is only the
    # default observed for one Sangestoon item, NOT a universal Digikala rate.
    commission_rate: float = field(default_factory=lambda: _float("DIGIKALA_COMMISSION_RATE", 0.25))
    mock_mode: bool = field(
        default_factory=lambda: os.environ.get("DIGIKALA_MOCK_MODE", "true").lower() in ("1", "true", "yes")
    )
    database_path: str = field(default_factory=lambda: os.environ.get("DATABASE_PATH", "data/sangstone.db"))
    admin_ids: list[int] = field(default_factory=lambda: _ids("TELEGRAM_ADMIN_IDS"))
    timezone: str = field(default_factory=lambda: os.environ.get("TIMEZONE", TEHRAN_TZ))
    log_level: str = field(default_factory=lambda: os.environ.get("LOG_LEVEL", "INFO"))

    @property
    def has_telegram(self) -> bool:
        return bool(self.telegram_token)

    @property
    def has_bale(self) -> bool:
        return bool(self.bale_token)

    @property
    def live_digikala(self) -> bool:
        """Live Digikala access needs a saved tokens file AND mock mode off."""
        return bool(self.digikala_tokens_file) and Path(self.digikala_tokens_file).exists() and not self.mock_mode

    def data_dir(self) -> Path:
        p = Path(self.database_path).parent
        p.mkdir(parents=True, exist_ok=True)
        return p


settings = Settings()
