# Hub Master

Open the private portal through your SSH tunnel. The **Network controls** page shows current pauses and the connection log.

## Board enrollment

New boards register automatically when the sysop confirms their email address.
The hub emails a single-use key retrieval link that expires in 15 minutes.
Hub Master shows registered boards and any legacy requests awaiting a key.
Use the board controls to issue a replacement, pause a board or revoke its key.

## Pause a board or the network

- In **Board pauses**, choose the board and click **Pause**.
- Enter the duration in minutes, or leave it blank to keep the pause until you resume it. Confirm the target and duration.
- **Pause entire network** ends BBS chat, browser chat, and IRC relay sessions and stops new chat connections. Hub Master and enrollment stay available.
- Timed pauses expire on their own, including after a hub restart. **Resume** lifts the selected pause early. A board pause remains in effect after the network resumes, and revoked keys remain revoked.

A BBS pause only affects Eternal Link. Callers can still use the BBS. Users who were disconnected reconnect after admission reopens.

## Connection log

Filter by board to see accepted connections, disconnects, rejected attempts, protocol errors, and pause changes. The log keeps up to 30 days or 10,000 events. It excludes keys, codes, IP addresses, caller handles, and chat text. An ID on a rejected attempt can be an unverified claim. Check the TLS listener or proxy logs if a connection failed before reaching the hub.

## EternalIRC

Open **EternalIRC** to enable the relay or map a public Eternal Link room to a TLS server and IRC channel. Each mapping uses one nickname. Use distinct relay nicknames on the same server and port. The portal shows whether the relay is connected, and callers see a notice in mapped rooms.

## Web announcements

Open **Announcement** to manage two independent messages. **In-browser chat announcement** appears only while a caller is connected to web chat. **Homepage promotion** appears on the signed-out web chat welcome page and can feature a public room. Callers can select the featured room and then join it when they sign in. Save or clear either banner independently. Each refreshes automatically.

## Board moderators

Assign a **Board Sysop** role only after verifying the caller’s stable board/account ID. The sysop can then use the web roster or the following BBS commands with that board’s callers.

```text
/boardmod BOARD/ID
/boardunmod BOARD/ID
/boardmute BOARD/ID
/boardunmute BOARD/ID
/boardkick BOARD/ID
```

A board moderator can mute, unmute, or disconnect regular callers from that board. Mutes remain until lifted. A disconnect ends the current session.
