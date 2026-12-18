"""Loopback HTTP gateway for the Eternal Link enrollment pages."""
import argparse
import html
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import socket
from urllib.parse import parse_qs

from enrollment import PLATFORMS, SYSTEMS

ROOT = "/enroll/"
CSS = b"""
:root{color-scheme:dark;background:#080f10;color:#d9eee9;font:16px/1.55 system-ui}
body{max-width:40rem;margin:5vh auto;padding:0 1.2rem}
h1{font:700 clamp(1.8rem,5vw,2.4rem)/1.15 monospace}
a,h1{color:#62e8da}
label{display:block;margin:1rem 0}
input,select,button{display:block;font:inherit;margin-top:.25rem;padding:.55rem;
border:1px solid #497e78;border-radius:0;background:#0e1d1d;color:#e2f4f0}
input,select{box-sizing:border-box;width:100%}
button{background:#62e8da;color:#081716;font-weight:700;cursor:pointer}
pre{padding:1rem;border:1px solid #497e78;white-space:pre-wrap;overflow-wrap:anywhere}
"""
SCRIPT = b"""
const form = document.querySelector('form');
const code = new URLSearchParams(location.hash.slice(1)).get('code');
const button = form.querySelector('button');
if (code && /^[A-Za-z0-9_-]{43}$/.test(code)) {
  form.elements.code.value = code;
  history.replaceState(null, '', location.pathname);
  button.disabled = false;
} else {
  document.getElementById('status').textContent = 'Open the link from your enrollment email.';
}
"""


def options(values):
    return "".join(f"<option>{html.escape(value)}</option>" for value in values)


def enrollment_form():
    return f"""<p>Tell us where callers can find your BBS. We’ll email you a verification link.
    Once your email is confirmed, your board credentials are issued automatically.
    If you already have a board ID, contact the hub master for a replacement key.</p>
    <form method="post" action="{ROOT}">
    <label>Board name<input name="name" required maxlength="72"></label>
    <label>BBS platform<select name="platform">{options(PLATFORMS)}</select></label>
    <label>Operating system<select name="os">{options(SYSTEMS)}</select></label>
    <label>Public hostname<input name="host" required maxlength="253" placeholder="bbs.example.net"></label>
    <label>Public port<input name="port" type="number" min="1" max="65535" required></label>
    <label>Sysop email<input name="email" type="email" required maxlength="254" autocomplete="email"></label>
    <button>Request a link key</button></form>"""


def hub_call(path, data):
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as channel:
        channel.settimeout(14)
        channel.connect(path)
        channel.sendall(json.dumps(data).encode("ascii") + b"\n")
        with channel.makefile("rb") as response:
            return json.loads(response.readline(4096))


class EnrollmentPage(BaseHTTPRequestHandler):
    def setup(self):
        super().setup()
        self.connection.settimeout(6)

    def log_message(self, *_args):
        pass

    def reply(self, status, mime, body):
        self.send_response(status)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store, private")
        # Chromium sends a null Origin on form navigation from a no-referrer page.
        self.send_header("Referrer-Policy", "same-origin")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy", "default-src 'none'; style-src 'self'; script-src 'self'; "
                         "frame-ancestors 'none'; base-uri 'none'; form-action 'self'")
        self.end_headers()
        self.wfile.write(body)

    def page(self, status, title, body):
        content = f"""<!doctype html><html lang="en"><meta charset="utf-8">
        <meta name="viewport" content="width=device-width,initial-scale=1">
        <title>{title} · Eternal Link</title><link rel="stylesheet" href="{ROOT}style.css">
        <main><a href="https://eternalbbs.com/eternal-link/">Eternal Link setup guides</a>
        <h1>{title}</h1>{body}</main></html>"""
        self.reply(status, "text/html; charset=utf-8", content.encode("utf-8"))

    def do_GET(self):
        if self.path == ROOT:
            self.page(200, "Request a link key", enrollment_form())
        elif self.path == ROOT + "style.css":
            self.reply(200, "text/css", CSS)
        elif self.path == ROOT + "confirm.js":
            self.reply(200, "text/javascript", SCRIPT)
        elif self.path in {ROOT + "verify", ROOT + "retrieve"}:
            verify = self.path.endswith("/verify")
            title = "Verify your sysop email" if verify else "Retrieve your board key"
            details = ("Confirm your email to register your board and receive your key retrieval link." if verify else
                       "Have your private configuration ready. This link works once.")
            self.page(200, title, f"""<p id="status">{details}</p><form method="post" action="{self.path}">
                <input name="code" type="hidden"><button disabled>{title}</button></form>
                <noscript><p>Enable JavaScript to use the verification link.</p></noscript>
                <script defer src="{ROOT}confirm.js"></script>""")
        else:
            self.page(404, "Page unavailable", "")

    def do_POST(self):
        actions = {ROOT: "request", ROOT + "verify": "verify", ROOT + "retrieve": "retrieve"}
        action = actions.get(self.path)
        if not action:
            self.page(404, "Page unavailable", "")
            return
        if self.headers.get("Origin") != self.server.origin:
            self.page(403, "Open the original enrollment page",
                      f'<p><a href="{ROOT}">Return to the enrollment form</a> and submit it again. '
                      'If you opened a verification or retrieval link, reopen it from your email.</p>')
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if not 0 < length <= 2048 or self.headers.get_content_type() != "application/x-www-form-urlencoded":
                raise ValueError("Invalid form.")
            values = parse_qs(self.rfile.read(length).decode("utf-8"), max_num_fields=6,
                              keep_blank_values=True, strict_parsing=True)
            fields = {"name", "platform", "os", "host", "port", "email"} if action == "request" else {"code"}
            if values.keys() != fields or any(len(items) != 1 for items in values.values()):
                raise ValueError("Invalid form.")
        except (ValueError, OSError):
            self.page(400, "Check your input", "")
            return
        try:
            result = hub_call(self.server.socket_path, dict(action=action, **{k: v[0] for k, v in values.items()}))
        except (OSError, ValueError):
            result = {"temporary": True}
        if result.get("temporary"):
            details = ("<p>Reopen the verification link from your email and try again shortly.</p>"
                       if action == "verify" else "<p>Please try again later.</p>")
            self.page(503, "Enrollment is temporarily unavailable", details)
        elif result.get("error"):
            self.page(400, "Check your input", f"<p>{html.escape(result['error'])}</p>" + enrollment_form())
        elif not result.get("ok"):
            self.page(410, "This link is expired or already used", f'<p><a href="{ROOT}">Start a new request</a> '
                      'or contact the hub master for a replacement key. If you already confirmed your email, '
                      'check your inbox for the credential retrieval link.</p>')
        elif action == "request":
            self.page(200, "Check your email", "<p>Use the verification link to register your board automatically.</p>")
        elif action == "verify":
            self.page(200, "Email confirmed", "<p>Your board is registered. Check your email for your one-time credential retrieval link. It expires after 15 minutes.</p>")
        else:
            data = result["credentials"]
            lines = "\n".join(f"{label}  {data[field]}" for label, field in
                              (("Board ID", "board"), ("Board key", "key"), ("TLS hostname", "host"), ("Port", "port")))
            self.page(200, "Your Eternal Link credentials", "<p>Copy these into your private BBS configuration now. "
                      "This link has been used.</p><pre>" + html.escape(lines) + "</pre>")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--socket", required=True)
    parser.add_argument("--origin", required=True)
    parser.add_argument("--port", type=int, default=8789)
    args = parser.parse_args()
    with ThreadingHTTPServer(("127.0.0.1", args.port), EnrollmentPage) as server:
        server.socket_path = args.socket
        server.origin = args.origin
        server.serve_forever()


if __name__ == "__main__":
    main()
