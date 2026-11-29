"""Loopback hub-master dashboard. Access through an authenticated SSH tunnel."""
import argparse
import base64
import getpass
import hmac
from pathlib import Path
import os
import stat
import html
from http.server import BaseHTTPRequestHandler, HTTPServer
import re
import secrets
import socket
from urllib.parse import parse_qs
from http.cookies import SimpleCookie, CookieError
import time

OPERATIONS = ("mod", "unmod", "mute", "unmute", "kick", "board-role", "web-invite", "board-add", "board-rotate", "board-revoke")
PANELS = (("Boards and traffic", "stats"), ("Connected callers", "who"),
          ("Verified board and network roles", "roles"), ("IRC relay", "relay"), ("Board link key status", "board-keys"), ("Harassment reports", "reports"))


def admin_call(path, command):
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as channel:
        channel.settimeout(3)
        channel.connect(path)
        channel.sendall(command.encode("ascii") + b"\n")
        with channel.makefile("r", encoding="ascii", errors="replace") as response:
            return response.read(65536)


class Dashboard(BaseHTTPRequestHandler):
    def reply(self, status, content, challenge=False, cookie=None):
        self.send_response(status)
        if challenge:
            self.send_header("WWW-Authenticate", 'Basic realm="Eternal Link Hub Master"')
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options","nosniff")
        self.send_header("Referrer-Policy","no-referrer")
        if cookie:
            self.send_header("Set-Cookie",cookie)
        self.send_header("Content-Security-Policy", f"default-src 'none'; style-src 'nonce-{self.server.csrf}'; frame-ancestors 'none'; form-action 'self'")
        self.end_headers()
        self.wfile.write(content.encode("utf-8"))

    def login_page(self, message=""):
        self.reply(200,f'''<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Eternal Link Hub Master sign in</title>
        <style nonce="{self.server.csrf}">:root{{color-scheme:dark}}body{{background:#0b121c;color:#e4edf4;font:16px/1.6 system-ui;max-width:460px;margin:12vh auto;padding:24px}}h1{{color:#65decf}}input,button{{font:inherit;padding:12px;width:100%;margin:10px 0;background:#101d2b;color:#e4edf4;border:1px solid #476178;border-radius:6px}}button{{background:#65decf;color:#082623;font-weight:700}}p{{color:#a0b3c3}}</style>
        <h1>Eternal Link<br>Hub Master</h1><p>Authenticated administration through your SSH tunnel.</p>
        <form method="post" action="/login"><input type="hidden" name="csrf" value="{self.server.csrf}"><label for="password">Hub-master password</label><input id="password" name="password" type="password" required autocomplete="current-password"><button>Sign in</button></form><p role="status">{html.escape(message)}</p></html>''')

    def valid_address(self):
        if self.headers.get("Host") != f"127.0.0.1:{self.server.server_port}" or self.path not in {"/","/login","/logout"}:
            self.reply(403,"Use the dashboard's loopback address.")
            return False
        return True

    def authorized(self):
        if not self.valid_address():
            return False
        actual=self.headers.get("Authorization","").encode("utf-8")
        if actual and hmac.compare_digest(actual,self.server.authorization):
            return True
        try:
            cookie=SimpleCookie(self.headers.get("Cookie",""))
            expires=self.server.sessions.get(cookie["el_admin"].value,0)
        except (ValueError,KeyError,CookieError):
            expires=0
        if expires>time.monotonic():
            return True
        self.login_page()
        return False

    def render(self, result=""):
        content = ['<!doctype html><html lang="en"><meta charset="utf-8">',
                   '<meta name="viewport" content="width=device-width,initial-scale=1">',
                   f'''<title>Eternal Link Hub Master</title><style nonce="{self.server.csrf}">
                   :root{{color-scheme:dark}}body{{background:#0b121c;color:#e4edf4;font:16px/1.6 system-ui;max-width:1100px;margin:40px auto;padding:24px}}
                   h1{{color:#65decf}}h2{{font-size:1.15rem;margin-top:32px}}pre{{white-space:pre-wrap;overflow-wrap:anywhere;background:#101d2b;border:1px solid #26394a;border-radius:10px;padding:20px}}
                   input,select,button{{font:inherit;padding:10px;background:#101d2b;color:#e4edf4;border:1px solid #476178;border-radius:5px;margin:5px}}button{{background:#65decf;color:#082623;font-weight:700}}label{{display:inline-block}}p{{color:#a0b3c3}}[role=status]{{border-left:3px solid #65decf;padding:15px;background:#101d2b;color:#e4edf4}}
                   </style><h1>Eternal Link <span>Hub Master</span></h1><p>Authenticated administration · SSH tunnel only</p>''' ]
        if result:
            content.append(f'<p role="status">{html.escape(result)}</p>')
        for title, command in PANELS:
            information = admin_call(self.server.socket_path, command)
            content.append(f"<h2>{title}</h2><pre>{html.escape(information)}</pre>")
        options = "".join(f"<option>{command}</option>" for command in OPERATIONS)
        content.append(f'''
            <h2>Moderation and access</h2>
            <form method="post">
            <input type="hidden" name="csrf" value="{self.server.csrf}">
            <label>Action <select name="command">{options}</select></label>
            <label>Caller or board ID <input name="target" placeholder="board/id or board" required></label>
            <label>Board role <select name="role"><option value="none">None / revoke</option><option value="sysop">Board Sysop</option><option value="staff">Board Staff</option></select></label>
            <button>Apply</button></form><p>mod / unmod grants or revokes Network Staff and moderation authority.
            Board roles are verified labels only. web-invite issues a single-use, five-minute
            browser sign-in code for an existing board/account ID. board-add creates a board key; board-rotate replaces it and disconnects existing links; board-revoke blocks and disconnects the board. Enter a board ID for these actions. Keys are shown once; send them to the sysop through a private channel.</p><form method="post" action="/logout"><input type="hidden" name="csrf" value="{self.server.csrf}"><button>Sign out</button></form></html>''')
        self.reply(200, "\n".join(content))

    def do_GET(self):
        if self.authorized():
            try:
                self.render()
            except OSError:
                self.reply(503, "Hub admin socket unavailable.")

    def do_POST(self):
        if not self.valid_address():
            return
        if self.path != "/login" and not self.authorized():
            return
        length = self.headers.get("Content-Length", "")
        if not re.fullmatch(r"[0-9]{1,4}", length) or int(length) > 1024:
            self.reply(400, "Invalid request.")
            return
        self.connection.settimeout(4)
        try:
            values = parse_qs(self.rfile.read(int(length)).decode("utf-8"), max_num_fields=4)
            csrf = values.get("csrf", [""])[0].encode("utf-8")
            if self.path == "/login":
                if not hmac.compare_digest(csrf,self.server.csrf.encode("ascii")):
                    self.reply(403,"Invalid control token.")
                    return
                now=time.monotonic()
                self.server.login_attempts=[t for t in self.server.login_attempts if now-t<60]
                if len(self.server.login_attempts)>=10:
                    self.reply(429,"Sign-in limit reached. Try again shortly.")
                    return
                self.server.login_attempts.append(now)
                password=values.get("password",[""])[0]
                actual=b"Basic "+base64.b64encode(("hubmaster:"+password).encode())
                if not hmac.compare_digest(actual,self.server.authorization):
                    self.login_page("Sign-in failed.")
                    return
                self.server.sessions={key:expiry for key,expiry in self.server.sessions.items() if expiry>now}
                if len(self.server.sessions)>=8:
                    self.reply(429,"Session limit reached.")
                    return
                key=secrets.token_urlsafe(32);self.server.sessions[key]=now+3600
                self.reply(200,'<p>Signed in. <a href="/">Open hub dashboard</a></p>',cookie=f'el_admin={key}; Path=/; HttpOnly; SameSite=Strict; Max-Age=3600')
                return
            if self.path == "/logout":
                if not hmac.compare_digest(csrf,self.server.csrf.encode("ascii")):
                    self.reply(403,"Invalid control token.")
                    return
                try:
                    cookie=SimpleCookie(self.headers.get("Cookie",""));self.server.sessions.pop(cookie["el_admin"].value,None)
                except (ValueError,KeyError,CookieError):
                    pass
                self.reply(200,'<p>Signed out. <a href="/">Sign in again</a></p>',cookie='el_admin=; Path=/; HttpOnly; SameSite=Strict; Max-Age=0')
                return
            command = values.get("command", [""])[0]
            role = values.get("role", ["none"])[0]
            target = values.get("target", [""])[0].strip().lower()
            if not hmac.compare_digest(csrf, self.server.csrf.encode("ascii")):
                self.reply(403, "Invalid control token.")
            elif command not in OPERATIONS or not re.fullmatch(r"[a-z0-9-]{1,20}" if command.startswith("board-") and command!="board-role" else r"[a-z0-9-]{1,20}/[a-z0-9_-]{1,24}", target):
                self.reply(400, "Choose an operation and a caller ID.")
            elif command == "board-role" and role not in {"sysop", "staff", "none"}:
                self.reply(400,"Choose a board role.")
            else:
                if command == "board-role":
                    target += " " + role
                result = admin_call(self.server.socket_path, command + " " + target)
                self.render(result)
        except ValueError:
            self.reply(400, "Invalid request.")
        except OSError:
            self.reply(503, "Hub admin socket unavailable.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--socket", required=True)
    parser.add_argument("--port", type=int, default=8788)
    parser.add_argument("--password-file", help="Private service-account file (mode 0600)")
    args = parser.parse_args()
    if args.password_file:
        path = Path(args.password_file)
        info = path.stat()
        if info.st_uid != os.getuid() or stat.S_IMODE(info.st_mode) != 0o600:
            parser.error("Password file must be owned by this account and mode 0600.")
        password = path.read_text().strip()
    else:
        password = getpass.getpass("Hub dashboard password: ")
    if len(password) < 16:
        parser.error("Use at least 16 characters.")
    with HTTPServer(("127.0.0.1", args.port), Dashboard) as server:
        server.socket_path = args.socket
        server.authorization = b"Basic " + base64.b64encode(("hubmaster:" + password).encode("utf-8"))
        server.csrf = secrets.token_urlsafe(32)
        server.sessions = {}
        server.login_attempts = []
        server.serve_forever()


if __name__ == "__main__":
    main()
