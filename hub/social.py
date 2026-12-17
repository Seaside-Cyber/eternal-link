"""Shared public-room activity and caller presentation."""
import re
import json
import time


class Social:
    def __init__(self, db):
        self.db = db
        db.executescript("""
            CREATE TABLE IF NOT EXISTS room_chat (
                seq INTEGER PRIMARY KEY AUTOINCREMENT, room TEXT, line TEXT
            );
            CREATE INDEX IF NOT EXISTS room_chat_recent ON room_chat(room, seq);
            CREATE TABLE IF NOT EXISTS ghost (
                caller TEXT PRIMARY KEY, room TEXT, cursor INTEGER
            );
            CREATE TABLE IF NOT EXISTS canvas (
                room TEXT, x INTEGER, y INTEGER, glyph TEXT, PRIMARY KEY(room,x,y)
            );
            CREATE TABLE IF NOT EXISTS badge (caller TEXT PRIMARY KEY, art TEXT);
            CREATE TABLE IF NOT EXISTS room_action (
                room TEXT, name TEXT, template TEXT, PRIMARY KEY(room,name)
            );
        """)

        if "sender" not in {row[1] for row in db.execute("PRAGMA table_info(room_chat)")}:db.execute("ALTER TABLE room_chat ADD COLUMN sender TEXT DEFAULT ''")
        columns = {row[1] for row in db.execute("PRAGMA table_info(ghost)")}
        if "rooms" not in columns:
            db.execute("ALTER TABLE ghost ADD COLUMN rooms TEXT NOT NULL DEFAULT '[]'")
        if 'presence_until' not in columns:db.execute('ALTER TABLE ghost ADD COLUMN presence_until INTEGER NOT NULL DEFAULT 0')
        db.commit()

    def record(self, room, line, sender=""):
        with self.db:
            self.db.execute("INSERT INTO room_chat(room,line,sender) VALUES(?,?,?)", (room, line,sender))
            self.db.execute("""
                DELETE FROM room_chat WHERE room=? AND seq < (
                    SELECT seq FROM room_chat WHERE room=? ORDER BY seq DESC LIMIT 1 OFFSET 49
                )
            """, (room, room))

    def history(self, caller, after=None, limit=12):
        rows = self.db.execute("""
            SELECT line FROM room_chat WHERE room=? AND seq>? AND NOT EXISTS(SELECT 1 FROM caller_ignore WHERE caller=? AND target=room_chat.sender)
            ORDER BY seq DESC LIMIT ?
        """, (caller.room, after or 0,caller.id, limit)).fetchall()
        caller.send(f"CATCH-UP | #{caller.room} | {len(rows)} retained messages")
        for (line,) in reversed(rows):
            caller.send("    " + line)

    def park(self, caller, public=("lobby","retro","ansi","doors","irc")):
        with self.db:
            self.db.execute("""
                INSERT OR REPLACE INTO ghost(caller,room,cursor,rooms,presence_until) SELECT ?,?,coalesce(max(seq),0),?,? FROM room_chat
            """, (caller.id, caller.room,json.dumps(sorted(caller.rooms.intersection(public))),int(time.time())+120))

    def resume(self, caller, public=("lobby","retro","ansi","doors","irc")):
        with self.db:
            entry = self.db.execute("SELECT room,cursor,rooms FROM ghost WHERE caller=?", (caller.id,)).fetchone()
            if entry:
                # Only public memberships survive ghost mode. Hub validates focus.
                caller.rooms = set(json.loads(entry[2])).intersection(public) or {"lobby"}
            self.db.execute("DELETE FROM ghost WHERE caller=?", (caller.id,))
        return entry[:2] if entry else None

    def canvas(self, caller, arg, operator):
        room = caller.room
        if not arg:
            cells = {(x,y): glyph for x,y,glyph in self.db.execute(
                "SELECT x,y,glyph FROM canvas WHERE room=?", (room,))}
            caller.send(f"ROOM CANVAS | #{room} | 24 x 6")
            for y in range(1, 7):
                caller.send("|" + "".join(cells.get((x,y), " ") for x in range(1, 25)) + "|")
            return False
        if arg == "clear" and operator:
            with self.db:
                self.db.execute("DELETE FROM canvas WHERE room=?", (room,))
            return True
        match = re.fullmatch(r"(put|erase) ([0-9]{1,2}) ([0-9]{1,2})(?: ([!-~]))?", arg)
        if match:
            verb, sx, sy, glyph = match.groups()
            x, y = int(sx), int(sy)
            if 1 <= x <= 24 and 1 <= y <= 6 and bool(glyph) == (verb == "put"):
                with self.db:
                    if glyph:
                        self.db.execute("INSERT OR REPLACE INTO canvas VALUES(?,?,?,?)", (room,x,y,glyph))
                    else:
                        self.db.execute("DELETE FROM canvas WHERE room=? AND x=? AND y=?", (room,x,y))
                return True
        caller.send("/canvas put X Y GLYPH | /canvas erase X Y | Operators: /canvas clear")
        return False

    def badge(self, caller, arg):
        rows = arg.split("|")
        if arg != "-" and (len(rows) != 3 or any(len(row) > 6 for row in rows)):
            caller.send("Use /badge ROW|ROW|ROW (6 columns per row), or /badge -.")
            return
        with self.db:
            if arg == "-":
                self.db.execute("DELETE FROM badge WHERE caller=?", (caller.id,))
            else:
                self.db.execute("INSERT OR REPLACE INTO badge VALUES(?,?)", (caller.id,arg))
        caller.send("Profile badge updated. Public user art; verified roles are assigned by hub administration.")

    def portrait(self, viewer, target):
        row = self.db.execute("SELECT art FROM badge WHERE caller=?", (target,)).fetchone()
        if row:
            for line in row[0].split("|"):
                viewer.send(f"  |{line:6}|")

    def action(self, caller, arg, operator, online):
        name, _, target = arg.partition(" ")
        if name == "add" and operator:
            key, _, template = target.partition(" ")
            if (re.fullmatch(r"[a-z][a-z0-9-]{0,15}", key) and key not in {"add", "list"}
                    and "$user" in template and len(template) <= 120):
                with self.db:
                    existing = self.db.execute("SELECT count(*) FROM room_action WHERE room=? AND name<>?",
                                               (caller.room,key)).fetchone()[0]
                    if existing < 16:
                        self.db.execute("INSERT OR REPLACE INTO room_action VALUES(?,?,?)",
                                        (caller.room,key,template))
                        caller.send(f"Action {key} saved.")
                        return None
            caller.send("Use /action add NAME TEMPLATE with $user and optional $target (16 actions per room).")
            return None
        if name in {"", "list"}:
            names = [row[0] for row in self.db.execute(
                "SELECT name FROM room_action WHERE room=? ORDER BY name", (caller.room,))]
            caller.send("ROOM ACTIONS | " + (", ".join(names) or "None yet"))
            return None
        row = self.db.execute("SELECT template FROM room_action WHERE room=? AND name=?",
                              (caller.room,name)).fetchone()
        if not row:
            caller.send("Unknown action. Use /action list.")
            return None
        template = row[0]
        has_target = bool(re.search(r"\$target\b", template))
        peer = online.get(target.lower()) if has_target else None
        if has_target and (not peer or caller.room not in peer.rooms):
            caller.send("Choose a target in this room by board/id.")
            return None

        def render(recipient):
            return re.sub(r"\$(user|target)\b", lambda match: caller.name if match[1] == "user" else recipient, template)

        if peer:
            return render(peer.name), peer, render("you")
        text = render("")
        return text, None, text
