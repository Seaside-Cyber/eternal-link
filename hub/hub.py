"""Eternal Link hub, Python 3.10+."""
import asyncio
from collections import deque
import hmac
import hashlib
import secrets
import json
from pathlib import Path
import re
import ssl
import smtplib
import sqlite3
import sys
import time

from board_moderation import BoardModeration
from community import Community, SPEECH, CALLER_ID
from social import Social
from lounge import LoungeMixin
from blackjack import Blackjack
from network_control import NETWORK, NetworkControl
from relay_config import read as read_relay_config
from rooms import BUILTINS, RoomsMixin
import caller_help
from board_keys import BoardKeysMixin, GUEST_BOARD, GUEST_NAME_TAKEN, guest_name
from enrollment import Enrollment, InvalidEnrollment, init_enrollment_tables
from audit_archive import PublicArchive
from host_bot import Dialtone, BOT_BOARD, BOT_ID, BOT_NAME, ROOMS as BOT_ROOMS

PUBLIC = BUILTINS
GUEST_ROOMS = frozenset(PUBLIC) - {"irc"}
GUEST_COMMANDS = {
    "/rooms", "/join", "/switch", "/part", "/channels", "/who", "/here", "/help", "/format",
    "/me", "/wave", "/cheer", "/coffee", "/highfive", "/toast", "/salute", "/bot", "/art",
}
TRIVIA = (
    ("Which protocol traditionally uses TCP port 23?", "telnet"),
    ("What does BBS stand for?", "bulletin board system"),
    ("What command lists files in MS-DOS?", "dir"),
    ("What three-letter extension commonly identifies an ANSI art file?", "ans"),
    ("Which early PC graphics standard is abbreviated CGA?", "color graphics adapter"),
    ("How many bits are in a byte?", "8"),
    ("Which command changes directories in MS-DOS?", "cd"),
    ("What word completes the door game title Legend of the Red ___?", "dragon"),
    ("Which Unix command prints the current directory?", "pwd"),
    ("Which three-letter protocol runs a secure remote shell?", "ssh"),
)
HELP = (
    "ANSI /settings: staged layout menu (S save / C cancel / R reset)",
    "/settings layout NAME /settings reset | /pms /topic /memo",
    "ANSI borders: /borders ascii|cp437 | PgDn returns to live chat",
    "Enter: room roster + idle times. /here PAGE for more.",
    "/users [QUERY] [--page N] /find QUERY | registered users incl. offline",
    "/who [--page N] /profile [ID or HANDLE] [--page N] /look HANDLE",
    "Public fields: /profile bio TEXT /status TEXT. Use - to clear.",
    "/rooms /join ROOM /switch ROOM /part [ROOM] /channels [PAGE]",
    "/private ROOM /invite ID /who /pm ID TEXT | up to 8 joined rooms",
    "ANSI door: /windows on|off /window ROOM | /layout scroll|split",
    "Room panels: /panel auto|canvas|blackjack|off; Enter for room roster",
    "/afk [NOTE] /back /mentions /profile [ID]  |  Tag @handle or @board/id",
    "Room operators: /mode +m|-m /voice ID /devoice ID",
    "/boards /stats      Network presence and activity",
    "/catchup /ghost /status TEXT /look [ID] /badge ROW|ROW|ROW",
    "/canvas /canvas put X Y GLYPH /action list /action NAME [ID]",
    "/blackjack join BET /blackjack hit /blackjack stand /blackjack points",
    "/me TEXT /wave /coffee /trivia /answer TEXT /score /quit",
    "Dialtone [BOT]: !bot !joke !topic !news !bbs !site !holiday | #ansi !art",
)


class Caller:
    def __init__(self, user_id, name, writer):
        self.id = user_id
        self.name = name
        self.writer = writer
        self.room = "lobby"
        self.rooms = {"lobby"}
        self.ui = False
        self.menus = False
        self.score = 0
        self.away = None
        self.away_since = None
        self.status = ""
        self.parked = False
        self.last_activity = time.monotonic()
        self.session_started = self.last_activity
        self.recent = deque()

    def send(self, text):
        if self.writer.transport.get_write_buffer_size() > 32768:
            self.writer.transport.abort()
        elif not self.writer.is_closing():
            self.writer.write(text.encode("ascii") + b"\n")


class Hub(LoungeMixin,RoomsMixin,BoardKeysMixin):
    def __init__(self, boards, stats_db=":memory:", profiles=None, audit=None):
        self.started = time.monotonic()
        self.boards = dict(boards)
        self.web_guest_secret = ""
        self.audit = audit
        self.online = {}
        self.relay_status = None
        self.relay_routes_file = None
        self.relay_routes = {}
        self.staff_events = deque(maxlen=12)
        self.muted = set()
        self.profiles = profiles or {}
        self.stats = sqlite3.connect(stats_db)
        self.stats.execute("""
            CREATE TABLE IF NOT EXISTS totals (
                board TEXT PRIMARY KEY, sessions INTEGER DEFAULT 0,
                messages INTEGER DEFAULT 0, actions INTEGER DEFAULT 0
            )
        """)
        self.stats.executemany("INSERT OR IGNORE INTO totals(board) VALUES (?)",
                               ((board,) for board in boards))
        self.stats.commit()
        self.init_board_keys()
        self.stats.execute("CREATE TABLE IF NOT EXISTS board_observation(board TEXT PRIMARY KEY, last_entry TEXT, last_event TEXT)")
        self.stats.executescript("""CREATE TABLE IF NOT EXISTS day_totals(day TEXT, board TEXT, sessions INTEGER DEFAULT 0, messages INTEGER DEFAULT 0, actions INTEGER DEFAULT 0, PRIMARY KEY(day,board));
            CREATE TABLE IF NOT EXISTS day_caller(day TEXT, caller TEXT, PRIMARY KEY(day,caller));""")
        self.community = Community(self.stats)
        self.board_moderation = BoardModeration(self)
        self.social = Social(self.stats)
        self.blackjack = Blackjack(self.stats, self.room_send)
        self.stats.execute("""CREATE TABLE IF NOT EXISTS web_invite (
            digest TEXT PRIMARY KEY, caller TEXT NOT NULL, expires INTEGER NOT NULL
        )""")
        self.stats.commit()
        self.stats.executescript("""
            CREATE TABLE IF NOT EXISTS caller_preference(caller TEXT PRIMARY KEY, layout TEXT);
            CREATE TABLE IF NOT EXISTS room_note(room TEXT PRIMARY KEY, topic TEXT DEFAULT '', memo TEXT DEFAULT '');
        """)
        init_enrollment_tables(self.stats)
        self.network_control = NetworkControl(self)
        self.init_lounge()
        self.private = {}
        self.init_rooms()
        self.rounds = {}
        self.question = 0
        self.bot = Dialtone(self)

    def count(self, caller, event):
        if getattr(caller, "web_guest", False):
            return
        board = caller.id.split("/", 1)[0]
        statement = {
            "session": "UPDATE totals SET sessions=sessions+1 WHERE board=?",
            "message": "UPDATE totals SET messages=messages+1 WHERE board=?",
            "action": "UPDATE totals SET actions=actions+1 WHERE board=?",
        }[event]
        with self.stats:
            self.stats.execute(statement, (board,))
            day=time.strftime("%Y-%m-%d",time.gmtime());column={"session":"sessions","message":"messages","action":"actions"}[event]
            self.stats.execute("INSERT OR IGNORE INTO day_totals(day,board) VALUES(?,?)",(day,board))
            self.stats.execute("UPDATE day_totals SET "+column+"="+column+"+1 WHERE day=? AND board=?",(day,board))
            if event=="session":self.stats.execute("INSERT OR IGNORE INTO day_caller VALUES(?,?)",(day,caller.id))
            stamp=time.strftime('%Y-%m-%d %H:%M:%S',time.gmtime())
            self.stats.execute("INSERT OR IGNORE INTO board_observation(board) VALUES(?)",(board,))
            self.stats.execute("UPDATE board_observation SET last_event=?"+(", last_entry=?" if event=="session" else "")+" WHERE board=?",(stamp,stamp,board) if event=="session" else (stamp,board))

    def board_lines(self, show_totals):
        for board in sorted(self.boards):
            online = sum(key.startswith(board + "/") for key in self.online)
            profile = self.profiles.get(board, {})
            name = re.sub(r"[^ -~]", "", str(profile.get("name", board)))[:24]
            platform = re.sub(r"[^ -~]", "", str(profile.get("platform", "")))[:18]
            yield f"{board:<20} {name} | {online} online" + (f" | {platform}" if platform else "")
            if show_totals:
                sessions, messages, actions = self.stats.execute(
                    "SELECT sessions,messages,actions FROM totals WHERE board=?", (board,)
                ).fetchone()
                yield f"  {sessions} sessions | {messages} room messages | {actions} actions"
                for key, label in (("registered_users", "Registered users"),
                                   ("board_messages", "BBS message-base posts")):
                    value = profile.get(key)
                    if type(value) is int and value >= 0:
                        yield f"  {label}: {value} (sysop supplied)"

    def admin(self, text):
        command, _, target = text.partition(" ")
        if command in {"bot", "bot-master"}:
            return self.bot.admin(command, target.strip())
        target = target.strip().lower()
        if command in {"pause-link", "resume-link"}:
            return self.network_control.command(command, target)
        if command in {"board-keys","board-add","board-rotate","board-revoke"}:
            return self.board_key_admin(command,target)
        if command=="audit":return self.audit.read(int(target) if target.isdigit() and 1<=int(target)<=100000 else 1) if self.audit else "Public archive disabled."
        if command=="reports":return "\n".join(f"{seq}: {caller} reports {peer}: {reason}" for seq,caller,peer,reason in self.stats.execute("SELECT seq,caller,target,reason FROM harassment_report ORDER BY seq DESC LIMIT 12")) or "No reports."
        if command == "relay-status" and target in {"up", "down"}:
            if target != self.relay_status:
                self.relay_status = target
                stamp = time.strftime("%H:%M UTC", time.gmtime())
                status = "connected" if target == "up" else "disconnected"
                route = self.relay_routes.get("irc")
                destination = route.channel if route else "#eternallink"
                event = f"[STAFF {stamp}] IRC relay {status}: #irc <-> {destination}."
                self.staff_events.append(event)
                self.room_send("staff", event)
                self.network_control.record("eternal-irc", "relay", f"Upstream IRC {status}")
            return "OK"
        if command in {"mod", "unmod"}:
            result = self.community.grant(command, target, self.boards)
            peer = self.online.get(target)
            if command == "unmod" and peer and "staff" in peer.rooms:
                peer.rooms.discard("staff")
                peer.send("Network Staff access revoked; staff room closed.")
                if peer.room == "staff":
                    self.move(peer, "lobby")
                else:
                    self.channel_state(peer)
            return result
        if command == "web-invite":
            if (not CALLER_ID.fullmatch(target) or target.split("/")[0] not in self.boards
                    or not self.stats.execute("SELECT 1 FROM caller_profile WHERE id=?", (target,)).fetchone()):
                return "Choose an existing registered board/account ID."
            code = self.issue_web_code(target)
            return f"Single-use web sign-in code for {target} (expires in 5 minutes): {code}"
        if command == "board-role":
            return self.community.board_grant(target, self.boards)
        if command == "roles":
            return "\n".join(f"{account}: {self.community.badges(account)}" for (account,) in self.stats.execute(
                "SELECT caller FROM board_role UNION SELECT id FROM moderator ORDER BY 1")) or "No verified roles assigned."
        if command == "mods":
            return "\n".join(row[0] for row in self.stats.execute("SELECT id FROM moderator ORDER BY id")) or "No assigned operators."
        if command == "relay":
            return f"IRC relay: {self.relay_status or 'unknown'}"
        if command == "stats":
            return "\n".join(self.board_lines(True))
        if command == "who":
            return "\n".join(f"{peer.id} {peer.name}" for peer in self.online.values()) or "Nobody online."
        if command == "unmute":
            self.muted.discard(target)
            return f"Unmuted {target}."
        if command not in {"kick", "mute"} or target not in self.online:
            return "Use stats, who, kick ID, mute ID, or unmute ID."
        peer = self.online[target]
        if command == "mute":
            self.muted.add(target)
            peer.send("A network sysop muted your chat.")
            return f"Muted {target} until unmuted or the hub restarts."
        peer.disconnect_reason = "Disconnected by Hub Master"
        peer.send("A network sysop ended your session.")
        peer.writer.close()
        return f"Disconnected {target}."

    def issue_web_code(self, caller_id):
        code = secrets.token_urlsafe(32)
        now = int(time.time())
        with self.stats:
            self.stats.execute("DELETE FROM web_invite WHERE expires<=? OR caller=?", (now, caller_id))
            self.stats.execute("INSERT INTO web_invite VALUES(?,?,?)",
                               (hashlib.sha256(code.encode("ascii")).hexdigest(), caller_id, now + 300))
        return code

    async def enrollment_mail(self, message):
        if message is None:
            return True
        def send():
            with smtplib.SMTP("127.0.0.1", 25, timeout=5) as relay:
                relay.send_message(message, from_addr=self.enrollment.sender, to_addrs=[str(message["To"])])

        try:
            await asyncio.wait_for(asyncio.to_thread(send), 10)
            return True
        except (OSError, smtplib.SMTPException, asyncio.TimeoutError):
            return False

    async def enrollment_connect(self, reader, writer):
        pending_token = None
        try:
            raw = await asyncio.wait_for(reader.readline(), 5)
            request = json.loads(raw)
            token = (request.get("code") if isinstance(request, dict)
                     and request.get("action") == "verify" else None)
            if isinstance(token, str) and token in self.enrollment.verifications_in_flight:
                response = {"ok": False, "temporary": True}
            else:
                if isinstance(token, str):
                    pending_token = token
                    self.enrollment.verifications_in_flight.add(token)
                response, mail = self.enrollment.dispatch(request)
                if mail is not None and not await self.enrollment_mail(mail):
                    response = {"ok": False, "temporary": True}
                elif pending_token is not None and response.get("ok"):
                    self.enrollment.finish_verification(pending_token)
            writer.write(json.dumps(response).encode("ascii") + b"\n")
            await asyncio.wait_for(writer.drain(), 5)
        except InvalidEnrollment as exc:
            writer.write(json.dumps({"ok": False, "error": str(exc)}).encode("ascii") + b"\n")
        except (OSError, ValueError, asyncio.TimeoutError):
            pass
        finally:
            if pending_token is not None:
                self.enrollment.verifications_in_flight.discard(pending_token)
            writer.close()

    async def enrollment_admin(self, command, target):
        enrollment = getattr(self, "enrollment", None)
        if enrollment is None:
            return "Enrollment is disabled."
        if command == "enrollment-queue":
            return enrollment.queue()
        if command == "enrollment-reject":
            return enrollment.reject(target)
        try:
            board, mail = enrollment.issue(command, target)
        except InvalidEnrollment as exc:
            return str(exc)
        if await self.enrollment_mail(mail):
            return f"Key issued for {board}. The retrieval email was queued."
        return f"Key issued for {board}, but email failed. Retry enrollment-rotate after fixing mail."

    async def admin_connect(self, reader, writer):
        try:
            command = await asyncio.wait_for(reader.readline(), 5)
            text = command.decode("ascii", "replace").strip()
            operation, _, target = text.partition(" ")
            if operation in {"enrollment-queue", "enrollment-approve", "enrollment-reject", "enrollment-rotate"}:
                result = await self.enrollment_admin(operation, target.strip())
            else:
                result = self.admin(text)
            writer.write(result.encode("ascii") + b"\n")
            await writer.drain()
        except (OSError, ValueError, asyncio.TimeoutError):
            pass
        finally:
            writer.close()

    def ui_send(self, caller, **data):
        if caller.ui:
            caller.send("UI | " + json.dumps(data,ensure_ascii=True))

    def room_operator(self, caller, room):
        if self.community.operator(caller,{}) or self.board_room_operator(caller,room):return True
        if room in BOT_ROOMS and room in self.public and self.bot.master(caller):return True
        row=self.stats.execute('SELECT owner FROM room_policy WHERE room=?',(room,)).fetchone()
        if row and row[0]==caller.id:return True
        if room in self.private and self.private[room][0]==caller.id:return True
        return self.stats.execute('SELECT 1 FROM room_acl WHERE room=? AND caller=? AND operator=1 AND banned=0',(room,caller.id)).fetchone() is not None

    def public_board_identity(self, board):
        if board == BOT_BOARD:
            return {"board": board, "board_name": "Eternal Link channel services", "platform": "Bot"}
        profile = self.profiles.get(board, {})
        enrollment = None
        if getattr(self, "enrollment", None) and (not profile.get("name") or not profile.get("platform")):
            enrollment = self.stats.execute(
                "SELECT name,platform FROM enrollment WHERE board=? AND verified IS NOT NULL AND rejected IS NULL",
                (board,)).fetchone()
        board_name = profile.get("name") or (enrollment[0] if enrollment else "")
        platform = profile.get("platform") or (enrollment[1] if enrollment else "")
        return {"board": board, "board_name": re.sub(r"[^ -~]", "", str(board_name))[:42],
                "platform": re.sub(r"[^ -~]", "", str(platform))[:24]}

    def room_info(self):
        identities = {}
        for viewer in self.online.values():
            if not viewer.ui:
                continue
            self.self_presence(viewer)
            note=self.stats.execute("SELECT topic,memo FROM room_note WHERE room=?",(viewer.room,)).fetchone() or ('','')
            members=[dict(name=p.name,id=p.id,
                          away=p.away is not None,ghost=False,
                          role='@' if self.room_operator(p,viewer.room) else '+' if p.id in self.community.voice.get(viewer.room,()) else '~' if p.away else '')
                     for p in self.online.values() if viewer.room in p.rooms]
            if viewer.room in self.public:
                for account,handle in self.stats.execute('''SELECT ghost.caller,caller_profile.handle FROM ghost
                    JOIN caller_profile ON caller_profile.id=ghost.caller WHERE ghost.room=? AND ghost.presence_until>unixepoch() ORDER BY ghost.caller''',(viewer.room,)):
                    if account not in self.online:
                        members.append(dict(name=handle,id=account,role='',ghost=True,away=False))
            if self.bot.active(viewer.room):
                members.insert(0,dict(name=BOT_NAME,id=BOT_ID,role='@',ghost=False,away=False,service=True))
            policy=self.stats.execute('SELECT owner FROM room_policy WHERE room=?',(viewer.room,)).fetchone()
            owner=policy[0] if policy else self.private.get(viewer.room,('',()))[0]
            operators=[r[0] for r in self.stats.execute('SELECT caller FROM room_acl WHERE room=? AND operator=1 AND banned=0 ORDER BY caller LIMIT 4',(viewer.room,))]
            moderates = self.board_sysop(viewer) or self.board_moderation.moderator(viewer.id)
            for member in members[:24]:
                board = member['id'].split('/')[0]
                if board not in identities:
                    identities[board] = self.public_board_identity(board)
                member.update(identities[board])
                if moderates and not member['ghost'] and not member.get('service'):
                    controls = self.board_moderation.controls(viewer, member['id'])
                    if controls:
                        member['board_controls'] = controls
            route = self.relay_routes.get(viewer.room)
            self.ui_send(viewer,type='room',irc_channel=route.channel if route else '',public=viewer.room in self.public,room='#'+viewer.room,topic=note[0],memo=note[1],members=members[:24],count=len(members),operator=self.room_operator(viewer,viewer.room),moderated=viewer.room in self.community.quiet,owner=owner,operators=operators,you_owner=owner==viewer.id)

    def preference(self,caller,arg=''):
        self.appearance(caller,arg)

    def room_access(self, caller, room):
        if getattr(caller, "web_guest", False) and (room not in GUEST_ROOMS or room in self.private):
            return False
        return not self.banned(caller,room) and (room in self.public or (room == "staff" and self.community.operator(caller,{}))
                or (room in self.private and caller.id in self.private[room][1]))

    def room_send(self, room, text):
        for caller in self.online.values():
            if room in caller.rooms and self.room_access(caller,room):
                caller.send(text if caller.room == room else f"[ROOM #{room}] {text}")

    def channel_state(self, caller):
        caller.send(f"CHANNELS | focus #{caller.room} | " + " ".join("#"+room for room in sorted(caller.rooms)))

    def irc_notice(self, caller, room):
        route = self.relay_routes.get(room)
        if route:
            caller.send(f"Public relay: messages in #{room} also go to IRC {route.channel} on {route.host} when connected.")
        elif not self.relay_routes_file and room == "irc":
            caller.send("Public relay: ordinary messages in this room go to IRC #eternallink.")

    def refresh_irc_routes(self):
        if not self.relay_routes_file:
            return
        try:
            enabled, routes = read_relay_config(self.relay_routes_file)
            changed = {route.room: route for route in routes if enabled and route.room in self.public}
        except (OSError, ValueError, KeyError, TypeError):
            changed = {}
        previous = self.relay_routes
        if previous != changed:
            self.relay_routes = changed
            for peer in self.online.values():
                for room in peer.rooms:
                    if previous.get(room) != changed.get(room):
                        if room in changed:
                            self.irc_notice(peer, room)
                        else:
                            peer.send(f"IRC relay disabled for #{room}.")
            self.room_info()

    def move(self, caller, room):
        entered=caller.room != room or room not in caller.rooms
        joined = room in caller.rooms
        if not joined and len(caller.rooms) >= 8:
            caller.send("Room limit reached (8). Use /part ROOM first.")
            return
        caller.rooms.add(room)
        caller.room = room
        if not joined:
            self.room_send(room, f"* {caller.name} joined #{room}.")
        if not getattr(caller,"scan_ui",False):caller.send(f"Room: #{room}")
        self.irc_notice(caller, room)
        if room == "staff":
            for event in self.staff_events:
                caller.send(event)
        self.channel_state(caller)
        if entered:self.entry_notice(caller)
        if not joined:self.bot.entry(caller,room)
        caller.send(f"TYPE | #{room} | Message or /command. Enter for roster.")
        if room in self.public:
            self.social.canvas(caller, "", False)
            self.blackjack.snapshot(caller)
        self.room_info()

    def part(self, caller, room):
        if room not in caller.rooms:
            caller.send("You have not joined that room. Use /channels.")
            return
        caller.rooms.remove(room)
        self.community.voice.get(room,set()).discard(caller.id)
        self.room_send(room,f"* {caller.name} left #{room}.")
        if caller.room == room:
            self.move(caller, sorted(caller.rooms)[0] if caller.rooms else "lobby")
        else:
            self.channel_state(caller)
        caller.send(f"Left #{room}." if room not in caller.rooms else "One room remains: #lobby.")
        self.room_info()

    def lounge_roster(self,caller,arg=''):
        parts=arg.split();scope='all' if parts and parts[0]=='all' else 'room'
        page=int(parts[-1]) if parts and parts[-1].isdigit() else 1
        peers=sorted((p for p in self.online.values() if scope=='all' or caller.room in p.rooms),key=lambda p:(p.name.casefold(),p.id))
        entries=[(p.id,p.name,p) for p in peers]
        if scope=='room' and caller.room in self.public:
            entries += [(account,name,None) for account,name in self.stats.execute('SELECT ghost.caller,caller_profile.handle FROM ghost JOIN caller_profile ON ghost.caller=caller_profile.id WHERE ghost.room=? AND ghost.presence_until>unixepoch() ORDER BY ghost.caller',(caller.room,)) if account not in self.online]
        pages=max(1,(len(entries)+2)//3);page=min(max(1,page),pages);now=time.monotonic()
        lines=['Choose a number to open the board-qualified profile.',
               '  Nickname                Board                Status']
        choices=[]
        for i,(account,name,peer) in enumerate(entries[(page-1)*3:page*3],1):
            board=account.split('/')[0];nick=name[:-(len(board)+1)]
            state='Ghost' if not peer else 'AFK' if peer.away is not None else 'Online'
            lines.append(f'{i} {nick[:23]:<23} {board[:20]:<20} {state}')
            lines.append('  Idle: '+(self.community.duration(now-peer.last_activity) if peer else 'unavailable')+' | Session: '+(self.community.duration(now-peer.session_started) if peer else 'offline')+(' | AFK '+self.community.duration(now-peer.away_since) if peer and peer.away_since is not None else ''))
            lines.append('  Status: '+((peer.status if peer else (self.stats.execute('SELECT status FROM caller_profile WHERE id=?',(account,)).fetchone() or [''])[0]) or '(not set)'))
            lines.append('  ID: '+account+' | Channel: '+(self.community.channel(caller,peer,self.private,self.public) if peer else '#'+caller.room))
            choices.append(dict(key=str(i),label=name+' ('+account+')',command='/profile '+account))
        lines.append('Session = current connection. Cumulative logged-on time: unavailable.')
        choices += [dict(key='A',label='All online',command='/here all 1'),dict(key='O',label='Room only',command='/here room 1'),dict(key='R',label='Refresh',command=f'/here {scope} {page}')]
        self.menu(caller,'Roster','ONLINE NETWORK ROSTER' if scope=='all' else 'ROOM ROSTER / #'+caller.room,lines,choices,page,pages,page_command='/here '+scope+' ')

    def roster(self, caller, arg=""):
        if getattr(caller,'lounge_ui',False):return self.lounge_roster(caller,arg)
        page = int(arg) if arg.isdigit() and 1 <= int(arg) <= 999999 else 1
        room = caller.room
        people = sorted((peer for peer in self.online.values() if room in peer.rooms), key=lambda peer: peer.id)
        ghosts = [(account, handle) for account,handle in self.stats.execute("""
            SELECT ghost.caller,caller_profile.handle FROM ghost
            JOIN caller_profile ON caller_profile.id=ghost.caller WHERE ghost.room=? AND ghost.presence_until>unixepoch() ORDER BY ghost.caller
        """, (room,)) if account not in self.online]
        entries = [(peer.id,peer.name,peer) for peer in people] + [(account,handle,None) for account,handle in ghosts]
        pages = max(1, (len(entries)+2)//3)
        mode = " | +m" if room in self.community.quiet else ""
        caller.send(f"ROOM ROSTER | #{room} | {len(people)} here{mode} | page {page}/{pages}")
        for account, handle, peer in entries[(page-1)*3:page*3]:
            role = "@" if peer and self.room_operator(peer,room) else "+" if account in self.community.voice.get(room,()) else " "
            caller.send(f"  {role} {handle[:24]} ({account})")
            caller.send("  " + (self.community.presence(caller,peer,self.private,self.public) if peer else "Ghost | Offline"))
            if peer and peer.away is not None:
                self.community.public_text(caller,"Public AFK note (user)",peer.away)
            else:
                caller.send("  Verified: " + self.community.badges(account))
        if page < pages:
            caller.send(f"Next: /here {page+1} | @ room operator, + voice")
        caller.send(f"TYPE | #{room} | Message or /command. Enter for roster.")

    def command(self, caller, text):
        if self.lounge_command(caller,text):return
        cmd, _, arg = text.partition(" ")
        arg = arg.strip()
        room = caller.room
        if getattr(caller, "web_guest", False) and cmd.startswith("/") and cmd not in GUEST_COMMANDS:
            caller.send("Sign in with your BBS account to use that command.")
            return
        if not text or cmd == "/here":
            self.roster(caller, arg)
            return
        caller.last_activity = time.monotonic()
        if room in self.community.quiet and (not cmd.startswith("/") or cmd in SPEECH or (arg and cmd in {"/canvas", "/action", "/blackjack"})):
            if not (self.room_operator(caller,room) or caller.id in self.community.voice.get(room,())):
                caller.send("Room is moderated (+m). An operator can grant voice.")
                return
        if (caller.id in self.muted or self.board_moderation.muted(caller.id)) and cmd not in {"/help", "/fun", "/rooms", "/who", "/boards", "/stats", "/join", "/score", "/mentions", "/profile", "/afk", "/back", "/catchup", "/ghost", "/status", "/look", "/users", "/find", "/switch", "/part", "/channels", "/settings", "/memo", "/topic", "/linkstatus", "/report", "/ignore", "/unignore", "/pmfind", "/pmopen", "/room", "/ops", "/web"}:
            caller.send("Your chat is muted.")
            return
        if self.bot.command(caller,cmd,arg):return
        if cmd == "/format":
            caller.send("Color: {cyan}Hello{reset} | red green yellow blue magenta cyan white")
            caller.send("Symbols: :smile: :heart: :star: :music: :check: :block: :shade: :spark:")
        elif cmd in BoardModeration.commands:
            self.board_moderation.command(caller, cmd, arg)
        elif cmd == "/linkstatus":
            self.link_status(caller,arg)
        elif cmd == "/web":
            if getattr(caller, "web_login", False) or not caller.ui:
                caller.send("Get a browser code from Eternal Link in your BBS door.")
                return
            if time.monotonic() - getattr(caller, "last_web_code", -60) < 15:
                caller.send("Wait a few seconds before requesting another browser code.")
                return
            caller.last_web_code = time.monotonic()
            caller.send("WEB CHAT | Copy this one-time code. It expires in 5 minutes.")
            caller.send(self.issue_web_code(caller.id))
            caller.send("Type /quit, then paste the code at link.eternalbbs.com/chat/")
        elif cmd == "/settings":
            self.preference(caller,arg)
        elif cmd in {"/topic","/memo"}:
            row=self.stats.execute('SELECT topic,memo FROM room_note WHERE room=?',(room,)).fetchone() or ('','')
            field=0 if cmd=='/topic' else 1
            if not arg:
                caller.send(('TOPIC | ' if field==0 else 'MEMO | ')+(row[field] or '(none)'))
            elif not self.room_operator(caller,room):
                caller.send('Only a room operator may pin a topic or memo.')
            else:
                values=list(row);values[field]='' if arg=='-' else arg[:160]
                with self.stats:self.stats.execute('INSERT OR REPLACE INTO room_note VALUES(?,?,?)',(room,*values))
                caller.send(("Topic" if field==0 else "Pinned memo")+" updated.")
                self.room_info()
        elif cmd in {"/mode","/voice","/devoice","/op","/deop","/invite","/kick","/ban","/unban","/owner"}:
            self.moderate_room(caller,cmd,arg)
        elif cmd in {"/room","/ops"}:
            self.room_controls(caller,int(arg) if arg.isdigit() else 1)
        elif cmd == "/create":
            self.create_room(caller,arg)
        elif cmd in {"/ignore","/unignore","/report"}:
            self.safety(caller,cmd,arg)
        elif cmd == "/blackjack":
            if room not in self.public:
                caller.send("Blackjack tables are available in public rooms.")
            else:
                self.blackjack.command(caller, arg)
        elif cmd == "/catchup":
            if room in self.public:
                self.social.history(caller, limit=50)
            else:
                caller.send("Catch-up is available in public rooms.")
        elif cmd == "/ghost":
            if room not in self.public:
                caller.send("Enter a public room before enabling ghost mode.")
            else:
                self.social.park(caller, self.public)
                caller.send(f"Ghost mode saved for #{room}. Return to Eternal Link to catch up.")
                caller.parked = True
        elif cmd == "/status":
            self.community.set_status(caller, arg);self.room_info()
        elif cmd == "/badge":
            self.social.badge(caller, arg)
        elif cmd == "/look":
            target = self.community.profile(caller, arg, self.online, self.private, self.public)
            if target:
                caller.send("Public badge art (user-authored; not a verified role):")
                self.social.portrait(caller, target)
        elif cmd in {"/canvas", "/action"}:
            if room not in self.public:
                caller.send("Shared canvases and custom actions are available in public rooms.")
                return
            operator = self.room_operator(caller,room)
            if cmd == "/canvas":
                if self.social.canvas(caller, arg, operator):
                    caller.send("Canvas updated. Use /canvas to view it.")
                    for peer in self.online.values():
                        if peer.room == room:
                            self.social.canvas(peer, "", False)
            elif action := self.social.action(caller, arg, operator, self.online):
                everyone, target, addressed = action
                self.count(caller, "action")
                self.deliver_chat(room, "* " + everyone, caller,
                                  recipient=target, addressed="* " + addressed)
        elif cmd == "/mentions":
            self.community.inbox(caller, arg.lower())
        elif cmd == "/profile":
            self.community.profile(caller, arg, self.online, self.private, self.public)
        elif cmd == "/afk":
            if caller.away is not None:self.active(caller)
            else:
                caller.away_since=time.monotonic();caller.away=arg[:32] or 'Away';caller.send('AFK enabled. /afk toggles back; /back returns.');self.room_info()
        elif cmd == "/back":
            caller.away = None
            caller.away_since = None
            caller.send("AFK cleared. Use /mentions to catch up.");self.room_info()
        elif cmd in {"/boards", "/stats"}:
            for line in self.board_lines(cmd == "/stats"):
                caller.send(line)
        elif cmd in {"/help", "/fun"}:
            caller_help.show(self, caller, "7" if cmd == "/fun" else arg)
        elif cmd=='/who' and getattr(caller,'lounge_ui',False) and (not arg or arg.isdigit() or re.fullmatch(r'--page [1-9][0-9]{0,5}',arg)):
            self.lounge_roster(caller,'all '+arg.removeprefix('--page '))
        elif cmd in {"/who", "/users", "/find"}:
            self.community.directory(caller,arg,self.online,self.private,self.public,online_only=cmd=="/who")
        elif cmd == "/rooms":
            self.rooms_menu(caller,arg)
        elif cmd == "/channels":
            page = int(arg) if arg.isdigit() and 1 <= int(arg) <= 999999 else 1
            rooms = sorted(caller.rooms)
            pages = max(1,(len(rooms)+3)//4)
            caller.send(f"JOINED ROOMS | page {page}/{pages}")
            for name in rooms[(page-1)*4:page*4]:
                caller.send(f"  #{name}" + (" [focused]" if name == caller.room else ""))
            caller.send("/switch ROOM to focus; /join ROOM to add; /part ROOM to leave")
            if page < pages:
                caller.send(f"Next: /channels {page+1}")
        elif cmd in {"/join", "/switch"}:
            name = arg.lower().lstrip("#")
            if cmd == "/switch" and name not in caller.rooms:
                caller.send("Join that room first with /join ROOM.")
            elif self.room_access(caller,name):
                self.move(caller,name)
            else:
                caller.send("That room is unavailable.")
        elif cmd == "/part":
            self.part(caller,arg.lower().lstrip("#") or room)
        elif cmd == "/private":
            name = arg.lower()
            owned = sum(owner == caller.id for owner, _ in self.private.values())
            if not re.fullmatch("[a-z0-9-]{1,24}", name) or name in (*self.public, "staff") or name in self.private:
                caller.send("Choose an unused name with letters, numbers or hyphens.")
            elif owned >= 2 or len(self.private) >= 64:
                caller.send("Private room limit reached.")
            else:
                self.private[name] = (caller.id, {caller.id})
                self.move(caller, name)
        elif cmd in {"/pm","/pmopen","/pmfind"}:
            self.private_message(caller,cmd,arg)
        elif cmd == "/trivia":
            active = self.rounds.get(room)
            if active and time.monotonic() < active[1]:
                caller.send(active[0][0])
            else:
                question = TRIVIA[self.question % len(TRIVIA)]
                self.question += 1
                self.rounds[room] = (question, time.monotonic() + 45)
                self.room_send(room, f"Trivia (45 seconds): {question[0]}  /answer TEXT")
        elif cmd == "/answer":
            active = self.rounds.get(room)
            if not active or time.monotonic() >= active[1]:
                caller.send("Start a round with /trivia.")
            elif " ".join(arg.lower().split()).rstrip(".!?") == active[0][1]:
                del self.rounds[room]
                caller.score += 1
                self.room_send(room, f"* {caller.name} got it! ({caller.score} points)")
            else:
                caller.send("Try again.")
        elif cmd == "/score":
            caller.send(f"Your session score: {caller.score}")
        elif cmd == "/me" and arg:
            self.count(caller, "action")
            self.deliver_chat(room, f"* {caller.name} {arg}",caller)
        elif cmd in {"/hug","/highfive","/wave","/cheer","/coffee","/salute","/toast"}:
            target=None
            if arg:
                target,error=self.resolve_online(caller,arg,room)
                if error:caller.send(error);return
            verbs = {
                "/hug": ("offers a hug.", "hugs {name}.", "gives you a hug."),
                "/highfive": ("offers a high-five.", "high-fives {name}.", "gives you a high-five."),
                "/wave": ("waves hello.", "waves to {name}.", "is waving to you."),
                "/cheer": ("cheers!", "cheers for {name}.", "cheers for you."),
                "/coffee": ("pours coffee.", "hands {name} a cup of coffee.", "hands you a cup of coffee."),
                "/salute": ("salutes the room.", "salutes {name}.", "salutes you."),
                "/toast": ("raises a glass to the room.", "raises a glass to {name}.", "raises a glass to you."),
            }
            general, named, personal = verbs[cmd]
            line = named.format(name=target.name) if target else general
            self.count(caller, "action")
            self.deliver_chat(room, f"* {caller.name} {line}", caller,
                              recipient=target, addressed=f"* {caller.name} {personal}")
        elif cmd.startswith("/"):
            caller.send("Unknown or incomplete command. Type /help.")
        elif text:
            self.count(caller, "message")
            delivered=self.deliver_chat(room, f"<{caller.name}> {text}",caller)
            self.community.tag(caller, room, text, self.online, room in self.public,delivered)
            self.bot.observe(caller,text)

    def private_message(self,caller,cmd,arg):
        if cmd=='/pmfind':
            query,page=self.community.page_args(arg) or ('',1)
            matches=[p for p in sorted(self.online.values(),key=lambda p:p.id) if p!=caller and not getattr(p,'web_guest',False) and
                     (query.casefold() in p.name.casefold() or query.casefold() in p.id) and
                     not self.ignored(p.id,caller.id) and not self.ignored(caller.id,p.id)]
            self.ui_send(caller,type='pm_candidates',query=query,page=page,pages=max(1,(len(matches)+5)//6),
                         matches=[dict(id=p.id,name=p.name) for p in matches[(page-1)*6:page*6]])
            if not caller.ui:
                caller.send('PM RECIPIENTS | /pm HANDLE or BOARD/ID TEXT')
                for p in matches[(page-1)*6:page*6]:caller.send(p.name+' ('+p.id+')')
            return
        query,_,message=arg.partition(' ') if cmd=='/pm' else (arg,'','')
        peer,error=self.resolve_online(caller,query)
        if peer and (getattr(peer, "web_guest", False) or self.ignored(peer.id,caller.id) or self.ignored(caller.id,peer.id)):
            peer=None;error='Caller unavailable for private messages.'
        if error:
            self.ui_send(caller,type='pm_error',query=query,error=error);caller.send(error);return
        if cmd=='/pmopen' or not message:
            self.ui_send(caller,type='pm_open',query=query,peer=peer.id,name=peer.name)
            if not caller.menus:caller.send('Private recipient: '+peer.name+' ('+peer.id+'). /pm '+peer.id+' TEXT')
            return
        if peer.ui:self.ui_send(peer,type='pm',peer=caller.id,name=caller.name,text=message,direction='in')
        else:peer.send(f'[PM from {caller.name}] {message}')
        if caller.ui:self.ui_send(caller,type='pm',peer=peer.id,name=peer.name,text=message,direction='out')
        else:caller.send(f'[PM to {peer.name}] {message}')

    def deliver_chat(self, room, line, sender=None, *, recipient=None, addressed=None):
        if self.bot.active(room) and sender and not sender.id.startswith("eternal-irc/"):
            self.bot.last_activity[room] = self.bot.clock()
        if room in self.public:
            self.social.record(room,line,sender.id if sender else '')
            if self.audit:self.audit.record(room,sender.id if sender else '',line)
        delivered=set()
        for viewer in self.online.values():
            if room in viewer.rooms and self.room_access(viewer,room) and (not sender or not self.ignored(viewer.id,sender.id)):
                message = addressed if viewer is recipient and addressed else line
                viewer.send(message if viewer.room == room else f'[ROOM #{room}] {message}')
                delivered.add(viewer.id)
        return delivered

    def disconnect(self, caller):
        for room in caller.rooms:
            if not self.stats.execute("SELECT 1 FROM room_acl WHERE room=? AND caller=? AND voiced=1",(room,caller.id)).fetchone():self.community.voice.get(room,set()).discard(caller.id)
        del self.online[caller.id]
        for room in caller.rooms:
            self.room_send(room, f"* {caller.name} left.")
        for name, (owner, members) in list(self.private.items()):
            if not self.stats.execute("SELECT 1 FROM room_policy WHERE room=? AND owner<>''",(name,)).fetchone():members.discard(caller.id)
            if owner == caller.id and not self.stats.execute("SELECT 1 FROM room_policy WHERE room=? AND owner<>''",(name,)).fetchone():
                del self.private[name]
                with self.stats:
                    self.stats.execute('DELETE FROM room_note WHERE room=?',(name,))
                    self.stats.execute('DELETE FROM room_acl WHERE room=?',(name,))
                    self.stats.execute('DELETE FROM room_policy WHERE room=?',(name,))
                self.rounds.pop(name, None)
                self.community.clear_room(name)
                for peer in self.online.values():
                    if name in peer.rooms:
                        peer.rooms.discard(name)
                        peer.send("Private room closed.")
                        if peer.room == name:
                            self.move(peer,"lobby")
                        else:
                            self.channel_state(peer)
        self.room_info()

    async def connect(self, reader, writer):
        caller = None
        board = ""
        outcome = "Connection closed"
        try:
            raw_hello = await asyncio.wait_for(reader.readline(), 8)
            if not raw_hello:
                return
            hello = json.loads(raw_hello)
            if not isinstance(hello, dict):
                self.network_control.record("", "rejected", "Handshake was not a JSON object")
                return
            web_guest = "web_guest" in hello
            web_login = "web_code" in hello
            if web_guest:
                proof = hello.get("web_guest")
                if (not self.web_guest_secret or not isinstance(proof, str) or not proof.isascii()
                        or not hmac.compare_digest(proof, self.web_guest_secret)):
                    self.network_control.record(GUEST_BOARD, "rejected", "Browser guest authentication failed")
                    writer.write(b"Web sign-in failed.\n")
                    await writer.drain()
                    return
                board, uid = GUEST_BOARD, "guest-" + secrets.token_hex(8)
                try:
                    alias = guest_name(hello.get("guest_name", ""))
                except ValueError as error:
                    self.network_control.record(GUEST_BOARD, "rejected", "Invalid guest name")
                    writer.write(str(error).encode("ascii") + b"\n")
                    await writer.drain()
                    return
                used_names = {peer.name.rsplit("@", 1)[0].casefold() for peer in self.online.values()}
                if alias and alias.casefold() in used_names:
                    self.network_control.record(GUEST_BOARD, "rejected", "Guest name already in use")
                    writer.write(GUEST_NAME_TAKEN.encode("ascii") + b"\n")
                    await writer.drain()
                    return
                if not alias:
                    alias = "Guest-" + uid[-8:].upper()
                    while alias.casefold() in used_names:
                        uid = "guest-" + secrets.token_hex(8)
                        alias = "Guest-" + uid[-8:].upper()
                token = ""
            elif web_login:
                code = hello.get("web_code")
                if not isinstance(code,str) or not re.fullmatch(r"[A-Za-z0-9_-]{43}",code):
                    self.network_control.record("", "rejected", "Invalid browser sign-in code format")
                    writer.write(b"Web sign-in failed.\n")
                    await writer.drain()
                    return
                digest = hashlib.sha256(code.encode()).hexdigest()
                now = int(time.time())
                entry = self.stats.execute("SELECT caller FROM web_invite WHERE digest=? AND expires>?",
                                           (digest, now)).fetchone()
                if not entry or not self.board_enabled(entry[0].split("/")[0]):
                    self.network_control.record(entry[0].split("/")[0] if entry else "", "rejected",
                                                "Browser code expired, used, or board access revoked")
                    writer.write(b"Web sign-in failed.\n")
                    await writer.drain()
                    return
                board,uid = entry[0].split("/")
                handle = self.stats.execute("SELECT handle FROM caller_profile WHERE id=?", (entry[0],)).fetchone()
                if not handle:
                    self.network_control.record(board, "rejected", "Browser caller record unavailable")
                    return
                alias,token = handle[0][:-(len(board)+1)],self.boards[board]
            else:
                board, token, uid, alias = (hello.get(k) for k in ("board", "token", "user", "alias"))
            if not all(isinstance(value, str) for value in (board, token, uid, alias)):
                self.network_control.record(board, "rejected", "Missing handshake fields")
                return
            if not re.fullmatch(r"[a-z0-9_-]{1,24}", uid):
                self.network_control.record(board, "rejected", "Invalid caller identifier")
                writer.write(b"Board authentication failed.\n")
                await writer.drain()
                return
            if not web_guest and (not self.board_enabled(board) if web_login else not self.authenticate_board(board, token)):
                detail = "Unknown board" if board not in self.boards else (
                    "Board key revoked" if not self.board_enabled(board) else "Board key did not match")
                self.network_control.record(board, "rejected", detail)
                writer.write(b"Board authentication failed.\n")
                await writer.drain()
                return
            key = f"{board}/{uid}"
            blocked = self.network_control.blocked(board)
            if blocked:
                detail = "Network paused" if blocked == NETWORK else "Board paused"
                self.network_control.record(board, "rejected", detail)
                writer.write((detail + ". Please try again later.\n").encode("ascii"))
                await writer.drain()
                return
            if not web_login and not web_guest and hello.get('presence_action') in {'touch','end'}:
                if key not in self.online:
                    with self.stats:
                        if hello['presence_action']=='end':self.stats.execute('UPDATE ghost SET presence_until=0 WHERE caller=?',(key,))
                        else:self.stats.execute('UPDATE ghost SET presence_until=? WHERE caller=? AND presence_until>unixepoch()',(int(time.time())+120,key))
                    if hello['presence_action']=='end':self.room_info()
                writer.write(b'Presence updated.\n');await writer.drain();return
            if key in self.online or len(self.online) >= 256:
                self.network_control.record(board, "rejected", "Caller already online" if key in self.online else "Hub capacity reached")
                writer.write(b"Already online or hub full.\n")
                await writer.drain()
                return
            if web_login and not web_guest:
                with self.stats:
                    self.stats.execute("DELETE FROM web_invite WHERE digest=? OR expires<=?", (digest, now))
            alias = re.sub(r"[^ -~]", "", alias).strip()[:24] or uid
            caller = Caller(key, f"{alias}@{board}", writer)
            caller.web_login = web_login or web_guest
            caller.web_guest = web_guest
            caller.ui = hello.get("terminal_ui") is True
            caller.menus = caller.ui and hello.get("caller_menus") is True
            caller.scan_ui = caller.menus and hello.get("scan_ui") is True
            caller.lounge_ui = caller.menus and hello.get("lounge_ui") is True
            caller.entry_ui = caller.lounge_ui and hello.get("entry_ui") is True
            for field,pattern in (('client_type',r'[A-Za-z0-9 .-]{1,32}'),('client_version',r'[A-Za-z0-9._-]{1,24}'),('client_build',r'[A-Za-z0-9._-]{1,24}')):
                value=hello.get(field)
                setattr(caller,field,value if isinstance(value,str) and re.fullmatch(pattern,value) else '')
            if not web_guest:
                self.community.remember(caller)
            self.online[key] = caller
            transport = "Browser guest" if web_guest else "Browser sign-in" if web_login else "BBS or relay client"
            version = " ".join(value for value in (caller.client_type, caller.client_version, caller.client_build) if value)
            caller.link_session_id = self.network_control.connected(board, transport + (f" ({version})" if version else ""))
            self.count(caller, "session")
            caller.send("ETERNAL LINK | Network lobby | /help for commands")
            if caller.web_login:
                self.ui_send(caller, type="identity", id=caller.id, name=caller.name, guest=web_guest,
                             **self.public_board_identity(board))
            if self.audit:caller.send("Public-room conversations: encrypted 24-hour moderation archive. PMs/private rooms excluded.")
            unread = self.stats.execute("SELECT count(*) FROM mention WHERE recipient=? AND seen=0", (key,)).fetchone()[0]
            if unread:
                caller.send(f"[MENTION] {unread} unread. Use /mentions.")
            parked = self.social.resume(caller,self.public)
            entry = "lobby" if web_guest else self.initial_room(caller, parked)
            caller.room=entry
            if not parked:caller.rooms={entry}
            else:caller.rooms.add(entry)
            caller.rooms={r for r in caller.rooms if self.room_access(caller,r)}
            if not caller.rooms:caller.rooms={next(r for r in self.public if self.room_access(caller,r))}
            if caller.room not in caller.rooms:caller.room=sorted(caller.rooms)[0]
            if parked and parked[0] in self.public and self.room_access(caller,parked[0]):
                caller.room = parked[0]
                caller.rooms.add(caller.room)
                caller.send(f"Ghost mode resumed in #{caller.room}.")
                self.social.history(caller, after=parked[1], limit=50)
            self.room_send(caller.room, f"* {caller.name} joined #{caller.room}.")
            self.channel_state(caller)
            self.irc_notice(caller, caller.room)
            self.entry_notice(caller)
            caller.send(f"TYPE | #{caller.room} | Message or /command. Enter for roster.")
            self.social.canvas(caller, "", False)
            self.blackjack.snapshot(caller)
            if caller.ui:self.preference(caller)
            self.room_info()
            self.bot.entry(caller,caller.room)
            while raw := await reader.readline():
                if raw.startswith(b'/notice set '):
                    from gathering import notice_text
                    line='/notice set '+notice_text(raw[12:].decode('utf-8','replace'))
                else:line = re.sub(rb"[^ -~]", b"", raw).decode("ascii").strip()[:300]
                if line == "/quit":
                    outcome = "Caller quit"
                    break
                now = time.monotonic()
                while caller.recent and now - caller.recent[0] >= 5:
                    caller.recent.popleft()
                if len(caller.recent) >= 8:
                    caller.send("Please slow down.")
                else:
                    caller.recent.append(now)
                    self.command(caller, line)
                await asyncio.wait_for(writer.drain(), 5)
                if caller.parked or writer.is_closing():
                    outcome = "Ghost mode" if caller.parked else "Session closed"
                    break
        except (ValueError, OSError, asyncio.TimeoutError) as error:
            outcome = ("Connection timed out" if isinstance(error, asyncio.TimeoutError)
                       else "Invalid handshake or oversized line" if isinstance(error, ValueError)
                       else f"Transport error ({type(error).__name__})")
            self.network_control.record(board, "error", outcome)
        finally:
            if caller and self.online.get(caller.id) is caller:
                self.network_control.record(board, "disconnected", getattr(caller, "disconnect_reason", outcome),
                                            getattr(caller, "link_session_id", None))
                self.disconnect(caller)
            writer.close()


async def run(config):
    host = config.get("host", "127.0.0.1")
    boards = config["boards"]
    if BOT_BOARD in boards:
        raise ValueError("The channel service board ID is reserved.")
    if (not boards or any(not re.fullmatch("[a-z0-9-]{1,20}", name)
                          or not token.isascii() or len(token) < 32 for name, token in boards.items())
            or len(set(boards.values())) != len(boards)):
        raise ValueError("Set a distinct random token of at least 32 ASCII characters per board.")
    context = None
    if config.get("cert"):
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.load_cert_chain(config["cert"], config["key"])
    elif host != "127.0.0.1":
        raise ValueError("TLS required for non-loopback listeners.")
    archive=PublicArchive(config["audit_db"],config["audit_key"]) if config.get("audit_db") and config.get("audit_key") else None
    hub = Hub(boards, config.get("stats_db", "eternal-link-stats.sqlite3"), config.get("profiles"),archive)
    hub.relay_routes_file = config.get("relay_routes_file")
    hub.refresh_irc_routes()
    if path := config.get("web_guest_secret_file"):
        secret_file = Path(path)
        if secret_file.stat().st_mode & 0o077 or GUEST_BOARD in hub.boards:
            raise ValueError("Guest admission requires a private secret and an unused Web Guest ID.")
        hub.web_guest_secret = secret_file.read_text(encoding="ascii").strip()
        if not re.fullmatch(r"[a-f0-9]{64}", hub.web_guest_secret):
            raise ValueError("Invalid guest admission configuration.")
    async def expire_archive():
        last_purge=0
        while True:
            hub.expire_presence()
            hub.refresh_irc_routes()
            hub.network_control.expire()
            hub.bot.tick()
            if archive and time.monotonic()-last_purge>=60:archive.purge();last_purge=time.monotonic()
            await asyncio.sleep(1)
    expiry=asyncio.create_task(expire_archive())
    server = await asyncio.start_server(hub.connect, host, config.get("port", 8765),
                                       limit=2048, ssl=context)
    admin_socket = config.get("admin_socket")
    admin_server = None
    if admin_socket:
        socket_path = Path(admin_socket)
        directory = socket_path.parent
        if directory.stat().st_mode & 0o077:
            raise ValueError("The admin socket directory must be private (mode 0700).")
        if socket_path.is_socket():
            socket_path.unlink()
        admin_server = await asyncio.start_unix_server(hub.admin_connect, path=admin_socket, limit=256)
        socket_path.chmod(0o600)
    enrollment_server = None
    if options := config.get("enrollment"):
        if not admin_socket:
            raise ValueError("Enrollment requires private hub administration.")
        secret_path = Path(options["secret_file"])
        if secret_path.stat().st_mode & 0o077:
            raise ValueError("The enrollment secret must be private (mode 0600).")
        hub.enrollment = Enrollment(hub, secret_path.read_bytes(), options["origin"],
                                    options["hostname"], options["port"], options["sender"])
        enrollment_path = socket_path.with_name("enrollment.sock")
        if enrollment_path.is_socket():
            enrollment_path.unlink()
        enrollment_server = await asyncio.start_unix_server(
            hub.enrollment_connect, path=enrollment_path, limit=4096)
        enrollment_path.chmod(0o600)
    async with server:
        print(f"Listening on {server.sockets[0].getsockname()}", flush=True)
        try:
            await server.serve_forever()
        finally:
            if enrollment_server:
                enrollment_server.close()
                await enrollment_server.wait_closed()
                enrollment_path.unlink(missing_ok=True)
            if admin_server:
                admin_server.close()
                await admin_server.wait_closed()
                socket_path.unlink(missing_ok=True)
            expiry.cancel()
            await hub.bot.close()
            if archive:archive.db.close()
            hub.stats.close()


if __name__ == "__main__":
    asyncio.run(run(json.loads(Path(sys.argv[1]).read_text())))
