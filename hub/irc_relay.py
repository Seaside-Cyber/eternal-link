"""Eternal Link IRC relay. Python 3.10+."""
import asyncio
import ipaddress
import json
from pathlib import Path
import re
import socket
import ssl
import sys

from relay_config import Route, read

ROOM = "irc"
CHANNEL = "#eternallink"
NICK = re.compile(r"[A-Za-z_\[\]\\`^{}|][A-Za-z0-9_\[\]\\`^{}|-]{0,29}")
ROOM_MESSAGE = re.compile(r"^<([^<>]+@[a-z0-9-]{1,20})> (.+)$")
RELAY_ALIAS = "EternalIRC"
ACTIVE = set()


def plain(value, limit=280):
    return re.sub(r"[^ -~]", "", value).strip()[:limit]


def from_irc(line, nick, channel=CHANNEL):
    line = line.strip()
    if line.startswith("@"):
        _, _, line = line.partition(" ")
    if not line.startswith(":"):
        return None
    prefix, sep, body = line[1:].partition(" ")
    sender = prefix.split("!", 1)[0]
    command, _, message = body.partition(" :")
    if not sep or command.lower() != "privmsg " + channel.lower() or not NICK.fullmatch(sender):
        return None
    if sender.lower() == nick.lower() or message.startswith(("\x01", "[EL ")):
        return None
    text = plain(message)
    return f"[IRC {sender}] {text}" if text else None


def to_irc(line, board, channel=CHANNEL):
    match = ROOM_MESSAGE.fullmatch(line.rstrip("\r\n"))
    if not match or match[1].casefold() == f"{RELAY_ALIAS}@{board}".casefold():
        return None
    return f"PRIVMSG {channel} :[EL {plain(match[1], 48)}] {plain(match[2])}"


async def send(writer, line):
    writer.write((line + "\r\n").encode("ascii"))
    await asyncio.wait_for(writer.drain(), 5)


async def start_hub(config, route):
    reader, writer = await asyncio.open_connection("127.0.0.1", config.get("hub_port", 8765),
                                                    limit=2048)
    try:
        hello = dict(board=config["board"], token=config["token"], user=route.account, alias=RELAY_ALIAS)
        await send(writer, json.dumps(hello))
        greeting = await asyncio.wait_for(reader.readline(), 5)
        if not greeting.startswith(b"ETERNAL LINK"):
            raise ConnectionError("Hub rejected the relay")
        await send(writer, "/join " + route.room)
        while (line := await asyncio.wait_for(reader.readline(), 5)):
            if line.strip() == f"Room: #{route.room}".encode("ascii"):
                return reader, writer
            if line.strip() in {b"That room is unavailable.", b"Room limit reached (8). Use /part ROOM first."}:
                break
        raise ConnectionError("Hub closed while joining the IRC room")
    except BaseException:
        writer.close()
        raise


async def status(config, state):
    path = config.get("admin_socket")
    if not path:
        return
    try:
        reader, writer = await asyncio.wait_for(asyncio.open_unix_connection(path), 2)
        try:
            await send(writer, "relay-status " + state)
            await asyncio.wait_for(reader.readline(), 2)
        finally:
            writer.close()
    except (OSError, TimeoutError):
        pass


def legacy_route(config):
    return Route(ROOM, config["irc_host"], config.get("irc_port", 6697), CHANNEL,
                 config.get("nick", "EternalLinkRelay"))


async def irc_connection(config, route):
    context = ssl.create_default_context(cafile=config.get("irc_ca_file"))
    legacy = legacy_route(config)
    target = route.host
    if (route.host, route.port) != (legacy.host, legacy.port):
        addresses = await asyncio.get_running_loop().getaddrinfo(
            route.host, route.port, type=socket.SOCK_STREAM)
        target = next((item[4][0] for item in addresses
                       if ipaddress.ip_address(item[4][0]).is_global), "")
        if not target:
            raise ValueError("New relay destinations must resolve to a public address")
    return await asyncio.wait_for(asyncio.open_connection(
        target, route.port, ssl=context, server_hostname=route.host, limit=2048), 15)


def allowed(config, route):
    path = config.get("managed_file")
    if not path:
        return route == legacy_route(config)
    try:
        enabled, routes = read(path)
        return enabled and route in routes
    except (OSError, ValueError, KeyError, TypeError):
        return False


async def connect(config, route):
    nick, channel = route.nick, route.channel
    if not NICK.fullmatch(nick):
        raise ValueError("Invalid IRC relay nickname")
    ir, iw = await irc_connection(config, route)
    hw = None
    tasks = []
    try:
        if not allowed(config, route):
            return
        await send(iw, "NICK " + nick)
        await send(iw, "USER eternallink 0 * :Eternal Link room relay")
        while (raw := await asyncio.wait_for(ir.readline(), 30)):
            line = raw.decode("utf-8", "replace").strip()
            if line.startswith("PING "):
                await send(iw, "PONG " + plain(line[5:], 200))
            elif re.match(r"^:\S+ 001 ", line):
                await send(iw, "JOIN " + channel)
            elif re.match(rf"^:\S+ 366 \S+ {re.escape(channel)} ", line, re.I):
                break
            elif re.match(r"^:\S+ (433|403|471|473|474|475|477) ", line):
                raise ConnectionError("IRC rejected the relay nickname or channel join")
        else:
            raise ConnectionError("IRC closed before the channel join completed")
        if not allowed(config, route):
            return
        hr, hw = await start_hub(config, route)
        ACTIVE.add(route)
        print(f"Relay connected: #{route.room} <-> {route.host}:{route.port} {channel}", flush=True)

        async def forward_irc():
            while (raw := await ir.readline()):
                line = raw.decode("utf-8", "replace").strip()
                if line.startswith("PING "):
                    await send(iw, "PONG " + plain(line[5:], 200))
                    continue
                if re.match(rf"^:\S+ KICK {re.escape(channel)} {re.escape(nick)}(?: |$)", line, re.I):
                    raise ConnectionError("IRC removed the relay from the channel")
                message = from_irc(line, nick, channel)
                if message and allowed(config, route):
                    await send(hw, message)

        async def forward_hub():
            while (raw := await hr.readline()):
                message = to_irc(raw.decode("ascii", "replace"), config["board"], channel)
                if message and allowed(config, route):
                    await send(iw, message)
                    await asyncio.sleep(0.35)

        tasks = [asyncio.create_task(forward_irc()), asyncio.create_task(forward_hub())]
        done, _ = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
        for task in done:
            task.result()
    finally:
        ACTIVE.discard(route)
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        if hw:
            hw.close()
        iw.close()


async def retry(config, route):
    delay = 2
    while True:
        started = asyncio.get_running_loop().time()
        try:
            await connect(config, route)
        except (OSError, TimeoutError, ValueError) as exc:
            print(f"Relay disconnected: #{route.room} ({type(exc).__name__})", file=sys.stderr, flush=True)
        if asyncio.get_running_loop().time() - started > 60:
            delay = 2
        await asyncio.sleep(delay)
        delay = min(delay * 2, 60)


async def run(config):
    jobs = {}
    relay_up = None
    # Clear stale hub status before reconnecting.
    await status(config, "down")
    try:
        while True:
            try:
                path = config.get("managed_file")
                enabled, routes = read(path) if path else (True, [legacy_route(config)])
            except (OSError, ValueError, KeyError, TypeError):
                enabled, routes = False, []
            desired = set(routes) if enabled else set()
            obsolete = [jobs.pop(route) for route in list(jobs) if route not in desired]
            for job in obsolete:
                job.cancel()
            if obsolete:
                await asyncio.gather(*obsolete, return_exceptions=True)
            for route in desired - jobs.keys():
                jobs[route] = asyncio.create_task(retry(config, route))
            # The existing hub status describes its primary legacy IRC room.
            new_state = any(route.room == "irc" and route in ACTIVE for route in jobs)
            if new_state != relay_up:
                await status(config, "up" if new_state else "down")
                relay_up = new_state
            await asyncio.sleep(1)
    finally:
        for job in jobs.values():
            job.cancel()
        await asyncio.gather(*jobs.values(), return_exceptions=True)


if __name__ == "__main__":
    asyncio.run(run(json.loads(Path(sys.argv[1]).read_text())))
