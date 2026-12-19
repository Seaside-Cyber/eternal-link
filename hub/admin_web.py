"""Private Hub Master dashboard, served on loopback through an SSH tunnel."""

import argparse
import base64
from http.cookies import CookieError, SimpleCookie
from http.server import BaseHTTPRequestHandler, HTTPServer
import hmac
import json
import os
from pathlib import Path
import re
import secrets
import socket
import sqlite3
import stat
import time
from urllib.parse import parse_qs, urlencode, urlsplit

from announcement import (DEFAULT_PATH, FEATURED_CHANNELS, promotion_path, read_promotion, save_promotion,
                          read as read_announcement, save as save_announcement)
from network_control import NETWORK, pause_minutes, read_network
from relay_config import Route, SOURCE_ROOMS, read as read_relay, save as save_relay

from admin_dashboard import (
    ACTIONS, BOARD_OPERATIONS, BOARD_ROLES, REPORT_OPERATIONS, REQUEST_OPERATIONS,
    action, dashboard, e, journal, read_state, table, tables, utc,
)

BOARD = r"[a-z0-9-]{1,20}"
CALLER = BOARD + r"/[a-z0-9_-]{1,24}"
TOKEN = r"[A-Za-z0-9_-]{43}"
COOKIE = "el_admin"
LIFETIME = 1800
NAV = (("overview", "Overview"), ("enrollment", "Enrollment"), ("boards", "Boards"),
       ("reports", "Reports"), ("callers", "Callers"), ("roles", "Roles"),
       ("rooms", "Rooms"), ("activity", "Traffic"), ("history", "Action log"))
CLAIM = """'use strict';
const form = document.querySelector('form');
const ticket = new URLSearchParams(location.hash.slice(1)).get('ticket');
history.replaceState(null, '', '/claim');
if (ticket && /^[A-Za-z0-9_-]{43}$/.test(ticket)) {
  form.elements.ticket.value = ticket;
  form.requestSubmit();
} else {
  document.querySelector('p').textContent = 'Open Hub Master from your desktop launcher again.';
}
"""


def admin_call(path, command):
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as channel:
        channel.settimeout(10)
        channel.connect(path)
        channel.sendall(command.encode("ascii") + b"\n")
        with channel.makefile("r", encoding="ascii") as response:
            result = response.read(131073)
    if not result or len(result) > 131072:
        raise OSError("Hub response unavailable")
    return result.strip()


def caller_rows(output):
    callers = []
    for line in output.splitlines():
        account, _, name = line.partition(" ")
        if re.fullmatch(CALLER, account):
            callers.append((account, name))
    return callers


def board_labels(output):
    labels = {}
    for line in output.splitlines():
        board = line[:20].strip()
        if re.fullmatch(BOARD, board) and len(line) > 21:
            name, _, details = line[21:].partition(" | ")
            _, _, platform = details.partition(" | ")
            labels[board] = (name, platform)
    return labels


def form_target(operation, target):
    if operation not in ACTIONS:
        return False
    if operation in {"pause-link", "resume-link"}:
        return target == NETWORK or bool(re.fullmatch(BOARD, target))
    if operation in BOARD_OPERATIONS:
        pattern = BOARD
    elif operation in REQUEST_OPERATIONS:
        pattern = r"[a-f0-9]{16}"
    elif operation in REPORT_OPERATIONS:
        pattern = r"[1-9][0-9]{0,8}"
    else:
        pattern = CALLER
    return bool(re.fullmatch(pattern, target))


def configure(server, socket_path, database, operator_db, password, relay_file=None, announcement_file=None):
    server.socket_path = socket_path
    server.database = database
    server.operator_db = operator_db
    server.relay_file = relay_file
    server.announcement_file = announcement_file or Path(operator_db).with_name("chat-announcement.txt")
    server.promotion_file = promotion_path(server.announcement_file)
    server.authorization = b"Basic " + base64.b64encode(("hubmaster:" + password).encode())
    server.login_csrf = secrets.token_urlsafe(32)
    server.tickets = {}
    server.sessions = {}
    server.confirmations = {}
    server.login_attempts = []
    tables(operator_db)


class Dashboard(BaseHTTPRequestHandler):
    def setup(self):
        super().setup()
        self.connection.settimeout(5)

    def log_message(self, *_args):
        # Requests can involve caller identities or credential delivery.
        pass

    @property
    def origin(self):
        return f"http://127.0.0.1:{self.server.server_port}"

    def reply(self, status, body="", *, content_type="text/html; charset=utf-8", cookie=None, location=None):
        data = body.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store, private")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "same-origin")
        self.send_header("Content-Security-Policy",
                         "default-src 'none'; style-src 'self'; script-src 'self'; "
                         "frame-ancestors 'none'; base-uri 'none'; form-action 'self'")
        if cookie:
            self.send_header("Set-Cookie", cookie)
        if location:
            self.send_header("Location", location)
        self.end_headers()
        if data:
            self.wfile.write(data)

    def address_valid(self):
        if self.headers.get("Host") != self.origin.removeprefix("http://"):
            self.reply(403, "Use the local address from the Hub Master launcher.")
            return False
        return True

    def page(self, title, body, session=None, status=200):
        header = '<header class="top"><a href="/">ETERNAL LINK <span>HUB MASTER</span></a>'
        if session:
            links = "".join(f'<a href="/#{anchor}">{label}</a>' for anchor, label in NAV)
            links += '<a href="/network">Network controls</a><a href="/announcement">Announcement</a><a href="/bot">Dialtone</a>'
            if self.server.relay_file:
                links += '<a href="/relay">EternalIRC</a>'
            header += (f'<nav aria-label="Dashboard">{links}</nav><form method="post" action="/logout">'
                       f'{self.csrf_field(session)}<button>Sign out</button></form>')
        document = ('<!doctype html><html lang="en"><meta charset="utf-8">'
                    '<meta name="viewport" content="width=device-width,initial-scale=1">'
                    f'<title>{e(title)} · Eternal Link</title><link rel="stylesheet" href="/portal.css">'
                    f'{header}</header><main><h1>{e(title)}</h1>{body}</main></html>')
        self.reply(status, document)

    def csrf_field(self, session):
        return f'<input type="hidden" name="csrf" value="{session[1]}">'

    def session(self):
        try:
            cookie = SimpleCookie(self.headers.get("Cookie", ""))
            key = cookie[COOKIE].value
            expires, csrf = self.server.sessions[key]
        except (KeyError, CookieError, ValueError):
            return None
        if expires <= time.monotonic():
            self.server.sessions.pop(key, None)
            return None
        return key, csrf

    def login_page(self, message="", status=200):
        self.page("Hub Master", f'''
          <section class="signin">
            <p>Use the desktop launcher to connect through SSH, or sign in with the hub-master password.</p>
            <form method="post" action="/login">
              <input type="hidden" name="csrf" value="{self.server.login_csrf}">
              <label>Hub-master password <input type="password" name="password"
                     autocomplete="current-password" required maxlength="256"></label>
              <button>Sign in</button><p role="status">{e(message)}</p>
            </form>
          </section>''', status=status)

    def new_session(self):
        now = time.monotonic()
        self.server.sessions = {key: session for key, session in self.server.sessions.items() if session[0] > now}
        if len(self.server.sessions) >= 12:
            del self.server.sessions[next(iter(self.server.sessions))]
        key = secrets.token_urlsafe(32)
        self.server.sessions[key] = (now + LIFETIME, secrets.token_urlsafe(32))
        self.reply(303, location="/", cookie=f"{COOKIE}={key}; HttpOnly; SameSite=Strict; Path=/; Max-Age={LIFETIME}")

    def do_GET(self):
        if not self.address_valid():
            return
        route = urlsplit(self.path)
        if route.path == "/portal.css":
            self.reply(200, Path(__file__).with_name("admin_portal.css").read_text(), content_type="text/css; charset=utf-8")
            return
        if route.path == "/claim.js":
            self.reply(200, CLAIM, content_type="text/javascript; charset=utf-8")
            return
        if route.path == "/claim":
            self.page("Opening Hub Master", '<p>Signing in through your SSH tunnel…</p>'
                      '<form action="/claim" method="post"><input type="hidden" name="ticket"></form>'
                      '<noscript>Enable JavaScript or sign in with the hub-master password.</noscript>'
                      '<script src="/claim.js" defer></script>')
            return
        session = self.session()
        if not session:
            self.login_page()
            return
        try:
            if route.path == "/":
                call = lambda cmd: admin_call(self.server.socket_path, cmd)
                data = dashboard(self.server.database, self.server.operator_db, caller_rows(call("who")),
                                 board_labels(call("stats")), call("relay"))
                self.page("Hub Master", '<p class="subheading">Eternal Link network administration</p>' + data, session)
            elif route.path == "/announcement":
                self.announcement_page(session)
            elif route.path == "/bot":
                self.bot_page(session)
            elif route.path == "/network":
                fields = self.fields(route.query, 2)
                board, page = fields.get("board", ""), fields.get("page", "1")
                if (board and board != NETWORK and not re.fullmatch(BOARD, board)
                        or not re.fullmatch(r"[1-9][0-9]{0,2}", page)):
                    raise ValueError("Invalid connection log filter")
                self.network_page(session, board, int(page))
            elif route.path == "/relay" and self.server.relay_file:
                fields = self.fields(route.query, 1)
                self.relay_page(session, editing=fields.get("room", ""))
            elif route.path == "/action":
                fields = self.fields(route.query, 2)
                self.confirm(fields.get("op", ""), fields.get("target", ""), session)
            elif route.path == "/archive":
                fields = self.fields(route.query, 1)
                page = fields.get("page", "1")
                if not re.fullmatch(r"[1-9][0-9]{0,3}", page):
                    raise ValueError("Invalid page")
                self.archive(int(page), session)
            else:
                self.page("Page unavailable", '<p><a href="/">Return to the dashboard</a></p>', session, 404)
        except ValueError:
            self.page("Invalid request", '<p>Return to the dashboard and choose an action.</p>', session, 400)
        except (OSError, sqlite3.Error):
            self.page("Hub data unavailable", '<p>Try again shortly. A service or data source did not respond.</p>', session, 503)

    def announcement_page(self, session, result="", status=200):
        value = read_announcement(self.server.announcement_file)
        promotion = read_promotion(self.server.promotion_file)
        channels = '<option value="">No featured channel</option>' + ''.join(
            f'<option value="{channel}"{" selected" if promotion["channel"] == channel else ""}>#{channel}</option>'
            for channel in FEATURED_CHANNELS)
        self.page("Announcements", f"""
          <section class="confirmation">
            <h2>In-browser chat announcement</h2>
            <p>Shown above the connected chat window.</p>
            <form method="post" action="/announcement">
              {self.csrf_field(session)}<input type="hidden" name="target" value="chat">
              <label>Message <input type="text" name="message" maxlength="180" value="{e(value)}"></label>
              <button name="op" value="save">Save chat announcement</button>
              <button name="op" value="clear">Clear chat announcement</button>
            </form>
          </section>
          <section class="confirmation">
            <h2>Homepage promotion</h2>
            <p>Shown on the web chat welcome page before a caller joins. Choose an optional public channel to feature.</p>
            <form method="post" action="/announcement">
              {self.csrf_field(session)}<input type="hidden" name="target" value="homepage">
              <label>Message <input type="text" name="message" maxlength="180" value="{e(promotion['text'])}"></label>
              <label>Featured channel <select name="channel">{channels}</select></label>
              <button name="op" value="save">Save homepage promotion</button>
              <button name="op" value="clear">Clear homepage promotion</button>
            </form>
          </section>
          <p role="status">{e(result)}</p>
        """, session, status)

    def announcement_action(self, fields, session):
        operation = fields.get("op", "")
        target = fields.get("target", "chat")
        if operation not in {"save", "clear"} or target not in {"chat", "homepage"}:
            raise ValueError("Choose a banner and Save or Clear.")
        text = fields.get("message", "") if operation == "save" else ""
        channel = fields.get("channel", "") if operation == "save" else ""
        try:
            if target == "homepage":
                save_promotion(self.server.promotion_file, text, channel)
            else:
                save_announcement(self.server.announcement_file, text)
        except ValueError as error:
            self.announcement_page(session, str(error), 400)
            return
        journal(self.server.operator_db, "announcement update", "Homepage" if target == "homepage" else "Browser chat")
        label = "Homepage promotion" if target == "homepage" else "Announcement"
        self.announcement_page(session, label + (" saved." if text.strip() or channel else " cleared."))

    def bot_page(self, session, result=""):
        call = lambda cmd: admin_call(self.server.socket_path, cmd)
        status = call("bot status")
        options = {
            "on":"Enable Dialtone", "off":"Disable Dialtone", "auto":"Idle messages (on/off)", "greet":"Greetings (on/off)",
            "interval":"Quiet interval (minutes)", "crowd":"Maximum active callers for idle prompts", "rooms":"Room list (comma separated)",
            "add":"Add content (kind and text)", "remove":"Remove content ID", "list":"List content kind and page",
            "ai":"Hosted mentor (on/off)", "aidaily":"Daily model reply limit (1-100)", "sourcecategory":"Change source category (ID CATEGORY)",
            "sourceadd":"Add RSS/Atom source ([CATEGORY] HTTPS URL)", "sourceon":"Enable source ID", "sourceoff":"Disable source ID",
            "sourceremove":"Remove source ID", "refresh":"Refresh feeds", "clearlearning":"Clear aggregate learning",
            "say":"Post to room (room and text)", "brief":"Post news brief (room)"}
        choices = "".join(f'<option value="{op}">{e(label)}</option>' for op,label in options.items())
        summaries = {kind:call("bot list "+kind) for kind in ("sources","learning","news","holiday","joke","topic","site","greeting","bbs")}
        lists = "".join(f'<details><summary>{e(kind.title())}</summary><pre>{e(value)}</pre></details>' for kind,value in summaries.items())
        self.page("Dialtone community host", f"""
          <section><h2>Status</h2><pre>{e(status)}</pre><p role="status">{e(result)}</p></section>
          <section><h2>Host controls</h2><form method="post" action="/bot">{self.csrf_field(session)}
          <label>Action<select name="op">{choices}</select></label>
          <label>Value<input name="value" maxlength="220"></label><button>Apply</button></form>
          <p>Content examples: <code>joke TEXT</code>, <code>topic lobby | TEXT</code>, <code>site DESCRIPTION | HTTPS_URL</code>, <code>news [CATEGORY |] YYYY-MM-DD | HEADLINE | HTTPS_URL</code>, <code>holiday MM-DD | NAME | GREETING</code>, <code>greeting Hello {{name}}!</code>.</p>
          <p>Sources use HTTPS RSS/Atom feeds. General news is eligible for seven days and scene news for 45 days. The hosted mentor uses explicitly addressed public messages, with caller identities removed and short-lived context. The daily limit counts requests, including failures. The bot stores only aggregate topic interests and usage counts.</p></section>
          <section><h2>Libraries (first ten per category)</h2>{lists}</section>""", session)

    def bot_action(self, fields, session):
        operation = fields.get("op", "")
        value = fields.get("value", "").strip()
        allowed = {"on","off","auto","greet","interval","crowd","rooms","add","remove","list","sourceadd","sourcecategory","sourceon","sourceoff","sourceremove","refresh","clearlearning","say","brief","ai","aidaily"}
        if operation not in allowed or len(value)>220 or any(not 32<=ord(c)<=126 for c in value):
            raise ValueError("Invalid host control")
        result = admin_call(self.server.socket_path, "bot "+operation+(" "+value if value else ""))
        if operation != "list": journal(self.server.operator_db,"bot "+operation,"Dialtone")
        self.bot_page(session, result)

    def network_page(self, session, selected, page):
        holds, boards, events, more = read_network(self.server.database, selected, page)

        def hold_label(target):
            if target not in holds:
                return "Open"
            return f"Paused until {utc(holds[target])}" if holds[target] is not None else "Paused until resumed"

        def controls(target):
            if target in holds:
                return action("resume-link", target, "Resume") + " " + action("pause-link", target, "Change pause")
            return action("pause-link", target, "Pause entire network" if target == NETWORK else "Pause")

        service = table(
            ["Board", "Key", "Board admission", "Controls"],
            [(e(name) + f" <code>{e(board)}</code>", "Enabled" if enabled else "Revoked",
              hold_label(board), controls(board)) for board, enabled, name in boards],
            "No linked boards.")
        log_rows = []
        for at, board, event, detail in events:
            link = f'<a href="/network?{e(urlencode({"board": board}))}">{e(board)}</a>' if board else "Unidentified"
            log_rows.append((utc(at), link, e(event.title()), e(detail)))
        log_table = table(["Time", "Board", "Event", "Detail"], log_rows, "No matching events.")
        options = [("", "All boards"), (NETWORK, "Network controls"), ("web-guest", "Browser guests")]
        options.extend((board, name) for board, _, name in boards if board != "web-guest")
        if selected and selected not in {target for target, _ in options}:
            options.append((selected, selected))
        chooser = "".join(
            f'<option value="{e(target)}"{" selected" if selected == target else ""}>{e(name)}</option>'
            for target, name in options)
        pagination = []
        if page > 1:
            pagination.append(f'<a href="/network?{e(urlencode({"board": selected, "page": page - 1}))}#connections">Newer events</a>')
        if more and page < 999:
            pagination.append(f'<a href="/network?{e(urlencode({"board": selected, "page": page + 1}))}#connections">Older events</a>')
        body = f"""
          <section><h2>Network admission</h2>
            <p><strong>{hold_label(NETWORK)}</strong></p>
            <p>A network pause closes BBS, browser and IRC relay chat sessions. Hub Master and enrollment stay available.</p>
            <p class="actions">{controls(NETWORK)}</p>
          </section>
          <section><h2>Board pauses</h2>
            <p>Board pauses and the network pause work independently. Resuming a board preserves its current key status.</p>
            {service}
          </section>
          <section id="connections"><h2>Connection log</h2>
            <p>Successful connections, disconnects, rejections, protocol errors and pause changes.
            Records are kept for up to 30 days or 10,000 events. The log excludes keys and chat text.</p>
            <form method="get" action="/network#connections">
              <label>Show <select name="board">{chooser}</select></label><button>Filter</button>
            </form>
            {log_table}
            <p class="actions">{' '.join(pagination)}</p>
          </section>
        """
        self.page("Network controls", body, session)

    def relay_page(self, session, message="", status=200, editing=""):
        enabled, routes = read_relay(self.server.relay_file)
        online = {account for account, _ in caller_rows(admin_call(self.server.socket_path, "who"))}
        rows = []
        for route in routes:
            connected = ("eternal-irc/" + route.account) in online
            state = "Disabled" if not enabled else "Connected" if connected else "Waiting for IRC"
            rows.append(
                f'<tr><th scope="row">#{e(route.room)}</th><td>{e(route.host)}:{route.port}</td>'
                f'<td>{e(route.channel)}</td><td>{e(route.nick)}</td><td>{state}</td>'
                f'<td><a href="/relay?room={e(route.room)}#edit">Edit</a><form method="post" action="/relay">{self.csrf_field(session)}'
                f'<input type="hidden" name="room" value="{e(route.room)}">'
                '<button name="op" value="remove">Remove route</button></form></td></tr>')
        selected = next((route for route in routes if route.room == editing), None)
        choices = "".join(f'<option value="{room}"{" selected" if selected and room == selected.room else ""}>#{room}</option>'
                          for room in SOURCE_ROOMS)
        host, port, channel, nick = (selected.host, selected.port, selected.channel, selected.nick) if selected else ("", 6697, "", "")
        toggle = 'disable' if enabled else 'enable'
        body = f"""
          <p role="status">{e(message)}</p>
          <section>
            <h2>Relay {'enabled' if enabled else 'disabled'}</h2>
            <form method="post" action="/relay">
              {self.csrf_field(session)}
              <button name="op" value="{toggle}">{toggle.title()} EternalIRC</button>
            </form>
            <p>Each route links one public Eternal Link room to one IRC channel in both directions.
            Callers see the destination when they enter. The relay sends ordinary room messages.
            Private messages and invite-only rooms stay on Eternal Link.</p>
            <div class="table-wrap" tabindex="0"><table>
              <thead><tr><th>Eternal Link room</th><th>TLS server</th><th>IRC channel</th>
              <th>Nickname</th><th>Connection</th><th>Action</th></tr></thead>
              <tbody>{''.join(rows)}</tbody>
            </table></div>
          </section>
          <section id="edit">
            <h2>Add or update a route</h2>
            <p>Choose the same Eternal Link room to replace its current route. Use a distinct nickname for
            each route on the same IRC server and port. Enable the relay above when the mappings are ready.</p>
            <form method="post" action="/relay">
              {self.csrf_field(session)}
              <label>Eternal Link room <select name="room">{choices}</select></label>
              <label>IRC TLS hostname <input name="host" type="text" maxlength="253" value="{e(host)}" required></label>
              <label>TLS port <input name="port" type="number" min="1" max="65535" value="{port}" required></label>
              <label>IRC channel <input name="channel" type="text" maxlength="50" value="{e(channel)}" required></label>
              <label>IRC nickname <input name="nick" type="text" maxlength="30" value="{e(nick)}" required></label>
              <button name="op" value="save">Save route</button>
            </form>
          </section>
        """
        self.page("EternalIRC", body, session, status)

    def relay_action(self, fields, session):
        enabled, routes = read_relay(self.server.relay_file)
        operation = fields.get("op", "")
        room = fields.get("room", "")
        try:
            if operation == "save":
                port = fields.get("port", "")
                if not re.fullmatch(r"[0-9]{1,5}", port):
                    raise ValueError("Enter a TLS port from 1 through 65535.")
                route = Route.parse(room, fields.get("host", ""), int(port),
                                    fields.get("channel", ""), fields.get("nick", ""))
                routes = [entry for entry in routes if entry.room != route.room] + [route]
            elif operation == "remove":
                if not any(entry.room == room for entry in routes):
                    raise ValueError("That room has no relay route.")
                routes = [entry for entry in routes if entry.room != room]
                enabled = enabled and bool(routes)
            elif operation in {"enable", "disable"}:
                enabled = operation == "enable"
            else:
                raise ValueError("Choose a relay action.")
            save_relay(self.server.relay_file, enabled, routes)
        except ValueError as error:
            self.relay_page(session, str(error), 400, editing=room)
            return
        journal(self.server.operator_db, "relay " + operation, room or "EternalIRC")
        self.relay_page(session, "Saved. The relay will pick up the change automatically.")

    def confirm(self, operation, target, session):
        if not form_target(operation, target):
            raise ValueError("Invalid action")
        now = time.monotonic()
        valid = {key: item for key, item in self.server.confirmations.items() if item[0] > now}
        if len(valid) >= 64:
            del valid[next(iter(valid))]
        token = secrets.token_urlsafe(32)
        valid[token] = (now + 300, session[0], operation, target)
        self.server.confirmations = valid
        label, description = ACTIONS[operation]
        roles = ('<label>Board role <select name="role"><option value="sysop">Board sysop</option>'
                 '<option value="staff">Board staff</option><option value="none">Remove role</option></select></label>'
                 if operation == "board-role" else "")
        duration = (('<label>Duration in minutes <input type="number" name="minutes" min="1" max="525600"></label>'
                     '<p>Leave the duration blank to keep the pause in place until you resume it.</p>')
                    if operation == "pause-link" else "")
        display_target = "Entire network" if target == NETWORK else target
        return_link = "/network" if operation in {"pause-link", "resume-link"} else "/"
        self.page(label, f'''
          <section class="confirmation"><p>{e(description)}</p><p>Target <strong>{e(display_target)}</strong></p>
          <form method="post" action="/action">{self.csrf_field(session)}
             <input type="hidden" name="confirmation" value="{token}">
             <input type="hidden" name="op" value="{e(operation)}">
             <input type="hidden" name="target" value="{e(target)}">{roles}{duration}
             <button>Confirm {e(label.lower())}</button> <a href="{return_link}">Cancel</a>
          </form></section>''', session)

    def archive(self, page, session):
        text = admin_call(self.server.socket_path, f"audit {page}")
        pages = [f'<a href="/archive?page={page - 1}">Previous page</a>'] if page > 1 else []
        if len(text.splitlines()) == 12 and page < 9999:
            pages.append(f'<a href="/archive?page={page + 1}">Next page</a>')
        self.page("Public moderation archive", f'<p>Public-room records retained for up to 24 hours. Page {page}.</p>'
                  f'<pre>{e(text)}</pre><p class="actions">{" ".join(pages)}</p>', session)

    @staticmethod
    def fields(raw, maximum):
        values = parse_qs(raw, max_num_fields=maximum, keep_blank_values=True, strict_parsing=True)
        if any(len(items) != 1 for items in values.values()):
            raise ValueError("Duplicate fields")
        return {key: items[0] for key, items in values.items()}

    def do_POST(self):
        if not self.address_valid():
            return
        if self.headers.get("Origin") != self.origin:
            self.reply(403, "Open the original Hub Master page.")
            return
        if self.path == "/launch":
            self.launch()
            return
        try:
            length = self.headers.get("Content-Length", "")
            limit = 4096 if self.path == "/announcement" else 1024
            if (not re.fullmatch(r"[0-9]{1,4}", length) or not 0 < int(length) <= limit
                    or self.headers.get_content_type() != "application/x-www-form-urlencoded"):
                raise ValueError("Invalid form")
            fields = self.fields(self.rfile.read(int(length)).decode("utf-8"), 9 if self.path == "/relay" else 5)
            if self.path == "/claim":
                self.claim(fields)
                return
            if self.path == "/login":
                self.login(fields)
                return
            session = self.session()
            if not session:
                self.login_page("Your session expired. Sign in again.", 401)
                return
            if not hmac.compare_digest(fields.get("csrf", "").encode(), session[1].encode()):
                self.reply(403, "Invalid control token.")
                return
            if self.path == "/logout":
                self.server.sessions.pop(session[0], None)
                self.reply(303, location="/", cookie=f"{COOKIE}=; HttpOnly; SameSite=Strict; Path=/; Max-Age=0")
            elif self.path == "/announcement":
                self.announcement_action(fields, session)
            elif self.path == "/bot":
                self.bot_action(fields, session)
            elif self.path == "/relay" and self.server.relay_file:
                self.relay_action(fields, session)
            elif self.path == "/action":
                self.run_action(fields, session)
            else:
                self.reply(404, "Page unavailable.")
        except ValueError:
            self.reply(400, "Invalid request.")
        except (OSError, sqlite3.Error):
            self.reply(503, "The operation could not be confirmed. Refresh the dashboard before retrying.")

    def login(self, fields):
        if not hmac.compare_digest(fields.get("csrf", "").encode(), self.server.login_csrf.encode()):
            self.reply(403, "Invalid control token.")
            return
        actual = b"Basic " + base64.b64encode(("hubmaster:" + fields.get("password", "")).encode())
        if self.allow_login(actual):
            self.new_session()

    def allow_login(self, actual):
        now = time.monotonic()
        attempts = self.server.login_attempts
        attempts[:] = [stamp for stamp in attempts if now - stamp < 60]
        if len(attempts) >= 10:
            self.reply(429, "Sign-in limit reached. Wait one minute and try again.")
            return False
        if not hmac.compare_digest(actual, self.server.authorization):
            attempts.append(now)
            self.login_page("Sign-in failed.", 401)
            return False
        return True

    def launch(self):
        if not self.allow_login(self.headers.get("Authorization", "").encode()):
            return
        now = time.monotonic()
        self.server.tickets = {key: expiry for key, expiry in self.server.tickets.items() if expiry > now}
        if len(self.server.tickets) >= 12:
            del self.server.tickets[next(iter(self.server.tickets))]
        ticket = secrets.token_urlsafe(32)
        self.server.tickets[ticket] = now + 60
        self.reply(200, json.dumps({"ticket": ticket}), content_type="application/json")

    def claim(self, fields):
        ticket = fields.get("ticket", "")
        if not re.fullmatch(TOKEN, ticket) or self.server.tickets.pop(ticket, 0) <= time.monotonic():
            self.login_page("The launcher link expired or was used. Open Hub Master again.", 401)
            return
        self.new_session()

    def run_action(self, fields, session):
        operation, target = fields.get("op", ""), fields.get("target", "")
        if not form_target(operation, target):
            raise ValueError("Invalid action")
        token = fields.get("confirmation", "")
        confirmation = self.server.confirmations.get(token)
        if (not confirmation or confirmation[0] <= time.monotonic()
                or confirmation[1:] != (session[0], operation, target)):
            self.reply(409, "Open a fresh confirmation page to apply this action.")
            return
        del self.server.confirmations[token]
        if operation in REPORT_OPERATIONS:
            reports = read_state(self.server.database)[5]
            if not any(report["seq"] == int(target) for report in reports):
                raise ValueError("Report unavailable")
            journal(self.server.operator_db, operation, target)
            result = "Report review updated."
        else:
            command = f"{operation} {target}"
            if operation == "pause-link":
                minutes = fields.get("minutes") or "manual"
                pause_minutes(minutes)
                command += " " + minutes
            if operation == "board-role":
                role = fields.get("role", "")
                if role not in BOARD_ROLES:
                    raise ValueError("Invalid role")
                command += " " + role
            result = admin_call(self.server.socket_path, command)
            journal(self.server.operator_db, operation, target)
        return_link = "/network" if operation in {"pause-link", "resume-link"} else "/"
        self.page("Action result", f'<pre>{e(result)}</pre><p><a href="{return_link}">Back to controls</a></p>', session)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--socket", required=True)
    parser.add_argument("--database", required=True)
    parser.add_argument("--operator-db", required=True)
    parser.add_argument("--password-file", required=True)
    parser.add_argument("--port", type=int, default=8788)
    parser.add_argument("--relay-file", type=Path)
    parser.add_argument("--announcement-file", type=Path, default=DEFAULT_PATH)
    args = parser.parse_args()
    path = Path(args.password_file)
    info = path.stat()
    if info.st_uid != os.getuid() or stat.S_IMODE(info.st_mode) != 0o600:
        parser.error("The portal password file must be owned by the service account with mode 0600.")
    password = path.read_text().strip()
    if len(password) < 24:
        parser.error("The portal password must contain at least 24 characters.")
    relay_file = args.relay_file or Path(args.operator_db).with_name("irc-relay.json")
    with HTTPServer(("127.0.0.1", args.port), Dashboard) as server:
        configure(server, args.socket, args.database, args.operator_db, password,
                  relay_file if relay_file.is_file() else None, args.announcement_file)
        server.serve_forever()


if __name__ == "__main__":
    main()
