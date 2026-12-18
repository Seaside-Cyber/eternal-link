"""Data and markup for the private Eternal Link operator portal."""

from collections import Counter
from contextlib import closing
from datetime import datetime, timedelta, timezone
from html import escape
from pathlib import Path
import sqlite3
from urllib.parse import urlencode

ACTIONS = {
    "enrollment-approve": ("Issue pending key", "Email a one-time retrieval link to the verified sysop."),
    "enrollment-reject": ("Reject request", "Close this outstanding registration."),
    "enrollment-rotate": ("Email replacement key", "Invalidate the current key and disconnect this board’s callers."),
    "board-add": ("Create manual key", "Register a board and reveal its new key once."),
    "board-rotate": ("Replace manual key", "Invalidate the current key, disconnect this board’s callers, and reveal the replacement once."),
    "board-revoke": ("Revoke board access", "Disconnect this board’s callers and block new connections."),
    "board-role": ("Set board role", "Update this caller’s verified board role."),
    "mod": ("Grant network staff", "Grant this caller moderation authority throughout the network."),
    "unmod": ("Remove network staff", "Remove this caller’s network moderation authority."),
    "mute": ("Mute caller", "Prevent this caller from posting until unmuted or the hub restarts."),
    "unmute": ("Unmute caller", "Restore this caller’s ability to post."),
    "kick": ("Disconnect caller", "End this caller’s current Eternal Link session."),
    "pause-link": ("Pause link", "End active chat sessions for this target and block new ones for the chosen period."),
    "resume-link": ("Resume link", "Remove this pause and let callers reconnect. Other pauses and revoked keys still apply."),
    "report-review": ("Mark reviewed", "Record that this report has been reviewed."),
    "report-reopen": ("Reopen report", "Return this report to the review queue."),
}
BOARD_OPERATIONS = {"enrollment-rotate", "board-add", "board-rotate", "board-revoke"}
REQUEST_OPERATIONS = {"enrollment-approve", "enrollment-reject"}
REPORT_OPERATIONS = {"report-review", "report-reopen"}
BOARD_ROLES = ("sysop", "staff", "none")


def read_state(path):
    today = datetime.now(timezone.utc).date()
    first = (today - timedelta(days=6)).isoformat()
    uri = Path(path).resolve().as_uri() + "?mode=ro"
    with closing(sqlite3.connect(uri, uri=True, timeout=2)) as db:
        db.row_factory = sqlite3.Row
        db.execute("BEGIN")
        boards = db.execute("""
            SELECT k.board, k.enabled, t.sessions, t.messages, t.actions, o.last_entry, o.last_event,
                   e.name, e.platform, e.os, e.host, e.port, e.email, e.claim_until,
                   CASE WHEN e.id IS NULL THEN NULL ELSE e.claim IS NULL END AS claim_used
            FROM board_key k
            LEFT JOIN totals t USING(board)
            LEFT JOIN board_observation o USING(board)
            LEFT JOIN enrollment e USING(board)
            ORDER BY k.enabled DESC, k.board
        """).fetchall()
        requests = db.execute("""
            SELECT id, name, platform, os, host, port, email, created, verify_until, verified, board, rejected
            FROM enrollment
            ORDER BY (verified IS NOT NULL AND board IS NULL AND rejected IS NULL) DESC, created DESC
            LIMIT 100
        """).fetchall()
        series = {r["day"]: r for r in db.execute("""
            SELECT day, sum(sessions) sessions, sum(messages) messages, sum(actions) actions
            FROM day_totals WHERE day >= ? GROUP BY day
        """, (first,))}
        unique = db.execute("SELECT count(*) FROM day_caller WHERE day = ?", (today.isoformat(),)).fetchone()[0]
        reports = db.execute("""
            SELECT seq, caller, target, reason, created FROM harassment_report ORDER BY seq DESC LIMIT 100
        """).fetchall()
        roles = db.execute("""
            WITH accounts AS (SELECT caller AS id FROM board_role UNION SELECT id FROM moderator)
            SELECT a.id, b.role, m.id IS NOT NULL AS network_staff
            FROM accounts a LEFT JOIN board_role b ON a.id=b.caller LEFT JOIN moderator m USING(id)
            ORDER BY a.id
        """).fetchall()
        rooms = db.execute("""
            SELECT p.room, p.owner, p.moderated, n.topic
            FROM room_policy p LEFT JOIN room_note n USING(room)
            WHERE p.access='public' ORDER BY p.room
        """).fetchall()
        private_rooms = db.execute("SELECT count(*) FROM room_policy WHERE access='invite'").fetchone()[0]
    days = [(today - timedelta(days=offset)).isoformat() for offset in range(6, -1, -1)]
    return boards, requests, days, series, unique, reports, roles, rooms, private_rooms


def tables(path):
    with closing(sqlite3.connect(path, timeout=2)) as db, db:
        db.executescript("""
            CREATE TABLE IF NOT EXISTS operation (
                id INTEGER PRIMARY KEY, at INTEGER NOT NULL DEFAULT (unixepoch()),
                action TEXT NOT NULL, target TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS report_review (id INTEGER PRIMARY KEY);
        """)


def journal(path, action=None, target=None):
    with closing(sqlite3.connect(path, timeout=2)) as db, db:
        if action:
            db.execute("INSERT INTO operation(action, target) VALUES (?, ?)", (action, target))
            if action == "report-review":
                db.execute("INSERT OR IGNORE INTO report_review VALUES (?)", (int(target),))
            elif action == "report-reopen":
                db.execute("DELETE FROM report_review WHERE id=?", (int(target),))
        return (
            db.execute("SELECT at, action, target FROM operation ORDER BY id DESC LIMIT 40").fetchall(),
            {row[0] for row in db.execute("SELECT id FROM report_review")},
        )


def e(value):
    return escape(str(value)) if value is not None else "—"


def utc(value):
    if not value:
        return "—"
    if isinstance(value, int):
        return datetime.fromtimestamp(value, timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    return e(value) + " UTC"


def action(operation, target, text=None):
    query = urlencode({"op": operation, "target": target})
    label = text or ACTIONS[operation][0]
    return f'<a class="action" href="/action?{e(query)}">{e(label)}</a>'


def table(columns, rows, empty):
    if not rows:
        return f'<p class="empty">{e(empty)}</p>'
    headings = "".join(f'<th scope="col">{e(column)}</th>' for column in columns)
    body = "".join("<tr>" + "".join(f"<td>{cell}</td>" for cell in row) + "</tr>" for row in rows)
    return f'<div class="table-wrap" tabindex="0"><table><thead><tr>{headings}</tr></thead><tbody>{body}</tbody></table></div>'


def status(label, level="neutral"):
    return f'<span class="status {level}">{e(label)}</span>'


def section(anchor, title, contents):
    return f'<section id="{anchor}"><h2>{e(title)}</h2>{contents}</section>'


def dashboard(path, journal_path, callers, observed, relay):
    boards, requests, days, series, unique, reports, roles, rooms, private_rooms = read_state(path)
    history, reviewed = journal(journal_path)
    live_count = Counter(account.split("/", 1)[0] for account, _ in callers)
    today = series.get(days[-1], {"sessions": 0, "messages": 0, "actions": 0})
    ready = [r for r in requests if r["verified"] and not r["board"] and not r["rejected"]]
    waiting = [r for r in requests if not r["verified"] and r["verify_until"] > int(datetime.now(timezone.utc).timestamp())]
    room_count = len(rooms)
    relay_state = relay.split(": ", 1)[-1]
    metrics = (
        ("Enabled boards", sum(row["enabled"] for row in boards)),
        ("Caller sessions now", sum(n for board, n in live_count.items() if board != "eternal-irc")),
        ("Pending legacy requests", len(ready)),
        ("New public reports to review", sum(r["seq"] not in reviewed for r in reports)),
        ("Room messages today", today["messages"]),
        ("IRC relay", {"up": "Connected", "down": "Disconnected"}.get(relay_state, "Unknown")),
    )
    cards = "".join(f'<div><dt>{e(label)}</dt><dd>{e(value)}</dd></div>' for label, value in metrics)
    overview = f'<dl class="metrics">{cards}</dl>'
    activity_rows = []
    peak = max((r["messages"] for r in series.values()), default=0) or 1
    for day in days:
        data = series.get(day, {"sessions": 0, "messages": 0, "actions": 0})
        chart = f'<progress value="{data["messages"]}" max="{peak}" aria-label="Room messages"></progress>'
        activity_rows.append((e(day), str(data["sessions"]), f'{data["messages"]} {chart}', str(data["actions"])))
    activity = (f'<p>{unique} unique callers and {today["sessions"]} entries today. Activity is grouped by UTC day. '
                'Counters exclude guest traffic and private messages.</p>')
    activity += table(("Day (UTC)", "Entries", "Room messages", "Actions"), activity_rows, "No activity yet.")
    enrollment = []
    for row in [*ready, *waiting, *(r for r in requests if r not in ready and r not in waiting)]:
        if row["rejected"]:
            stage = status("Rejected")
        elif row["board"]:
            stage = status("Registered", "good")
        elif row["verified"]:
            stage = status("Verified · pending key", "warn")
        elif row in waiting:
            stage = status("Awaiting verification", "warn")
        else:
            stage = status("Verification expired")
        options = " ".join(action(op, row["id"]) for op in ("enrollment-approve", "enrollment-reject")) if row in ready else ""
        enrollment.append((f'<strong>{e(row["name"])}</strong><small>{e(row["id"])}</small>',
                           f'{e(row["platform"])} / {e(row["os"])}<small>{e(row["host"])}:{row["port"]}</small>',
                           e(row["email"]), utc(row["created"]), stage, options))
    enrollment_table = table(("Board", "Platform and address", "Sysop email", "Requested", "Status", "Actions"),
                             enrollment, "No enrollment requests.")
    enrollment_table += '<p>New boards register automatically after email confirmation. Their one-use key retrieval link expires in 15 minutes. Issue pending keys here for legacy requests.</p>'
    board_rows = []
    now = int(datetime.now(timezone.utc).timestamp())
    for row in boards:
        board = row["board"]
        can_email = bool(row["email"])
        options = []
        if can_email:
            options.append(action("enrollment-rotate", board))
        else:
            options.append(action("board-rotate", board))
        if row["enabled"]:
            options.append(action("board-revoke", board))
        claim = ("Claimed" if row["claim_used"] else "Retrieval expired" if (row["claim_until"] or 0) <= now else "Retrieval pending") if can_email else ""
        name, platform = observed.get(board, (board, ""))
        if board == "eternal-irc":
            link = status("Relay active" if live_count[board] else "No relay session", "good" if live_count[board] else "neutral")
        elif not row["enabled"]:
            link = status("Revoked", "warn")
        elif live_count[board]:
            link = status(f"{live_count[board]} live", "good")
        else:
            link = status("No active callers")
        board_rows.append((
            f'<strong>{e(row["name"] or name)}</strong><small>{e(board)}</small>',
            f'{e(row["platform"] or platform or "Unknown")}<small>{e(row["host"])}{":" + str(row["port"]) if row["host"] else ""}</small>',
            f'{link}<small>{e(claim) if claim else ""}</small>',
            utc(row["last_entry"]),
            utc(row["last_event"]),
            f'{row["sessions"] or 0} entries<small>{row["messages"] or 0} messages · {row["actions"] or 0} actions</small>',
            f'{e(row["email"])}<div class="actions">{" ".join(options)}</div>',
        ))
    boards_view = table(("Board", "Platform and address", "Link", "Last entry", "Last activity", "All-time traffic", "Sysop and access"),
                        board_rows, "No boards registered.")
    boards_view += ('<p>Idle boards have no heartbeat. “No active callers” means nobody from that board is connected right now.</p>'
                    '<form class="inline" action="/action"><input type="hidden" name="op" value="board-add">'
                    '<label>Manual board ID <input name="target" required maxlength="20" pattern="[a-z0-9-]+"></label>'
                    '<button>Create manual key</button></form>')
    roster = []
    online_ids = {account for account, _ in callers}
    for account, name in callers:
        board = account.split("/", 1)[0]
        controls = " ".join(action(op, account) for op in ("mute", "unmute", "kick")) if board != "eternal-irc" else ""
        roster.append((e(name), e(account), e(board), controls))
    report_rows = []
    for report in reports:
        seen = report["seq"] in reviewed
        controls = [action("report-reopen" if seen else "report-review", str(report["seq"]))]
        controls.extend(action(op, report["target"]) for op in ("mute", "unmute", "kick") if report["target"] in online_ids)
        report_rows.append((str(report["seq"]), utc(report["created"]), e(report["caller"]), e(report["target"]),
                            e(report["reason"]), status("Reviewed" if seen else "To review", "neutral" if seen else "warn"),
                            " ".join(controls)))
    role_rows = [(e(row["id"]), e(row["role"]), "Yes" if row["network_staff"] else "—",
                  " ".join((action("board-role", row["id"]), action("unmod" if row["network_staff"] else "mod", row["id"])))) for row in roles]
    roles_view = table(("Caller account", "Board role", "Network staff", "Manage"), role_rows, "No trusted roles assigned.")
    roles_view += ('<form class="inline" action="/action"><label>Caller ID <input name="target" required maxlength="45"'
                   '></label><label>Action '
                   '<select name="op"><option value="board-role">Set board role</option><option value="mod">Grant network staff</option>'
                   '<option value="unmod">Remove network staff</option></select></label><button>Continue</button></form>')
    room_view = f'<p>{room_count} configured public room policies · {private_rooms} invite-only rooms. Review retained public chat only when investigating a report.</p>'
    room_view += table(("Public room", "Owner", "Topic", "Moderated"),
                       [(e("#" + r["room"]), e(r["owner"] or "Hub"), e(r["topic"]), "Yes" if r["moderated"] else "—") for r in rooms],
                       "No custom room policies. Default public rooms are still available.")
    room_view += '<a class="action" href="/archive">Open public moderation archive</a>'
    relay_operations = {"relay save": "Save IRC route", "relay remove": "Remove IRC route",
                        "relay enable": "Enable EternalIRC", "relay disable": "Disable EternalIRC",
                        "announcement update": "Update browser announcement"}
    operation_rows = [(utc(at), e(ACTIONS.get(op, (relay_operations.get(op, op),))[0]), e(target))
                      for at, op, target in history]
    return "".join((
        section("overview", "Network overview", overview),
        section("enrollment", "Board enrollment", enrollment_table),
        section("boards", "Linked boards", boards_view),
        section("reports", "Caller reports", table(("Report", "Filed", "Reporter", "Reported caller", "Reason", "Review", "Actions"),
                                                   report_rows, "No caller reports.")),
        section("callers", "Connected callers", table(("Handle", "Caller ID", "Board", "Moderate"), roster, "Nobody connected.")),
        section("roles", "Trusted roles", roles_view),
        section("rooms", "Rooms and archive", room_view),
        section("activity", "Seven-day activity", activity),
        section("history", "Portal action log",
                '<p>Records actions submitted from this portal. The log omits key values and chat contents.</p>'
                + table(("Time", "Action", "Target"), operation_rows, "No changes recorded.")),
    ))
