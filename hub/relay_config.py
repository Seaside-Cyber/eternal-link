"""Validated, credential-free IRC settings shared by the relay, hub, and portal."""
from dataclasses import asdict, dataclass
import json
import os
from pathlib import Path
import re
import tempfile

SOURCE_ROOMS = ("lobby", "retro", "ansi", "doors", "majormud", "help", "off-topic", "irc")
MAX_ROUTES = 6
LABEL = r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?"
HOST = re.compile(rf"{LABEL}(?:\.{LABEL})+", re.ASCII)
CHANNEL = re.compile(r"#[a-z0-9_\-]{1,49}", re.I | re.ASCII)
NICK = re.compile(r"[A-Za-z_][A-Za-z0-9_\-]{0,29}", re.ASCII)


@dataclass(frozen=True)
class Route:
    room: str
    host: str
    port: int
    channel: str
    nick: str

    @classmethod
    def parse(cls, room, host, port, channel, nick):
        if not all(isinstance(value, str) for value in (room, host, channel, nick)):
            raise ValueError("Invalid IRC route.")
        room = room.lower().removeprefix("#")
        host = host.lower().rstrip(".")
        if room not in SOURCE_ROOMS:
            raise ValueError("Choose a built-in public Eternal Link room.")
        if len(host) > 253 or not HOST.fullmatch(host) or host.rsplit(".", 1)[-1].isdigit():
            raise ValueError("Use the IRC server's TLS hostname.")
        if type(port) is not int or not 1 <= port <= 65535:
            raise ValueError("Enter a TLS port from 1 through 65535.")
        if not CHANNEL.fullmatch(channel):
            raise ValueError("Use a public IRC channel such as #eternallink.")
        if not NICK.fullmatch(nick):
            raise ValueError("Choose an IRC nickname of up to 30 letters, digits, hyphens, or underscores.")
        return cls(room, host, port, channel.lower(), nick)

    @property
    def account(self):
        return "relay" if self.room == "irc" else "relay-" + self.room


def validate(enabled, routes):
    if type(enabled) is not bool or not isinstance(routes, list) or len(routes) > MAX_ROUTES:
        raise ValueError("Use up to six IRC mappings.")
    if enabled and not routes:
        raise ValueError("Add a route before enabling EternalIRC.")
    rooms = set()
    channels = set()
    nicknames = set()
    for route in routes:
        channel = route.host, route.port, route.channel
        nickname = route.host, route.port, route.nick.lower()
        if route.room in rooms or channel in channels or nickname in nicknames:
            raise ValueError("Use each source room once and a distinct channel and nickname per IRC server and port.")
        rooms.add(route.room)
        channels.add(channel)
        nicknames.add(nickname)
    return enabled, routes


def read(path):
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    entries = data.get("routes") if isinstance(data, dict) else None
    if not isinstance(entries, list) or len(entries) > MAX_ROUTES:
        raise ValueError("Invalid stored IRC mappings.")
    return validate(data["enabled"], [Route.parse(**route) for route in entries])


def save(path, enabled, routes):
    validate(enabled, routes)
    path = Path(path)
    fd, name = tempfile.mkstemp(dir=path.parent, prefix=".irc-relay-", suffix=".next")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            json.dump({"enabled": enabled, "routes": [asdict(route) for route in routes]}, stream, indent=2)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(name, path)
    finally:
        Path(name).unlink(missing_ok=True)
