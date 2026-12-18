"""Local Eternal Link operator console."""
import argparse
import socket


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--socket", required=True)
    parser.add_argument("command", choices=("stats", "who", "kick", "mute", "unmute", "mod", "unmod", "mods", "roles", "board-role", "web-invite", "board-keys", "board-add", "board-rotate", "board-revoke", "reports", "audit", "enrollment-queue", "enrollment-approve", "enrollment-reject", "enrollment-rotate", "bot", "bot-master"))
    parser.add_argument("caller", nargs="?")
    parser.add_argument("role", nargs="?", choices=("sysop", "staff", "none"))
    args = parser.parse_args()
    if (args.command == "board-role") != bool(args.role):
        parser.error("board-role requires ID and sysop|staff|none.")
    if (args.command in {"kick", "mute", "unmute", "mod", "unmod", "board-role", "web-invite", "board-add", "board-rotate", "board-revoke", "audit", "enrollment-approve", "enrollment-reject", "enrollment-rotate", "bot", "bot-master"}) != bool(args.caller):
        parser.error("This command requires one target, such as a caller, board or enrollment request ID.")
    command = " ".join(filter(None, (args.command, args.caller, args.role)))
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as connection:
        connection.settimeout(12)
        connection.connect(args.socket)
        connection.sendall(command.encode("ascii") + b"\n")
        with connection.makefile("r", encoding="ascii") as response:
            print(response.read(), end="")


if __name__ == "__main__":
    main()
