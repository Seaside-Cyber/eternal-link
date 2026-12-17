"""Temporary admission holds and a bounded, private connection log."""

import re
import sqlite3
import time
from uuid import uuid4

NETWORK = "@network"
BOARD_ID = re.compile(r"[a-z0-9-]{1,20}")
RETENTION_SECONDS = 30 * 86400
MAX_EVENTS = 10000


def pause_minutes(value):
    if value == "manual":
        return None
    if not re.fullmatch(r"[0-9]{1,6}", value) or not 1 <= int(value) <= 525600:
        raise ValueError("Enter 1 to 525600 minutes, or choose Until resumed.")
    return int(value)


class NetworkControl:
    def __init__(self, hub):
        self.hub = hub
        self.db = hub.stats
        self.db.executescript("""
            CREATE TABLE IF NOT EXISTS link_hold (
                target TEXT PRIMARY KEY, until INTEGER
            );
            CREATE TABLE IF NOT EXISTS connection_event (
                id INTEGER PRIMARY KEY AUTOINCREMENT, at INTEGER NOT NULL,
                board TEXT NOT NULL, event TEXT NOT NULL, detail TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS connection_event_board ON connection_event(board,id);
            CREATE TABLE IF NOT EXISTS open_link_session (
                session TEXT PRIMARY KEY, board TEXT NOT NULL
            );
        """)
        with self.db:
            stranded = self.db.execute("DELETE FROM open_link_session RETURNING board").fetchall()
        for (board,) in stranded:
            self.record(board, "disconnected", "Hub restarted before a clean disconnect")
        self.last_prune = 0
        self.expire()

    def record(self, board, event, detail, session=None):
        target = board if isinstance(board, str) and (board == NETWORK or BOARD_ID.fullmatch(board)) else ""
        now = int(time.time())
        try:
            with self.db:
                if session and event == "connected":
                    self.db.execute("INSERT INTO open_link_session VALUES (?,?)", (session, target))
                elif session and event == "disconnected":
                    self.db.execute("DELETE FROM open_link_session WHERE session=?", (session,))
                row = self.db.execute("INSERT INTO connection_event(at,board,event,detail) VALUES(?,?,?,?)",
                                      (now, target, event, detail))
                if row.lastrowid > MAX_EVENTS:
                    self.db.execute("DELETE FROM connection_event WHERE id<=?", (row.lastrowid - MAX_EVENTS,))
        except sqlite3.Error:
            # Losing an event must not strand a caller or stop admission checks.
            return

    def connected(self, board, detail):
        session = uuid4().hex
        self.record(board, "connected", detail, session)
        return session

    def blocked(self, board):
        row = self.db.execute("""
            SELECT target FROM link_hold
            WHERE target IN (?,?) AND (until IS NULL OR until>?)
            ORDER BY target=? DESC LIMIT 1
        """, (NETWORK, board, int(time.time()), NETWORK)).fetchone()
        return row[0] if row else None

    def expire(self):
        now = int(time.time())
        with self.db:
            expired = self.db.execute("DELETE FROM link_hold WHERE until<=? RETURNING target", (now,)).fetchall()
            if now - self.last_prune >= 3600:
                self.db.execute("DELETE FROM connection_event WHERE at<?", (now - RETENTION_SECONDS,))
                self.last_prune = now
        for (target,) in expired:
            self.record(target, "resumed", "Timed pause expired")

    def command(self, operation, args):
        parts = args.split()
        if len(parts) != (2 if operation == "pause-link" else 1):
            return "Use pause-link BOARD MINUTES|manual or resume-link BOARD."
        target = parts[0]
        if target != NETWORK and not (BOARD_ID.fullmatch(target) and target in self.hub.boards):
            return "Choose a registered board or @network."
        label = "the network" if target == NETWORK else target
        if operation == "resume-link":
            with self.db:
                removed = self.db.execute("DELETE FROM link_hold WHERE target=?", (target,)).rowcount
            if removed:
                self.record(target, "resumed", "Resumed by Hub Master")
                return f"Resumed {label}. Other pauses and revoked keys still apply."
            return f"No pause was set for {label}."
        try:
            duration = pause_minutes(parts[1])
        except ValueError as error:
            return str(error)
        until = int(time.time()) + duration * 60 if duration is not None else None
        with self.db:
            self.db.execute("""
                INSERT INTO link_hold(target,until) VALUES(?,?)
                ON CONFLICT(target) DO UPDATE SET until=excluded.until
            """, (target, until))
            if target == NETWORK:
                self.db.execute("DELETE FROM web_invite")
            else:
                self.db.execute("DELETE FROM web_invite WHERE substr(caller,1,instr(caller,'/')-1)=?", (target,))
        peers = [peer for peer in self.hub.online.values()
                 if target == NETWORK or peer.id.split("/", 1)[0] == target]
        period = "until resumed" if duration is None else f"for {duration} minute(s)"
        self.record(target, "paused", f"Paused {period}; {len(peers)} session(s) closed")
        for peer in peers:
            peer.disconnect_reason = "Network paused" if target == NETWORK else "Board paused"
            peer.send("Eternal Link is temporarily paused." if target == NETWORK
                      else "Your board is temporarily paused on Eternal Link.")
            peer.writer.close()
        return f"Paused {label} {period}. Disconnected {len(peers)} session(s)."


def read_network(database, target="", page=1):
    """Read a snapshot for the authenticated portal via a read-only connection."""
    from contextlib import closing
    from pathlib import Path

    uri = Path(database).resolve().as_uri() + "?mode=ro"
    boundary = int(time.time())
    with closing(sqlite3.connect(uri, uri=True, timeout=2)) as db:
        db.execute("BEGIN")
        holds = dict(db.execute("SELECT target,until FROM link_hold WHERE until IS NULL OR until>?", (boundary,)))
        boards = db.execute("""
            SELECT k.board,k.enabled,COALESCE(e.name,k.board)
            FROM board_key k LEFT JOIN enrollment e USING(board)
            ORDER BY k.board
        """).fetchall()
        events = db.execute("""
            SELECT at,board,event,detail FROM connection_event
            WHERE (?='' OR board=?) AND at>=? ORDER BY id DESC LIMIT 51 OFFSET ?
        """, (target, target, boundary - RETENTION_SECONDS, (page - 1) * 50)).fetchall()
    return holds, boards, events[:50], len(events) > 50
