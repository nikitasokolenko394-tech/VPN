from io import BytesIO
from typing import Any, List

from telegram import Update, InputFile
from telegram.constants import ParseMode
from telegram.ext import ContextTypes

from .config import Settings
from .storage import Database, Peer
from . import wireguard


def _get_deps(context: ContextTypes.DEFAULT_TYPE) -> tuple[Settings, Database]:
	settings: Settings = context.application.bot_data["settings"]
	db: Database = context.application.bot_data["db"]
	return settings, db


def _is_admin(user_id: int, settings: Settings) -> bool:
	return user_id in settings.admin_user_ids


async def cmd_start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
	settings, _ = _get_deps(context)
	text_lines: List[str] = []
	text_lines.append("Welcome to the WireGuard VPN bot.")
	text_lines.append("")
	text_lines.append("Commands:")
	text_lines.append("/new [name] - Create a new peer and receive .conf and QR code")
	text_lines.append("/my - List your peers")
	text_lines.append("/revoke <peer_id> - Revoke one of your peers")
	if settings.admin_user_ids:
		text_lines.append("")
		text_lines.append("Admin:")
		text_lines.append("/admin_list - List all peers")
		text_lines.append("/admin_revoke <peer_id> - Revoke any peer")
	await update.message.reply_text("\n".join(text_lines))


async def cmd_new(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
	settings, db = _get_deps(context)
	user = update.effective_user
	if not user:
		return
	user_id = user.id
	username = user.username
	name = " ".join(context.args).strip() if context.args else None
	if name == "":
		name = None
	active = db.count_active_peers_for_user(user_id)
	if active >= settings.max_peers_per_user:
		await update.message.reply_text(f"You reached the limit of {settings.max_peers_per_user} active peers.")
		return
	# Generate keys
	priv_b64, pub_b64 = wireguard.generate_keypair()
	# Allocate IP
	client_ip = db.get_next_available_ip(settings.wg_network_cidr, settings.server_wg_address)
	# Persist
	peer = db.create_peer(user_id=user_id, username=username, name=name, private_key=priv_b64, public_key=pub_b64, client_ip=client_ip)
	# Render config
	config_text = wireguard.render_client_config(
		client_private_key_b64=peer.private_key,
		client_ip=peer.client_ip,
		server_public_key_b64=settings.server_public_key,
		server_endpoint=settings.server_endpoint,
		client_dns=settings.client_dns,
		allowed_ips=settings.allowed_ips,
		persistent_keepalive=settings.persistent_keepalive,
	)
	# Send files
	conf_bytes = config_text.encode("utf-8")
	conf_file = BytesIO(conf_bytes)
	conf_filename = f"wg-peer-{peer.id}.conf"
	conf_file.name = conf_filename
	await update.message.reply_document(document=InputFile(conf_file, filename=conf_filename), caption=f"Peer {peer.id} {peer.name or ''} - {peer.client_ip}")
	# QR
	img = wireguard.config_as_qr_image(config_text)
	buf = BytesIO()
	img.save(buf, format="PNG")
	buf.seek(0)
	buf.name = f"wg-peer-{peer.id}.png"
	await update.message.reply_photo(photo=buf, caption="Scan this in the WireGuard app")
	# Apply to server if enabled
	if settings.apply_peers_to_server:
		try:
			wireguard.apply_peer_to_server(peer.public_key, peer.client_ip, settings.wg_interface)
			db.mark_applied(peer.id, True)
			wireguard.append_peer_to_config_file(settings.wg_config_path, peer.id, peer.public_key, peer.client_ip)
			await update.message.reply_text("Applied to server.")
		except Exception as e:
			await update.message.reply_text(f"Warning: failed to apply to server: {e}")


async def cmd_my(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
	_, db = _get_deps(context)
	user = update.effective_user
	if not user:
		return
	peers = db.list_peers_for_user(user.id, include_revoked=True)
	if not peers:
		await update.message.reply_text("You have no peers yet. Use /new [name]")
		return
	lines: list[str] = []
	for p in peers:
		status = "revoked" if p.revoked else ("applied" if p.applied else "pending")
		lines.append(f"#{p.id}: {p.name or ''} {p.client_ip} - {status} - created {p.created_at}")
	await update.message.reply_text("\n".join(lines))


async def _do_revoke(peer: Peer, settings: Settings, db: Database) -> str:
	msg_parts: list[str] = []
	if settings.apply_peers_to_server and peer.applied:
		try:
			wireguard.remove_peer_from_server(peer.public_key, settings.wg_interface)
			wireguard.remove_peer_from_config_file(settings.wg_config_path, peer.id)
			msg_parts.append("removed from server")
		except Exception as e:
			msg_parts.append(f"failed server removal: {e}")
	return ", ".join(msg_parts) if msg_parts else "revoked"


async def cmd_revoke(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
	settings, db = _get_deps(context)
	user = update.effective_user
	if not user:
		return
	if not context.args:
		await update.message.reply_text("Usage: /revoke <peer_id>")
		return
	try:
		peer_id = int(context.args[0])
	except ValueError:
		await update.message.reply_text("Peer id must be a number.")
		return
	peer = db.get_peer_by_id(peer_id)
	if not peer or peer.user_id != user.id:
		await update.message.reply_text("Peer not found.")
		return
	peer = db.revoke_peer(peer_id)  # type: ignore
	if not peer:
		await update.message.reply_text("Peer not found.")
		return
	msg = await _do_revoke(peer, settings, db)
	await update.message.reply_text(f"Peer #{peer.id} revoked: {msg}")


async def cmd_admin_list(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
	settings, db = _get_deps(context)
	user = update.effective_user
	if not user or not _is_admin(user.id, settings):
		return
	peers = db.list_all_peers()
	if not peers:
		await update.message.reply_text("No peers.")
		return
	lines: list[str] = []
	for p in peers:
		status = "revoked" if p.revoked else ("applied" if p.applied else "pending")
		lines.append(f"#{p.id} user={p.user_id} @{p.username or ''} {p.name or ''} {p.client_ip} - {status}")
	await update.message.reply_text("\n".join(lines))


async def cmd_admin_revoke(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
	settings, db = _get_deps(context)
	user = update.effective_user
	if not user or not _is_admin(user.id, settings):
		return
	if not context.args:
		await update.message.reply_text("Usage: /admin_revoke <peer_id>")
		return
	try:
		peer_id = int(context.args[0])
	except ValueError:
		await update.message.reply_text("Peer id must be a number.")
		return
	peer = db.get_peer_by_id(peer_id)
	if not peer:
		await update.message.reply_text("Peer not found.")
		return
	peer = db.revoke_peer(peer_id)  # type: ignore
	if not peer:
		await update.message.reply_text("Peer not found.")
		return
	msg = await _do_revoke(peer, settings, db)
	await update.message.reply_text(f"Peer #{peer.id} revoked: {msg}")