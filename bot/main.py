import asyncio
import logging
import os

from telegram.ext import Application, CommandHandler

from .config import load_settings
from .storage import Database
from . import handlers


logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
logger = logging.getLogger("vpn-bot")


def main() -> None:
	settings = load_settings()
	if not settings.telegram_bot_token:
		raise SystemExit("TELEGRAM_BOT_TOKEN is required")
	if not settings.server_public_key or not settings.server_endpoint:
		logger.warning("SERVER_PUBLIC_KEY and SERVER_ENDPOINT are required for generating configs.")
	# Storage
	data_dir = settings.data_dir or "./data"
	os.makedirs(data_dir, exist_ok=True)
	db = Database(settings.database_file)
	# Telegram app
	application = Application.builder().token(settings.telegram_bot_token).build()
	application.bot_data["settings"] = settings
	application.bot_data["db"] = db
	# Handlers
	application.add_handler(CommandHandler("start", handlers.cmd_start))
	application.add_handler(CommandHandler("new", handlers.cmd_new))
	application.add_handler(CommandHandler("my", handlers.cmd_my))
	application.add_handler(CommandHandler("revoke", handlers.cmd_revoke))
	application.add_handler(CommandHandler("admin_list", handlers.cmd_admin_list))
	application.add_handler(CommandHandler("admin_revoke", handlers.cmd_admin_revoke))
	# Run
	logger.info("Starting Telegram WireGuard bot")
	application.run_polling(close_loop=False)


if __name__ == "__main__":
	main()