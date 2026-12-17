"""Moderation delegated by a verified sysop for callers from their own board."""

from community import CALLER_ID


class BoardModeration:
    commands = frozenset({"/boardmod", "/boardunmod", "/boardmute", "/boardunmute", "/boardkick"})

    def __init__(self, hub):
        self.hub = hub
        self.db = hub.stats
        self.db.executescript("""
            CREATE TABLE IF NOT EXISTS board_mute (
                account TEXT PRIMARY KEY
            );
        """)

    def moderator(self, account):
        return bool(self.db.execute("""
            SELECT 1 FROM board_moderator AS m
            JOIN board_role AS r ON r.caller=m.granted_by AND r.role='sysop'
            WHERE m.account=?
        """, (account,)).fetchone())

    def muted(self, account):
        return bool(self.db.execute("SELECT 1 FROM board_mute WHERE account=?", (account,)).fetchone())

    def authority(self, caller, account):
        if (not CALLER_ID.fullmatch(account) or caller.id == account
                or caller.id.split("/")[0] != account.split("/")[0]
                or caller.id.startswith("web-guest/")):
            return False, False
        sysop = self.hub.board_sysop(caller)
        if not sysop and not self.moderator(caller.id):
            return False, False
        protected = self.db.execute("""
            SELECT 1 FROM board_role WHERE caller=? AND role='sysop'
            UNION SELECT 1 FROM moderator WHERE id=?
        """, (account, account)).fetchone()
        return sysop and not protected, not protected and (sysop or not self.moderator(account))

    def controls(self, caller, account):
        assign, act = self.authority(caller, account)
        return dict(assign=assign, act=act, moderator=self.moderator(account), muted=self.muted(account)) if assign or act else None

    def command(self, caller, command, arg):
        if not arg:
            caller.send("Use " + command + " BOARD/ID. Find the ID in /who or the roster.")
            return
        account = self.hub.community.resolve(caller, arg)
        if not account:
            return
        assign, act = self.authority(caller, account)
        if command in {"/boardmod", "/boardunmod"}:
            if not assign:
                caller.send("A verified sysop from that caller's board must assign board moderators.")
                return
            with self.db:
                if command == "/boardmod":
                    self.db.execute("INSERT OR REPLACE INTO board_moderator VALUES (?,?)", (account, caller.id))
                else:
                    self.db.execute("DELETE FROM board_moderator WHERE account=?", (account,))
            result = "Board moderator granted." if command == "/boardmod" else "Board moderator removed."
        elif not act:
            caller.send("You can moderate callers from your own board within your assigned permissions.")
            return
        elif command in {"/boardmute", "/boardunmute"}:
            with self.db:
                if command == "/boardmute":
                    self.db.execute("INSERT OR IGNORE INTO board_mute VALUES (?)", (account,))
                else:
                    self.db.execute("DELETE FROM board_mute WHERE account=?", (account,))
            result = "Muted by your board." if command == "/boardmute" else "Board mute removed."
        else:
            peer = self.hub.online.get(account)
            if not peer:
                caller.send("That caller is already offline.")
                return
            result = "Disconnected from Eternal Link by your board."
            peer.disconnect_reason = "Disconnected by board moderator"
            peer.send(result)
            peer.writer.close()
        caller.send(f"{account}: {result}")
        if command != "/boardkick" and (peer := self.hub.online.get(account)):
            peer.send(result)
        self.hub.room_info()
