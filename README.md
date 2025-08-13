### Telegram WireGuard VPN Bot

A Telegram bot that generates WireGuard client configs, stores peers in SQLite, sends .conf files and QR codes, and can optionally apply peers to a running server via `wg` and persist to `wg0.conf`.

#### Features
- Create new WireGuard peers via `/new [name]`
- List your peers with `/my`
- Revoke a peer with `/revoke <peer_id>`
- Download `.conf` and QR code for mobile
- Optional: apply to server (wg set) and persist to config file (admin-controlled)

#### Prerequisites
- Python 3.10+
- A running WireGuard server (optional for apply mode)
- Telegram Bot token from BotFather

#### Install
```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

#### Configure
1) Copy env template and fill values
```bash
cp .env.example .env
```

2) Required variables in `.env`:
- `TELEGRAM_BOT_TOKEN`: Bot token from BotFather
- `SERVER_PUBLIC_KEY`: WireGuard server public key (base64)
- `SERVER_ENDPOINT`: Public endpoint in host:port form (e.g., vpn.example.com:51820)

Recommended:
- `WG_NETWORK_CIDR` (default: 10.8.0.0/24)
- `SERVER_WG_ADDRESS` (default: 10.8.0.1)
- `ADMIN_USER_IDS` (comma-separated Telegram user ids)

Optional:
- `APPLY_PEERS_TO_SERVER` (true/false, default: false)
- `WG_INTERFACE` (default: wg0)
- `WG_CONFIG_PATH` (default: /etc/wireguard/wg0.conf)
- `CLIENT_DNS` (default: 1.1.1.1)
- `ALLOWED_IPS` (default: 0.0.0.0/0, ::/0)
- `PERSISTENT_KEEPALIVE` (default: 25)
- `MAX_PEERS_PER_USER` (default: 3)

#### Run
```bash
source .venv/bin/activate
python -m bot.main
```

The bot will create a SQLite database in `data/vpn_bot.db`.

#### Permissions for apply mode
To allow the bot to apply peers to a running server:
- Run the process as root (or grant CAP_NET_ADMIN to the Python interpreter)
- Ensure `wg` and `wg-quick` are installed
- Ensure `WG_CONFIG_PATH` is writable for persistence (optional)

#### Commands
- `/start` Show help
- `/new [name]` Create a new peer
- `/my` List your peers
- `/revoke <peer_id>` Revoke your peer
- `/admin_list` Admin: list all peers
- `/admin_revoke <peer_id>` Admin: revoke any peer

#### Notes
- IPs are allocated from `WG_NETWORK_CIDR` and exclude `SERVER_WG_ADDRESS`
- If `APPLY_PEERS_TO_SERVER=false`, the bot only generates configs and QR codes
- Revoking in apply mode removes the peer from `wg` and the config file if possible