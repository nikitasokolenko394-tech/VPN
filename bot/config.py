import os
from dataclasses import dataclass
from typing import List
from dotenv import load_dotenv


load_dotenv()


def _get_bool(value: str, default: bool) -> bool:
    if value is None:
        return default
    lowered = value.strip().lower()
    return lowered in {"1", "true", "yes", "y", "on"}


def _get_int(value: str, default: int) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def _split_ids(value: str) -> List[int]:
    if not value:
        return []
    ids: List[int] = []
    for part in value.split(","):
        part = part.strip()
        if not part:
            continue
        try:
            ids.append(int(part))
        except ValueError:
            continue
    return ids


@dataclass(frozen=True)
class Settings:
    telegram_bot_token: str
    admin_user_ids: List[int]

    server_public_key: str
    server_endpoint: str
    server_wg_address: str

    wg_network_cidr: str
    client_dns: str
    allowed_ips: str
    persistent_keepalive: int
    max_peers_per_user: int

    apply_peers_to_server: bool
    wg_interface: str
    wg_config_path: str

    data_dir: str
    database_file: str


def load_settings() -> Settings:
    return Settings(
        telegram_bot_token=os.getenv("TELEGRAM_BOT_TOKEN", ""),
        admin_user_ids=_split_ids(os.getenv("ADMIN_USER_IDS", "")),
        server_public_key=os.getenv("SERVER_PUBLIC_KEY", ""),
        server_endpoint=os.getenv("SERVER_ENDPOINT", ""),
        server_wg_address=os.getenv("SERVER_WG_ADDRESS", "10.8.0.1"),
        wg_network_cidr=os.getenv("WG_NETWORK_CIDR", "10.8.0.0/24"),
        client_dns=os.getenv("CLIENT_DNS", "1.1.1.1"),
        allowed_ips=os.getenv("ALLOWED_IPS", "0.0.0.0/0, ::/0"),
        persistent_keepalive=_get_int(os.getenv("PERSISTENT_KEEPALIVE", "25"), 25),
        max_peers_per_user=_get_int(os.getenv("MAX_PEERS_PER_USER", "3"), 3),
        apply_peers_to_server=_get_bool(os.getenv("APPLY_PEERS_TO_SERVER", "false"), False),
        wg_interface=os.getenv("WG_INTERFACE", "wg0"),
        wg_config_path=os.getenv("WG_CONFIG_PATH", "/etc/wireguard/wg0.conf"),
        data_dir=os.getenv("DATA_DIR", "./data"),
        database_file=os.getenv("DATABASE_FILE", "./data/vpn_bot.db"),
    )