"""Single-room Eternal Link IRC relay. Python 3.10+."""
import asyncio
import json
from pathlib import Path
import re
import ssl
import sys

ROOM = "irc"
CHANNEL = "#eternallink"
NICK = re.compile(r"[A-Za-z_\[\]\\`^{}|][A-Za-z0-9_\[\]\\`^{}|-]{0,29}")
ROOM_MESSAGE = re.compile(r"^<([^<>]+@[a-z0-9-]{1,20})> (.+)$")
RELAY_ALIAS = "EternalIRC"


def plain(value, limit=280):
    return re.sub(r"[^ -~]", "", value).strip()[:limit]


def from_irc(line, nick):
    line = line.strip()
    if line.startswith("@"):
        _, _, line = line.partition(" ")
    if not line.startswith(":"):
        return None
    prefix, sep, body = line[1:].partition(" ")
    sender = prefix.split("!", 1)[0]
    command, _, message = body.partition(" :")
    if not sep or command.lower() != "privmsg " + CHANNEL or not NICK.fullmatch(sender):
        return None
    if sender.lower() == nick.lower() or message.startswith("\x01"):
        return None
    text = plain(message)
    return f"[IRC {sender}] {text}" if text else None


def to_irc(line, board):
    match = ROOM_MESSAGE.fullmatch(line.rstrip("\r\n"))
    if not match or match[1].casefold() == f"{RELAY_ALIAS}@{board}".casefold():
        return None
    return f"PRIVMSG {CHANNEL} :[EL {plain(match[1], 48)}] {plain(match[2])}"


async def send(writer, line):
    writer.write((line + "\r\n").encode("ascii"))
    await asyncio.wait_for(writer.drain(), 5)


async def start_hub(config):
    reader, writer = await asyncio.open_connection("127.0.0.1", config.get("hub_port", 8765),
                                                    limit=2048)
    try:
        hello = dict(board=config["board"], token=config["token"], user="relay", alias=RELAY_ALIAS)
        await send(writer, json.dumps(hello))
        greeting = await asyncio.wait_for(reader.readline(), 5)
        if not greeting.startswith(b"ETERNAL LINK"):
            raise ConnectionError("Hub rejected the relay")
        await send(writer, "/join " + ROOM)
        while (line := await asyncio.wait_for(reader.readline(), 5)):
            if line.strip() == b"Room: #irc":
                return reader, writer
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


async def connect(config):
    nick = config.get("nick", "EternalLinkRelay")
    if not NICK.fullmatch(nick):
        raise ValueError("Invalid IRC relay nickname")
    server = config["irc_host"]
    context = ssl.create_default_context(cafile=config.get("irc_ca_file"))
    ir, iw = await asyncio.open_connection(server, config.get("irc_port", 6697),
                                           ssl=context, server_hostname=server, limit=2048)
    hw = None
    tasks = []
    try:
        await send(iw, "NICK " + nick)
        await send(iw, "USER eternallink 0 * :Eternal Link room relay")
        while (raw := await asyncio.wait_for(ir.readline(), 30)):
            line = raw.decode("utf-8", "replace").strip()
            if line.startswith("PING "):
                await send(iw, "PONG " + plain(line[5:], 200))
            elif re.match(r"^:\S+ 001 ", line):
                await send(iw, "JOIN " + CHANNEL)
            elif re.match(rf"^:\S+ 366 \S+ {re.escape(CHANNEL)} ", line, re.I):
                break
            elif re.match(r"^:\S+ (433|403|471|473|474|475|477) ", line):
                raise ConnectionError("IRC rejected the relay nickname or channel join")
        else:
            raise ConnectionError("IRC closed before the channel join completed")
        hr, hw = await start_hub(config)
        await status(config, "up")

        async def forward_irc():
            while (raw := await ir.readline()):
                line = raw.decode("utf-8", "replace").strip()
                if line.startswith("PING "):
                    await send(iw, "PONG " + plain(line[5:], 200))
                    continue
                if re.match(rf"^:\S+ KICK {re.escape(CHANNEL)} {re.escape(nick)}(?: |$)", line, re.I):
                    raise ConnectionError("IRC removed the relay from the channel")
                message = from_irc(line, nick)
                if message:
                    await send(hw, message)

        async def forward_hub():
            while (raw := await hr.readline()):
                message = to_irc(raw.decode("ascii", "replace"), config["board"])
                if message:
                    await send(iw, message)
                    await asyncio.sleep(0.35)

        tasks = [asyncio.create_task(forward_irc()), asyncio.create_task(forward_hub())]
        done, _ = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
        for task in done:
            task.result()
    finally:
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        if hw:
            hw.close()
        iw.close()


async def run(config):
    delay = 2
    while True:
        started = asyncio.get_running_loop().time()
        try:
            await connect(config)
        except (OSError, TimeoutError, ValueError) as exc:
            print(f"Relay disconnected: {type(exc).__name__}", file=sys.stderr, flush=True)
        await status(config, "down")
        if asyncio.get_running_loop().time() - started > 60:
            delay = 2
        await asyncio.sleep(delay)
        delay = min(delay * 2, 60)


if __name__ == "__main__":
    asyncio.run(run(json.loads(Path(sys.argv[1]).read_text())))
