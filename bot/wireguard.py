import base64
import subprocess
from io import BytesIO
from typing import Optional

import qrcode
from PIL import Image
from nacl.public import PrivateKey


def generate_keypair() -> tuple[str, str]:
	priv = PrivateKey.generate()
	priv_b64 = base64.b64encode(bytes(priv)).decode("ascii")
	pub_b64 = base64.b64encode(bytes(priv.public_key)).decode("ascii")
	return priv_b64, pub_b64


def render_client_config(
	client_private_key_b64: str,
	client_ip: str,
	server_public_key_b64: str,
	server_endpoint: str,
	client_dns: str,
	allowed_ips: str,
	persistent_keepalive: int,
) -> str:
	lines: list[str] = []
	lines.append("[Interface]")
	lines.append(f"PrivateKey = {client_private_key_b64}")
	lines.append(f"Address = {client_ip}/32")
	if client_dns:
		lines.append(f"DNS = {client_dns}")
	lines.append("")
	lines.append("[Peer]")
	lines.append(f"PublicKey = {server_public_key_b64}")
	lines.append(f"AllowedIPs = {allowed_ips}")
	if server_endpoint:
		lines.append(f"Endpoint = {server_endpoint}")
	if persistent_keepalive and persistent_keepalive > 0:
		lines.append(f"PersistentKeepalive = {persistent_keepalive}")
	return "\n".join(lines) + "\n"


def config_as_qr_image(config_text: str) -> Image.Image:
	qr = qrcode.QRCode(version=None, error_correction=qrcode.constants.ERROR_CORRECT_Q, box_size=10, border=2)
	qr.add_data(config_text)
	qr.make(fit=True)
	img = qr.make_image(fill_color="black", back_color="white")
	return img


def apply_peer_to_server(public_key_b64: str, client_ip: str, interface: str) -> None:
	# Requires CAP_NET_ADMIN/root and wg installed
	cmd = ["wg", "set", interface, "peer", public_key_b64, "allowed-ips", f"{client_ip}/32"]
	subprocess.run(cmd, check=True, capture_output=True)


def remove_peer_from_server(public_key_b64: str, interface: str) -> None:
	cmd = ["wg", "set", interface, "peer", public_key_b64, "remove"]
	subprocess.run(cmd, check=True, capture_output=True)


def append_peer_to_config_file(
	config_path: str,
	peer_id: int,
	public_key_b64: str,
	client_ip: str,
) -> None:
	block = []
	block.append("")
	block.append(f"# Added by telegram-wg-bot peer_id={peer_id}")
	block.append("[Peer]")
	block.append(f"PublicKey = {public_key_b64}")
	block.append(f"AllowedIPs = {client_ip}/32")
	block.append("")
	with open(config_path, "a", encoding="utf-8") as f:
		f.write("\n".join(block))


def remove_peer_from_config_file(config_path: str, peer_id: int) -> None:
	try:
		with open(config_path, "r", encoding="utf-8") as f:
			lines = f.read().splitlines()
	except FileNotFoundError:
		return
	start_marker = f"# Added by telegram-wg-bot peer_id={peer_id}"
	new_lines: list[str] = []
	in_block = False
	for line in lines:
		if not in_block and line.strip() == start_marker:
			in_block = True
			continue
		if in_block:
			# Consume until next blank line followed by a section or end
			if line.strip().startswith("[") and line.strip().endswith("]"):
				in_block = False
				new_lines.append(line)
				continue
			if line.strip() == "" and (len(new_lines) == 0 or new_lines[-1].strip() == ""):
				continue
			else:
				continue
		new_lines.append(line)
	with open(config_path, "w", encoding="utf-8") as f:
		f.write("\n".join(new_lines) + "\n")