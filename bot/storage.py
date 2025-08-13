import os
import sqlite3
import threading
import time
import ipaddress
from dataclasses import dataclass
from typing import List, Optional, Tuple, Dict, Any


@dataclass
class Peer:
	id: int
	user_id: int
	username: Optional[str]
	name: Optional[str]
	private_key: str
	public_key: str
	client_ip: str
	created_at: str
	revoked: int
	revoked_at: Optional[str]
	applied: int


class Database:
	def __init__(self, database_path: str) -> None:
		self._database_path = database_path
		self._lock = threading.Lock()
		parent_dir = os.path.dirname(database_path)
		if parent_dir and not os.path.exists(parent_dir):
			os.makedirs(parent_dir, exist_ok=True)
		self._conn = sqlite3.connect(database_path, check_same_thread=False)
		self._conn.row_factory = sqlite3.Row
		self._initialize_schema()

	def _initialize_schema(self) -> None:
		cursor = self._conn.cursor()
		cursor.execute(
			"""
			CREATE TABLE IF NOT EXISTS peers (
				id INTEGER PRIMARY KEY AUTOINCREMENT,
				user_id INTEGER NOT NULL,
				username TEXT,
				name TEXT,
				private_key TEXT NOT NULL,
				public_key TEXT NOT NULL,
				client_ip TEXT NOT NULL,
				created_at TEXT NOT NULL,
				revoked INTEGER NOT NULL DEFAULT 0,
				revoked_at TEXT,
				applied INTEGER NOT NULL DEFAULT 0
			);
			"""
		)
		cursor.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_peers_public_key ON peers(public_key);")
		cursor.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_peers_client_ip ON peers(client_ip);")
		cursor.execute("CREATE INDEX IF NOT EXISTS idx_peers_user_id ON peers(user_id);")
		self._conn.commit()

	def _row_to_peer(self, row: sqlite3.Row) -> Peer:
		return Peer(
			id=row["id"],
			user_id=row["user_id"],
			username=row["username"],
			name=row["name"],
			private_key=row["private_key"],
			public_key=row["public_key"],
			client_ip=row["client_ip"],
			created_at=row["created_at"],
			revoked=row["revoked"],
			revoked_at=row["revoked_at"],
			applied=row["applied"],
		)

	def get_next_available_ip(self, network_cidr: str, server_ip: str) -> str:
		network = ipaddress.ip_network(network_cidr, strict=False)
		server = ipaddress.ip_address(server_ip)
		used_ips = set()
		with self._lock:
			cursor = self._conn.cursor()
			cursor.execute("SELECT client_ip FROM peers WHERE revoked = 0;")
			for row in cursor.fetchall():
				used_ips.add(ipaddress.ip_address(row["client_ip"]))
		# Iterate usable hosts in network
		for host in network.hosts():
			if host == server:
				continue
			if host in used_ips:
				continue
			return str(host)
		raise RuntimeError("No available IPs in the configured WG network")

	def count_active_peers_for_user(self, user_id: int) -> int:
		with self._lock:
			cursor = self._conn.cursor()
			cursor.execute("SELECT COUNT(1) FROM peers WHERE user_id = ? AND revoked = 0;", (user_id,))
			row = cursor.fetchone()
			return int(row[0]) if row else 0

	def list_peers_for_user(self, user_id: int, include_revoked: bool = False) -> List[Peer]:
		with self._lock:
			cursor = self._conn.cursor()
			if include_revoked:
				cursor.execute("SELECT * FROM peers WHERE user_id = ? ORDER BY id DESC;", (user_id,))
			else:
				cursor.execute("SELECT * FROM peers WHERE user_id = ? AND revoked = 0 ORDER BY id DESC;", (user_id,))
			rows = cursor.fetchall()
			return [self._row_to_peer(r) for r in rows]

	def list_all_peers(self) -> List[Peer]:
		with self._lock:
			cursor = self._conn.cursor()
			cursor.execute("SELECT * FROM peers ORDER BY id DESC;")
			rows = cursor.fetchall()
			return [self._row_to_peer(r) for r in rows]

	def get_peer_by_id(self, peer_id: int) -> Optional[Peer]:
		with self._lock:
			cursor = self._conn.cursor()
			cursor.execute("SELECT * FROM peers WHERE id = ?;", (peer_id,))
			row = cursor.fetchone()
			return self._row_to_peer(row) if row else None

	def mark_applied(self, peer_id: int, applied: bool) -> None:
		with self._lock:
			cursor = self._conn.cursor()
			cursor.execute("UPDATE peers SET applied = ? WHERE id = ?;", (1 if applied else 0, peer_id))
			self._conn.commit()

	def create_peer(self, user_id: int, username: Optional[str], name: Optional[str], private_key: str, public_key: str, client_ip: str) -> Peer:
		# Loop to avoid race on unique client_ip
		attempts = 0
		while True:
			attempts += 1
			try:
				with self._lock:
					cursor = self._conn.cursor()
					created_at = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
					cursor.execute(
						"INSERT INTO peers(user_id, username, name, private_key, public_key, client_ip, created_at, revoked, applied) VALUES(?,?,?,?,?,?,?,0,0);",
						(user_id, username, name, private_key, public_key, client_ip, created_at),
					)
					peer_id = cursor.lastrowid
					self._conn.commit()
					return self.get_peer_by_id(int(peer_id))  # type: ignore
			except sqlite3.IntegrityError:
				if attempts > 3:
					raise
					# regenerate caller should pass new client_ip; responsibility outside
					time.sleep(0.05)

	def revoke_peer(self, peer_id: int) -> Optional[Peer]:
		with self._lock:
			cursor = self._conn.cursor()
			cursor.execute("SELECT * FROM peers WHERE id = ?;", (peer_id,))
			row = cursor.fetchone()
			if not row:
				return None
			if row["revoked"]:
				return self._row_to_peer(row)
			revoked_at = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
			cursor.execute("UPDATE peers SET revoked = 1, revoked_at = ? WHERE id = ?;", (revoked_at, peer_id))
			self._conn.commit()
			return self.get_peer_by_id(peer_id)