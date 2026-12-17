"""POSIX terminal door for Eternal Link."""
import argparse
import json
import os
from pathlib import Path
import socket
import select
import time
import ssl
import sys
import termios
import threading

from screen import Screen
from client_version import VERSION, BUILD
from board_setup import configure

from message_style import HELP as STYLE_HELP, RESET, style


LOBBY_ART = (
    b'\x1b[2J\x1b[H\x1b[0;36m  +----------------------------------------------------------------------+\r\n'
    b'  |\x1b[1;36m ##### ##### ##### ####  #   #  ###  #       #     ##### #   # #   #  \x1b[0;36m|\r\n'
    b'  |\x1b[1;36m #       #   #     #   # ##  # #   # #       #       #   ##  # #  #   \x1b[0;36m|\r\n'
    b'  |\x1b[1;37m ####    #   ####  ####  # # # ##### #       #       #   # # # ###    \x1b[0;36m|\r\n'
    b'  |\x1b[0;36m #       #   #     # #   #  ## #   # #       #       #   #  ## #  #   \x1b[0;36m|\r\n'
    b'  |\x1b[0;34m #####   #   ##### #  ## #   # #   # #####   ##### ##### #   # #   #  \x1b[0;36m|\r\n'
    b'  |\x1b[1;33m                       N E T W O R K   C H A T                        \x1b[0;36m|\r\n'
    b'  +----------------------------------------------------------------------+\r\n'
    b'\x1b[1;33m  LOBBY\x1b[0;37m       /rooms   /mentions   /profile   /style   /help\x1b[0m\r\n'
    b'\x1b[0;36m  CONNECTED\x1b[0;37m   Type a message. Press Enter on an empty line for the roster.\x1b[0m\r\n'
)


def input_lines(terminal, get_screen=lambda: None):
    fallback=bytearray();previous=None;escape=bytearray()
    while True:
        screen=get_screen()
        if screen and (escape or screen.view=='Settings'):
            if not select.select([0],[],[],.15)[0]:
                if escape:
                    if bytes(escape)==b"\x1b":screen.escape_menu()
                    escape.clear()
                screen.tick();continue
        chunk=os.read(0,256)
        if not chunk:return
        for char in chunk:
            screen=get_screen()
            if screen and (escape or char==27):
                escape.append(char);sequence=bytes(escape)
                if sequence==b"\x1b[Z":screen.cycle(True);escape.clear()
                elif sequence in (b"\x1b[A",b"\x1b[B",b"\x1b[C",b"\x1b[D",b"\x1b[F",b"\x1b[4~",b"\x1b[5~",b"\x1b[6~"):
                    screen.navigate(sequence);escape.clear()
                elif sequence not in (b"\x1b",b"\x1b[",b"\x1b[4",b"\x1b[5",b"\x1b[6"):escape.clear()
                continue
            if screen:
                value=screen.key_input(char,previous);previous=char
                if value is not None:yield value
                continue
            line=screen.typed if screen else fallback
            if char in (10,13):
                if char!=10 or previous!=13:
                    value=bytes(line);line.clear()
                    if screen:screen.input(b'')
                    elif terminal:os.write(1,b'\n')
                    yield value
            elif char==21:
                line.clear()
                if screen:screen.draw()
            elif char in (8,127) and line:
                line.pop()
                if screen:screen.draw()
                elif terminal:os.write(1,b'\b \b')
            elif 32<=char<=126 and len(line)<300:
                line.append(char)
                if screen:screen.draw()
                elif terminal:os.write(1,bytes([char]))
            previous=char


def display(message, ansi, encoding='cp437'):
    line = message.rstrip(b"\r\n")
    formatted = line.startswith((b"ROOM NOTICE | ", b"<", b"[PM ", b"    ", b"* ", b"Public bio (user):", b"Public status (user):", b"Public AFK note (user):"))
    if line.startswith(b"[ROOM #"):
        label, separator, rest = line.partition(b"] ")
        if separator:
            return (b"\x1b[1;33m" + label + b"]" + RESET if ansi else label + b"]") + b" " + display(rest,ansi,encoding)
    if not ansi:
        return style(line, False, encoding) if formatted else line
    if line.startswith((b"ROOM CANVAS |", b"CATCH-UP |", b"ROOM ACTIONS |", b"PROFILE |", b"USER DIRECTORY |", b"ONLINE |", b"Verified roles", b"  Verified:")):
        return b"\x1b[1;36m" + line + RESET
    if line.startswith((b"Ghost mode", b"Activity status:")):
        return b"\x1b[1;35m" + line + RESET
    if line.startswith(b"|") and line.endswith(b"|"):
        return b"\x1b[0;36m" + line + RESET
    if line.startswith(b"ETERNAL LINK"):
        return LOBBY_ART
    if line.startswith(b"TYPE | "):
        _, room, hint = line.split(b" | ", 2)
        return b"\x1b[1;33m" + room + b" > " + RESET + b"\x1b[0;37m" + hint + RESET
    if line.startswith(b"ROOM ROSTER | "):
        _, title = line.split(b" | ", 1)
        return b"\x1b[1;36m  ROOM ROSTER  /  " + title + RESET
    if line.startswith(b"[MENTION]"):
        color = b"1;33"
    elif line.startswith(b"[PM"):
        color = b"1;35"
    elif line.startswith((b"MENTIONS |", b"PROFILE |", b"USER DIRECTORY |", b"ONLINE |", b"Verified roles", b"  Verified:")):
        color = b"1;36"
    elif line.startswith((b"* ", b"Room:")):
        color = b"1;36"
    elif line.startswith(b"<") and b">" in line:
        sender, rest = line.split(b">", 1)
        return b"\x1b[1;32m" + sender + b">\x1b[0m" + style(rest, True, encoding) + RESET
    else:
        color = b"0;37"
    if formatted:
        line = style(line, True, encoding)
    return b"\x1b[" + color + b"m" + line + RESET


def door_screen_rows(fields):
    """Read the usable screen length from line 21 of DOOR.SYS."""
    if fields and len(fields) > 20:
        try:
            rows = int(fields[20])
        except ValueError:
            return 25
        if rows > 0:
            return min(rows, 25)
    return 25


def chat(sock, ansi=False, encoding='cp437', split=True, rows=25):
    fullscreen = ansi and rows >= 24
    screen = None
    if fullscreen:
        screen = Screen(lambda data: os.write(1, data), lambda line: display(line, True, encoding),
                        lambda: encoding, rows=rows)
    if screen:screen.send=lambda line: sock.sendall(line.encode()+b"\n")
    saved_screen = screen
    if screen and not split:screen.silent=True;screen=None
    repaint=threading.Event();paint_stop=threading.Event()
    if screen:screen.schedule=repaint.set
    def paint_loop():
        try:
            while not paint_stop.is_set():
                if not repaint.wait(.1):continue
                if paint_stop.wait(.075):return
                repaint.clear();model=screen
                if model:
                    with model.lock:
                        if not model.silent and not paint_stop.is_set():model._draw()
        except OSError:
            paint_stop.set()
    painter=threading.Thread(target=paint_loop,daemon=True);painter.start()
    terminal = os.isatty(0)
    original = termios.tcgetattr(0) if terminal else None
    if terminal:
        settings = termios.tcgetattr(0)
        settings[3] &= ~(termios.ICANON | termios.ECHO)
        termios.tcsetattr(0, termios.TCSANOW, settings)

    def scroll_view():
        if not saved_screen:return
        ending=b"\r\n"
        with saved_screen.lock:
            model=saved_screen;lines=[]
            if model.view=='PMs':
                lines=[b'PRIVATE MESSAGES / session only | N New message | B Back to '+model.pm_return.encode()]
                lines += [f'{n} {data["name"]} unread {model.unread.get("pm:"+key,0)}'.encode() for n,(key,data) in enumerate(list(model.conversations.items())[:10],1)]
                lines+=model.transcript(78,'PMs')[-4:]
            elif model.view=='PMNew':
                lines=[b'Find an online caller by handle or board/account ID.']
                lines += [f'{n} {data["name"]} ({data["id"]})'.encode() for n,data in enumerate(model.pm_choices,1)]
            elif model.view.startswith('pm:'):lines=[b'PRIVATE / Esc: PM list | /back: '+model.pm_return.encode()]+model.transcript(78)[-10:]
            output=ending+ending.join(lines)+(ending if lines else b'')+model.prompt().encode()+bytes(model.typed)
        os.write(1,output)

    def send():
        nonlocal encoding, screen, saved_screen
        try:
            for line in input_lines(terminal, lambda: screen):
                if screen:
                    line=screen.command(line)
                    if line is None:continue
                elif saved_screen:
                    line=saved_screen.fallback_command(line)
                    if line is None:
                        scroll_view();continue
                if line.startswith(b"/windows") or line.startswith(b"/window "):
                    if screen:
                        if line.startswith(b"/window "):
                            screen.windows(True,line.split(b" ",1)[1].decode("ascii"))
                        else:
                            screen.windows(not line.endswith(b"off"))
                    else:
                        os.write(1,b"Use /layout split for ANSI chat windows.\r\n")
                    continue
                if line in {b"/layout scroll", b"/layout split"}:
                    if line == b"/layout split" and ansi and not fullscreen:
                        os.write(1, b"Full-screen chat needs 24 usable rows. Staying in scrolling chat.\r\n")
                        continue
                    if screen:
                        saved_screen=screen
                        with screen.lock:
                            screen.silent=True;screen.close()
                    screen = saved_screen if fullscreen and line.endswith(b"split") else None
                    if screen:
                        screen.silent=False;screen.roster_visible=False;screen.schedule=repaint.set;screen.send=lambda line: sock.sendall(line.encode()+b"\n");screen.draw()
                    elif saved_screen:
                        saved_screen.silent=True
                        scroll_view()
                    sock.sendall(b"/settings\n")
                    continue
                if line in {b"/style", b"/style utf8", b"/style cp437"}:
                    if line != b"/style":
                        encoding = line.split()[1].decode("ascii")
                    newline = b"\n" if terminal else b"\r\n"
                    if screen:
                        for hint in (*STYLE_HELP, b"Symbols: " + encoding.encode("ascii")):
                            screen.feed(hint)
                    else:
                        os.write(1, newline.join((*STYLE_HELP, b"Symbols: " + encoding.encode("ascii"))) + newline)
                    continue
                sock.sendall(line + b"\n")
                if line == b"/quit":
                    return
            sock.sendall(b"/quit\n")
        except OSError:
            sock.shutdown(socket.SHUT_RDWR)

    try:
        threading.Thread(target=send, daemon=True).start()
        with sock.makefile("rb") as incoming:
            for message in incoming:
                if message.startswith((b"Board authentication failed.",b"Already online or hub full.",b"Web sign-in failed.")):
                    os.write(1,b"\x1b[0m\r\nEternal Link: "+message.rstrip()+b"\r\n")
                    raise ValueError(message.decode("ascii").strip())
                ending = b"\n" if terminal else b"\r\n"
                if not screen and saved_screen:saved_screen.feed(message)
                if screen:
                    screen.feed(message)
                elif message.startswith(b"UI | "):
                    event=json.loads(message[5:])
                    if event.get('type')=='menu':
                        output=[event['title']+' | page '+str(event.get('page',1))+'/'+str(event.get('pages',1)),*event['lines'],*[choice['key']+' '+choice['label']+' | '+choice['command'] for choice in event.get('choices',[])],'/back: return to chat | /help PAGE for more']
                        os.write(1,ending.join(display(line.encode(),ansi,encoding) for line in output)+ending)
                    elif event.get('type') in {'pm_open','pm_candidates'}:
                        scroll_view()
                    elif event.get('type')=='pm':
                        active=saved_screen and saved_screen.view=='pm:'+event['peer']
                        label='from' if event['direction']=='in' else 'to'
                        if active:os.write(1,display(f"[PM {label} {event['name']}] {event['text']}".encode(),ansi,encoding)+ending)
                        elif event['direction']=='in':os.write(1,display(f"[PM] New private message from {event['name']}. /pms to read.".encode(),ansi,encoding)+ending)
                    continue
                else:
                    if saved_screen and saved_screen.view!='PMs' and message.startswith((b'[PM from ',b'[PM to ')):
                        os.write(1,b'[PM] Private message waiting. /pms to read.'+ending);continue
                    os.write(1, display(message, ansi, encoding) + ending)
    finally:
        paint_stop.set();repaint.set();painter.join(timeout=1)
        if screen:
            screen.close()
        if terminal:
            termios.tcsetattr(0, termios.TCSANOW, original)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", required=True)
    identity = parser.add_mutually_exclusive_group(required=True)
    identity.add_argument("--door-sys")
    identity.add_argument("--user")
    parser.add_argument("--alias")
    parser.add_argument("--setup",action="store_true",help="Local operator: enter a hub-issued board key")
    parser.add_argument("--plain", action="store_true")
    parser.add_argument("--scroll", action="store_true", help="Use scrolling ANSI output")
    args = parser.parse_args()
    settings = json.loads(Path(args.config).read_text())
    ansi = settings.get("ansi", os.isatty(1) and os.environ.get("TERM") != "dumb")
    fields=None
    if args.door_sys:
        fields = Path(args.door_sys).read_bytes().decode("cp437").splitlines()
        uid = fields[25].strip()
        alias = fields[9].strip()
        ansi = fields[19].strip().upper() == "GR"
    else:
        uid, alias = args.user, args.alias or args.user
    settings=configure(args.config,settings,fields,args.setup)
    host = settings["host"]
    use_tls = settings.get("tls", True)
    if not use_tls and host != "127.0.0.1":
        raise ValueError("Remote hubs require TLS.")
    login = {"board": settings["board"], "token": settings["token"], "user": uid, "alias": alias, "terminal_ui": True, "caller_menus": True, "scan_ui": True, "lounge_ui": True, "entry_ui": True, "client_type": "Traditional door", "client_version": VERSION, "client_build": BUILD}
    with socket.create_connection((host, settings.get("port", 8765)), timeout=8) as raw:
        if use_tls:
            context = ssl.create_default_context(cafile=settings.get("ca_file"))
            connection = context.wrap_socket(raw, server_hostname=host)
        else:
            connection = raw
        with connection:
            connection.sendall(json.dumps(login).encode("ascii") + b"\n")
            connection.settimeout(None)
            chat(connection, ansi and not args.plain, settings.get("symbol_encoding", "cp437"),
                 not args.scroll and settings.get("layout", "split") == "split",
                 rows=door_screen_rows(fields))


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, IndexError) as error:
        print(f"Eternal Link unavailable: {error}", file=sys.stderr)
        sys.exit(1)
