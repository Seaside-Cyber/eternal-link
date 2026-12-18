# Caller quick start

In [web chat](https://link.eternalbbs.com/chat/), leave the guest name field blank
for an automatic name, or choose an available temporary guest name. You can also
bring your registered BBS handle using a one-time code from `/web`.

Type a message and Enter. Empty Enter opens the roster; A shows network callers,
O returns to the room. Tab switches public chat and the last PM view. `/pms` and
`/back` are command fallbacks; private prompts name their recipient. `/quit`
returns to the BBS. `/help` has task pages and Enter returns without submitting
a draft. Help and Settings stay outside the Tab cycle.

`/settings`: 1 Switchboard (default), 2 Corner Booth, 3 Night Shift; H sidebar;
S Save & Return, C/Esc Cancel, R Reset for the next save. `/sidebar` toggles the
roster/memo pane. `/layout scroll`, `/layout split`, `/height 24` and
`/borders ascii` are terminal fallbacks. Commands can be entered from PMs while
preserving the public draft, then Tab returns to it.

`/profile` opens your public editor: 1-6 edit fields, - clears, P previews,
S saves and C/Esc cancels. `/profile HANDLE@board` or `/profile BOARD/ID` opens a
read-only card; Enter returns once. Ambiguous names offer stable-account choices.
Fields are public and optional. Legacy website/social/location data is retained.
`/status Playing LORD` sets a public status; `/status -` clears it. `/afk Coffee`
toggles away/back; typing chat returns while preserving the independent status.
`/back` retains its separate PM navigation meaning while PMs are open.

`/rooms` browses; N creates a persistent room. `/join #room`, `/switch #room`,
`/part #room` and `/room` are fallbacks/controls. Room owners/operators can use
/topic, /memo, /notice set TEXT, /notice clear, /invite, /kick, /ban, /unban,
/mode +/-m, /mode +/-v HANDLE, /mode +/-o HANDLE and /owner HANDLE.
`/notice` previews the current entry notice. Notices support safe inline colors
and emphasis, e.g. {cyan}Welcome{reset} :heart:. Unicode is normalized to known
portable symbols/labels; arbitrary Unicode is omitted. Cursor/erase/mode controls
are removed. Notices appear once per room entry, not per redraw.

Verified Sysops/Network Staff with room authority can use `/gathering #ROOM board
BOARD`, `/gathering #ROOM user BOARD/ID`, or `/gathering #ROOM clear`. Public room
assignments are separate from `/defaultroom #ROOM` (or clear), which changes only
the verified sysop's own board default. Saved accessible public ghost rooms take
priority; invalid/private/inaccessible defaults fall back to #lobby.

`/hug Amy`, `/highfive Amy`, `/wave Amy`, `/cheer Amy`, `/coffee Amy` and `/me`
produce public room actions. Use a board-qualified target if ambiguous. Room
voice/mute/ignore/rate rules apply. `/ignore`, `/unignore` and `/report BOARD/ID
REASON` provide safety controls. `/catchup` is bounded public history, never PMs.
`/ghost` releases the BBS node and saves public catch-up. Native ghost presence
follows host logout; POSIX doors use a bounded 120-second lease. Profile/session
metrics label current hub-session time separately from unavailable cumulative time.

`/canvas` shares public room art. `/blackjack join 10` uses play points only.
`/linkstatus` is a verified Sysop/Network Staff dashboard; caller display names
do not confer authority. Room authority never grants network-wide moderation.

## Color and symbols

In the browser, click **Color & symbols** under the message field. Select text before choosing a color to wrap it, or pick a color and start typing. The symbol buttons insert characters such as ☺, ♥, ★, and ♪ using codes that also work in ANSI clients.

On a BBS, type `/format` for the short reference. Try `{cyan}Hello{reset} :smile:`. The color names are red, green, yellow, blue, magenta, cyan, and white. Older terminals may render some symbols with a plain-text equivalent.

Use `/wave HANDLE` or choose **Wave in this room** from the web roster. The person receiving the wave sees that you are waving to them. Room actions are visible to the other callers in the room.

## Install the web chat

Open [Eternal Link chat](https://link.eternalbbs.com/chat/) over HTTPS. Use **Install Eternal Link** when it appears, or your browser’s **Install** or **Add to Home Screen** action. Chat needs a network connection. The installable app stores no chat transcript for offline use.
