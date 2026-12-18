"""Email-verified board enrollment backed by the hub's board-key registry."""
import base64
import hashlib
import hmac
import re
import secrets
import time
from email.message import EmailMessage

EMAIL = re.compile(r"[a-zA-Z0-9_+%'~-]+(?:\.[a-zA-Z0-9_+%'~-]+)*@[a-zA-Z0-9-]+(?:\.[a-zA-Z0-9-]+)+")
HOST = re.compile(r"(?=.{1,253}\Z)[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?(?:\.[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?)+")
TOKEN = re.compile(r"[A-Za-z0-9_-]{43}")
PLATFORMS = ("Synchronet", "Mystic", "MajorBBS v10", "Other")
SYSTEMS = ("Linux", "Windows", "Other")
VERIFY_TTL = 3600
CLAIM_TTL = 900


class InvalidEnrollment(ValueError):
    pass


def digest(value):
    return hashlib.sha256(value.encode("ascii")).hexdigest()


def init_enrollment_tables(database):
    database.executescript("""
        CREATE TABLE IF NOT EXISTS enrollment (
            id TEXT PRIMARY KEY, name TEXT NOT NULL, platform TEXT NOT NULL,
            os TEXT NOT NULL, host TEXT NOT NULL, port INTEGER NOT NULL,
            email TEXT NOT NULL, created INTEGER NOT NULL,
            verify TEXT UNIQUE, verify_until INTEGER NOT NULL,
            verified INTEGER, board TEXT UNIQUE, claim TEXT UNIQUE,
            claim_until INTEGER, rejected INTEGER
        );
        CREATE INDEX IF NOT EXISTS enrollment_recent ON enrollment(created);
    """)

class Enrollment:
    def __init__(self, hub, secret, origin, hostname, port, sender, clock=time.time):
        self.hub = hub
        self.db = hub.stats
        if len(secret) < 32 or not origin.startswith("https://") or not HOST.fullmatch(origin[8:]):
            raise ValueError("Configure a private enrollment secret and HTTPS origin.")
        if not HOST.fullmatch(hostname) or not 1 <= port <= 65535 or not EMAIL.fullmatch(sender):
            raise ValueError("Invalid enrollment endpoint or sender.")
        self.secret, self.origin = secret, origin
        self.hostname, self.port, self.sender, self.clock = hostname, port, sender, clock
        self.verifications_in_flight = set()
        init_enrollment_tables(self.db)

    def email(self, address, purpose, token):
        msg = EmailMessage()
        msg["From"] = self.sender
        msg["To"] = address
        action = "Verify your sysop email" if purpose == "verify" else "Retrieve your Eternal Link credentials"
        msg["Subject"] = action
        minutes = VERIFY_TTL // 60 if purpose == "verify" else CLAIM_TTL // 60
        msg.set_content(
            f"{action} using the link below. It expires in {minutes} minutes.\n\n"
            f"{self.origin}/enroll/{purpose}#code={token}\n\n"
            "If you did not request this, you can ignore this message.\n"
        )
        return msg

    def request(self, data):
        name = data.get("name", "").strip()
        platform = data.get("platform", "")
        os_name = data.get("os", "")
        host = data.get("host", "").strip().lower()
        port = data.get("port", "")
        email = data.get("email", "").strip()
        if not (re.fullmatch(r"[ -~]{2,72}", name) and platform in PLATFORMS and os_name in SYSTEMS
                and HOST.fullmatch(host) and re.fullmatch(r"[0-9]{1,5}", port) and 1 <= int(port) <= 65535
                and len(email) <= 254 and EMAIL.fullmatch(email)):
            raise InvalidEnrollment("Check the board details, public hostname, port, and email address.")
        now = int(self.clock())
        with self.db:
            self.db.execute("DELETE FROM enrollment WHERE (verified IS NULL AND verify_until <= ?) OR "
                            "(board IS NULL AND created <= ?)", (now, now - 30 * 86400))
            per_address, total = self.db.execute(
                "SELECT count(CASE WHEN lower(email) = lower(?) THEN 1 END), count(*) "
                "FROM enrollment WHERE created > ?", (email, now - 3600)).fetchone()
            if per_address >= 3 or total >= 30:
                return None
            token = secrets.token_urlsafe(32)
            self.db.execute(
                "INSERT INTO enrollment(id,name,platform,os,host,port,email,created,verify,verify_until) "
                "VALUES(?,?,?,?,?,?,?,?,?,?)", (secrets.token_hex(8), name, platform, os_name, host,
                                                 int(port), email, now, digest(token), now + VERIFY_TTL))
        return self.email(email, "verify", token)

    def new_board_id(self, name):
        stem = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:20].rstrip("-") or "bbs"
        board = stem
        prefix = stem[:15].rstrip("-")
        while self.hub.board_registered(board):
            board = f"{prefix}-{secrets.token_hex(2)}"
        return board

    def verify(self, token):
        if not TOKEN.fullmatch(token):
            return False, None
        now = int(self.clock())
        row = self.db.execute(
            "SELECT id,email,name,board,claim FROM enrollment WHERE verify=? AND verify_until>? AND rejected IS NULL",
            (digest(token), now)).fetchone()
        if not row:
            return False, None
        request_id, email, name, board, claim = row
        # The same verified email link produces the same claim on a mail-delivery retry.
        claim_token = base64.urlsafe_b64encode(hmac.digest(
            self.secret, f"eternal-link/auto-claim/v1:{token}".encode("ascii"), "sha256"
        )).decode("ascii").rstrip("=")
        claim_digest = digest(claim_token)
        if board:
            if not self.hub.board_enabled(board):
                return False, None
            if claim is None:
                # The recipient already redeemed the key while delivery completion was pending.
                return True, None
            if claim != claim_digest:
                # An administrator has since issued a different key.
                return False, None
            with self.db:
                self.db.execute("UPDATE enrollment SET claim_until=? WHERE id=?",
                                (now + CLAIM_TTL, request_id))
        else:
            board = self.new_board_id(name)
            key = self.derive_key(board, claim_token)
            with self.db:
                self.hub.store_board_digest(board, digest(key))
                self.db.execute(
                    "UPDATE enrollment SET verified=?, board=?, claim=?, claim_until=? WHERE id=?",
                    (now, board, claim_digest, now + CLAIM_TTL, request_id))
            self.hub.board_key_changed(board)
        return True, self.email(email, "retrieve", claim_token)

    def finish_verification(self, token):
        with self.db:
            self.db.execute("UPDATE enrollment SET verify=NULL WHERE verify=?", (digest(token),))

    def queue(self):
        rows = self.db.execute(
            "SELECT id,name,platform,os,host,port,email FROM enrollment WHERE verified IS NOT NULL "
            "AND board IS NULL AND rejected IS NULL ORDER BY verified LIMIT 30")
        return "\n".join(f"{i} | {name} | {p}/{os_name} | {host}:{port} | {email}"
                         for i, name, p, os_name, host, port, email in rows) or "No verified requests."

    def reject(self, request_id):
        with self.db:
            updated = self.db.execute(
                "UPDATE enrollment SET rejected=? WHERE id=? AND verified IS NOT NULL AND board IS NULL "
                "AND rejected IS NULL", (int(self.clock()), request_id)).rowcount
        return "Request rejected." if updated else "No pending verified request with that ID."

    def derive_key(self, board, token):
        return hmac.digest(self.secret, f"eternal-link/enrollment/v1:{board}:{token}".encode("ascii"),
                           "sha256").hex()

    def issue(self, command, target):
        now = int(self.clock())
        if command == "enrollment-approve":
            row = self.db.execute(
                "SELECT id, email, name FROM enrollment WHERE id=? AND verified IS NOT NULL AND board IS NULL "
                "AND rejected IS NULL", (target,)).fetchone()
            if not row:
                raise InvalidEnrollment("No pending verified request with that ID.")
            request_id, email, name = row
            board = self.new_board_id(name)
        else:
            row = self.db.execute("SELECT id, email FROM enrollment WHERE board=?", (target,)).fetchone()
            if not row:
                raise InvalidEnrollment("No verified contact on file for that board.")
            request_id, email = row
            board = target
        token = secrets.token_urlsafe(32)
        key = self.derive_key(board, token)
        with self.db:
            self.hub.store_board_digest(board, digest(key))
            self.db.execute("UPDATE enrollment SET board=?, claim=?, claim_until=? WHERE id=?",
                            (board, digest(token), now + CLAIM_TTL, request_id))
        self.hub.board_key_changed(board)
        return board, self.email(email, "retrieve", token)

    def retrieve(self, token):
        if not TOKEN.fullmatch(token):
            return None
        now = int(self.clock())
        with self.db:
            row = self.db.execute(
                "UPDATE enrollment SET claim=NULL, claim_until=NULL WHERE claim=? AND claim_until>? RETURNING board",
                (digest(token), now)).fetchone()
        if row:
            board = row[0]
            key = self.derive_key(board, token)
            if self.hub.authenticate_board(board, key):
                return {"board": board, "key": key, "host": self.hostname, "port": self.port}
        return None

    def dispatch(self, request):
        if not isinstance(request, dict) or any(not isinstance(v, str) for v in request.values()):
            raise InvalidEnrollment("Invalid request.")
        action = request.get("action", "")
        if action == "request":
            return {"ok": True}, self.request(request)
        token = request.get("code", "")
        if action == "verify":
            ok, mail = self.verify(token)
            return {"ok": ok}, mail
        if action == "retrieve":
            credentials = self.retrieve(token)
            return {"ok": credentials is not None, "credentials": credentials}, None
        raise InvalidEnrollment("Invalid action.")
