"""Persistent caller profiles, mention inboxes, and room operator policy."""
import re
import json
import time
import textwrap

CALLER_ID = re.compile(r"[a-z0-9-]{1,20}/[a-z0-9_-]{1,24}")
TAG = re.compile(r"(?<![\w@])@([a-z0-9_-]+(?:/[a-z0-9_-]+)?)", re.I | re.ASCII)
SPEECH = {"/me", "/wave", "/coffee", "/hug", "/highfive", "/cheer", "/salute", "/toast", "/trivia", "/answer"}


class Community:
    def __init__(self, database):
        self.db = database
        self.db.executescript("""
            CREATE TABLE IF NOT EXISTS caller_profile (
                id TEXT PRIMARY KEY, handle TEXT NOT NULL, bio TEXT NOT NULL DEFAULT '',
                link TEXT NOT NULL DEFAULT '', website TEXT NOT NULL DEFAULT '', location TEXT NOT NULL DEFAULT ''
            );
            CREATE TABLE IF NOT EXISTS moderator (
                id TEXT PRIMARY KEY
            );
            CREATE TABLE IF NOT EXISTS board_moderator (
                account TEXT PRIMARY KEY, granted_by TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS mention (
                sequence INTEGER PRIMARY KEY, recipient TEXT NOT NULL,
                source TEXT NOT NULL, room TEXT NOT NULL, excerpt TEXT NOT NULL,
                seen INTEGER NOT NULL DEFAULT 0
            );
            CREATE INDEX IF NOT EXISTS recipient_mentions ON mention(recipient, sequence);
        """)
        columns = {row[1] for row in self.db.execute("PRAGMA table_info(caller_profile)")}
        if "status" not in columns:
            self.db.execute("ALTER TABLE caller_profile ADD COLUMN status TEXT NOT NULL DEFAULT ''")
        self.db.execute("""CREATE TABLE IF NOT EXISTS board_role (
            caller TEXT PRIMARY KEY, role TEXT NOT NULL CHECK(role IN ('sysop','staff'))
        )""")
        self.db.commit()
        self.quiet = set()
        self.voice = {}

    def remember(self, caller):
        with self.db:
            self.db.execute("""
                INSERT INTO caller_profile (id, handle) VALUES (?, ?)
                ON CONFLICT(id) DO UPDATE SET handle=excluded.handle
            """, (caller.id, caller.name))
        caller.status = self.db.execute("SELECT status FROM caller_profile WHERE id=?", (caller.id,)).fetchone()[0]

    def operator(self, caller, private):
        if caller.room in private:
            return caller.id == private[caller.room][0]
        return self.db.execute("SELECT 1 FROM moderator WHERE id=?", (caller.id,)).fetchone() is not None

    def allowed(self, caller, private):
        return (caller.room not in self.quiet or self.operator(caller, private)
                or caller.id in self.voice.get(caller.room, ()))

    def depart(self, caller):
        self.voice.get(caller.room, set()).discard(caller.id)

    def clear_room(self, room):
        self.quiet.discard(room)
        self.voice.pop(room, None)

    def grant(self, action, account, boards):
        if not CALLER_ID.fullmatch(account) or account.split("/", 1)[0] not in boards:
            return "Use a valid board/id from /who."
        with self.db:
            if action == "mod":
                self.db.execute("INSERT OR IGNORE INTO moderator VALUES (?)", (account,))
            else:
                self.db.execute("DELETE FROM moderator WHERE id=?", (account,))
        return f"{account}: " + ("operator granted." if action == "mod" else "operator revoked.")

    def tag(self, sender, room, message, online, public, delivered=()):
        hits = set()
        for tag in {match.lower() for match in TAG.findall(message)}:
            if "/" in tag:
                candidates = [tag] if CALLER_ID.fullmatch(tag) else []
            else:
                candidates = [row[0] for row in self.db.execute(
                    "SELECT id FROM caller_profile WHERE lower(substr(handle,1,length(handle)-length(substr(id,1,instr(id,'/')-1))-1))=? LIMIT 2",
                    (tag,)
                )]
            if len(candidates) == 1:
                hits.add(candidates[0])
        for target in sorted(hits)[:8]:
            if target == sender.id:
                continue
            peer = online.get(target)
            if self.db.execute("SELECT 1 FROM caller_ignore WHERE caller=? AND target=?",(target,sender.id)).fetchone():continue
            if not public and (not peer or room not in peer.rooms):
                continue
            if not self.db.execute("SELECT 1 FROM caller_profile WHERE id=?", (target,)).fetchone():
                continue
            with self.db:
                self.db.execute(
                    "INSERT INTO mention(recipient,source,room,excerpt) VALUES(?,?,?,?)",
                    (target, sender.name, f"#{room}" if public else "private room",
                     message[:120] if public else "(private room mention)")
                )
                self.db.execute("""
                    DELETE FROM mention WHERE recipient=? AND sequence NOT IN (
                        SELECT sequence FROM mention WHERE recipient=? ORDER BY sequence DESC LIMIT 40
                    )
                """, (target, target))
            if peer and not (getattr(peer,"scan_ui",False) and target in delivered):
                peer.send(f"[MENTION] {sender.name} tagged you in " + (f"#{room}" if public else "a private room") + ".")

    def inbox(self, caller, arg):
        if arg == "clear":
            with self.db:
                self.db.execute("DELETE FROM mention WHERE recipient=?", (caller.id,))
            caller.send("Mention inbox cleared.")
            return
        rows = self.db.execute("""
            SELECT sequence,source,room,excerpt,seen FROM mention
            WHERE recipient=? ORDER BY sequence DESC LIMIT 8
        """, (caller.id,)).fetchall()
        caller.send(f"MENTIONS | {len(rows)} recent | /mentions clear")
        for _, source, room, excerpt, seen in rows:
            caller.send(f"{'NEW' if not seen else '   '} {source} | {room}")
            caller.send("    " + excerpt)
        with self.db:
            self.db.executemany("UPDATE mention SET seen=1 WHERE sequence=?", ((row[0],) for row in rows))

    PAGE_SIZE = 2

    @staticmethod
    def duration(seconds):
        seconds = max(0, int(seconds))
        hours, seconds = divmod(seconds, 3600)
        minutes, seconds = divmod(seconds, 60)
        return f"{hours}h {minutes:02d}m" if hours else f"{minutes:02d}m {seconds:02d}s"

    @staticmethod
    def public_text(caller, label, value):
        # Labels remain outside style markup; all caller-authored fields are public.
        for line in textwrap.wrap(f"{label}: {value}", 74, replace_whitespace=False) or [label + ":"]:
            caller.send(line)

    def board_grant(self, target, boards):
        account, _, role = target.partition(" ")
        if (not CALLER_ID.fullmatch(account) or account.split("/", 1)[0] not in boards
                or role not in {"sysop", "staff", "none"}):
            return "Use board-role BOARD/ID sysop|staff|none. Hub administration only."
        with self.db:
            if role != "sysop":
                self.db.execute("DELETE FROM board_moderator WHERE granted_by=?", (account,))
            if role == "none":
                self.db.execute("DELETE FROM board_role WHERE caller=?", (account,))
            else:
                self.db.execute("INSERT OR REPLACE INTO board_role VALUES(?,?)", (account,role))
        return f"{account}: board role {role}. Network permissions unchanged."

    def badges(self, target):
        labels = []
        role = self.db.execute("SELECT role FROM board_role WHERE caller=?", (target,)).fetchone()
        if role:
            labels.append(f"Board {role[0].title()} ({target.split('/')[0]})")
        if self.db.execute("""
            SELECT 1 FROM board_moderator AS m
            JOIN board_role AS r ON r.caller=m.granted_by AND r.role='sysop'
            WHERE m.account=?
        """, (target,)).fetchone():
            labels.append(f"Board Moderator ({target.split('/')[0]})")
        if self.db.execute("SELECT 1 FROM moderator WHERE id=?", (target,)).fetchone():
            labels.append("Network Staff (moderator)")
        return "; ".join(labels) or "None"

    def resolve(self, viewer, query):
        query = query.strip().casefold()
        if CALLER_ID.fullmatch(query):
            if self.db.execute("SELECT 1 FROM caller_profile WHERE id=?", (query,)).fetchone():
                return query
            viewer.send("User unavailable. Use /users to browse registered hub users.")
            return None
        # The stored display name has a trusted @board suffix. Handles themselves
        # may contain @, spaces or punctuation, so strip by length, not split('@').
        rows = self.db.execute("""
            SELECT id FROM caller_profile WHERE lower(handle)=? OR
            lower(substr(handle,1,length(handle)-length(substr(id,1,instr(id,'/')-1))-1))=?
            ORDER BY id LIMIT 5
        """, (query,query)).fetchall()
        if len(rows) == 1:
            return rows[0][0]
        if rows:
            viewer.send("Ambiguous handle. Choose a stable board/account ID:")
            for (account,) in rows[:4]:
                viewer.send("  " + account)
            viewer.send("Use /users QUERY to browse all matches.")
        else:
            viewer.send("User unavailable. Use /users QUERY to search.")
        return None

    @staticmethod
    def page_args(arg):
        match = re.fullmatch(r"(.*?)(?:\s*--page ([1-9][0-9]{0,5}))?", arg)
        if not match or ("--page" in (match[1] or "")):
            return None
        return match[1].strip(), int(match[2] or 1)

    def channel(self, viewer, peer, private, public):
        if peer.room in public:
            return "#" + peer.room
        if peer.room == "staff" and self.operator(viewer, {}):
            return "#staff"
        if peer.room in private and viewer.id in private[peer.room][1]:
            return "#" + peer.room
        return "(hidden)"

    def presence(self, viewer, peer, private, public, now=None):
        if not peer:
            return "Offline"
        now = time.monotonic() if now is None else now
        text = f"Online | {self.channel(viewer,peer,private,public)} | idle {self.duration(now-peer.last_activity)}"
        if peer.away is not None:
            text += " | AFK " + self.duration(now - (peer.away_since if peer.away_since is not None else now))
        return text

    def directory(self, viewer, arg, online, private, public, online_only=False):
        parsed = self.page_args(arg)
        if parsed is None:
            viewer.send("Use /users [QUERY] [--page N] or /who [--page N].")
            return
        query, page = parsed
        if online_only:
            rows = [(peer.id,peer.name) for peer in sorted(online.values(),key=lambda peer:peer.id)
                    if query.casefold() in peer.id.casefold() or query.casefold() in peer.name.casefold()]
            count = len(rows)
            selected = rows[(page-1)*self.PAGE_SIZE:page*self.PAGE_SIZE]
        else:
            where = "instr(lower(id),?)>0 OR instr(lower(handle),?)>0"
            args = (query.lower(),query.lower())
            count = self.db.execute("SELECT count(*) FROM caller_profile WHERE " + where,args).fetchone()[0]
            selected = self.db.execute("SELECT id,handle FROM caller_profile WHERE " + where +
                " ORDER BY id LIMIT ? OFFSET ?", (*args,self.PAGE_SIZE,(page-1)*self.PAGE_SIZE)).fetchall()
        pages = max(1, (count+self.PAGE_SIZE-1)//self.PAGE_SIZE)
        label = "ONLINE" if online_only else "USER DIRECTORY"
        viewer.send(f"{label} | page {page}/{pages} | {count} users")
        if page > pages:
            viewer.send("Page unavailable. Start with --page 1.")
        for account, handle in selected:
            viewer.send(f"  {account} | {handle[:26]}")
            viewer.send("  " + self.presence(viewer,online.get(account),private,public))
            viewer.send("  Verified: " + self.badges(account))
            peer = online.get(account)
            if peer and peer.status:
                self.public_text(viewer,"Public status (user)",peer.status[:32])
            if peer and peer.away is not None:
                self.public_text(viewer,"Public AFK note (user)",peer.away)
        command = "/who" if online_only else "/users"
        if page < pages:
            viewer.send(f"Next: {command} {query + ' ' if query else ''}--page {page+1}")
        else:
            viewer.send("Lookup: /profile BOARD/ID or /profile HANDLE | /users QUERY")

    def set_status(self, caller, arg):
        if not arg:
            caller.send("Public status (user): " + (caller.status or "not set") + " | /status TEXT or /status -")
            return
        caller.status = "" if arg == "-" else arg[:64]
        with self.db:
            self.db.execute("UPDATE caller_profile SET status=? WHERE id=?", (caller.status,caller.id))
        caller.send("Activity status: " + (caller.status or "cleared") + " (public, user-authored)")

    def profile(self, caller, arg, online=None, private=None, public=()):
        field, _, value = arg.partition(" ")
        if field in {"bio", "link", "website", "location"} and value:
            if value == "-":
                value = ""
            if field in {"link", "website"} and value and not re.fullmatch(r"https://[A-Za-z0-9.-]+(?:[/?#][^\s]*)?", value):
                caller.send("Enter an HTTPS social link, or use '-' to clear it.")
                return None
            with self.db:
                self.db.execute(f"UPDATE caller_profile SET {field}=? WHERE id=?", (value[:120], caller.id))
            caller.send("Public profile updated. Visible to all Eternal Link users.")
            return None
        parsed = self.page_args(arg)
        if parsed is None:
            caller.send("Use /profile [ID or HANDLE] [--page N].")
            return None
        query, page = parsed
        target = self.resolve(caller,query or caller.id)
        if not target:
            return None
        handle, bio, link, website, location, status = self.db.execute(
            "SELECT handle,bio,link,website,location,status FROM caller_profile WHERE id=?", (target,)).fetchone()
        lines = []
        from types import SimpleNamespace
        card = SimpleNamespace(send=lines.append)
        card.send(f"PROFILE | {handle}")
        card.send(f"ID: {target} | Board: {target.split('/')[0]}")
        self.public_text(card,"Verified roles (hub)",self.badges(target))
        peer = (online or {}).get(target)
        card.send(self.presence(caller,peer,private or {},public))
        card.send('Current session: '+(self.duration(time.monotonic()-peer.session_started) if peer else 'offline')+' | Cumulative logged-on time: unavailable')
        if peer and peer.away is not None:
            self.public_text(card,"Public AFK note (user)",peer.away)
        for label, content in (("Public bio (user)",bio), ("Public status (user)",status),
                               ("Public location (user)",location), ("Public social (user)",link), ("Public website (user)",website)):
            if content:
                self.public_text(card,label,content)
        if target == caller.id:
            card.send("Edit public: /profile bio TEXT | /status TEXT | '-' clears")
        pages = max(1, (len(lines)-1+7)//8)
        if getattr(caller,'lounge_ui',False):
            page=min(max(1,page),pages)
            caller.send('UI | '+json.dumps(dict(type='menu',view='Profile',title=lines[0],lines=lines[1+(page-1)*8:1+page*8],choices=[],page=page,pages=pages,page_command='/profile '+target+' --page '),ensure_ascii=True))
            return target
        caller.send(lines[0] + f" | page {page}/{pages}")
        if page > pages:
            caller.send("Page unavailable. Start with --page 1.")
        for line in lines[1+(page-1)*8:1+page*8]:
            caller.send(line)
        if page < pages:
            caller.send(f"Next: /profile {target} --page {page+1}")
        return target
