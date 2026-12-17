# Changelog

## 0.9.4-preview.3

- The POSIX door puts shortcuts above the input line at 24 or 25 usable rows. It uses scrolling chat for shorter terminals.
- This preview updates the Linux door. The MajorBBS module and companion remain on 0.9.3-preview.3.

## Hub and web client updates

- Early-2000s browser chat with an installable app, ANSI colors and symbols, and dismissible conversation starters.
- MajorMUD, Help Desk, and Off Topic rooms, BBS software badges, and recipient-friendly room actions.
- Managed IRC routes, same-board moderation, timed or manual link pauses, and a private connection log.
- Hub Master announcement bar above browser chat, alongside updated caller and installation guides.
- Published native client downloads remain at 0.9.3-preview.3.


Dates below are supported by retained Git or release/acceptance records. Earlier
public version numbers were not recorded; none are invented here.

## 0.9.3-preview.3 — 2026-11-28

Real production caller acceptance found a native companion exit race: an
intentional `/quit` could print a false configuration-failure warning after
closing the hub socket. Mark intentional departure before closing transport and
suppress reconnect/configuration diagnostics for that departure. The prior
native production installation was rolled back before this correction.

## 0.9.3-preview.2 — 2026-11-28

Production caller-menu acceptance found an incorrect Synchronet drop-file macro
in the preview.1 install instructions. Correct the command to `%nDOOR.SYS`;
`%f` is not the external-program drop-file path. Runtime feature behavior is
unchanged. The running clients now report preview.2 with distinct build IDs.

## 0.9.3-preview.1 — 2026-11-28

First public preview from a clean audited source snapshot. Includes separately
versioned POSIX Synchronet/Mystic door and native MajorBBS v10 DLL/companion.

- Shared authenticated hub, unique revocable board keys and trusted role checks.
- Switchboard, Corner Booth and Night Shift; independent controls/input rows,
  wrapped colored chat/actions, two-column room roster and sidebar preference.
- Session-only PM conversations, unread counts, explicit return navigation and
  separate public/private drafts. PMs excluded from public catch-up/IRC/archive.
- Persistent public profiles/status, AFK and ghost-presence handling.
- Profile editor, staged preview/Save/Cancel, dedicated read-only profile cards.
- Persistent styled room entry notices, scoped room assignments and board defaults.
- Room ownership/moderation, canvas, play-point blackjack and public catch-up.
- Sysop dashboard and running-client version/build identifiers.
- ZIP installers, public documentation, FILE_ID.DIZ and SHA-256 checksums.

## Internal 0.9.3 lab builds — 2026-11-28

Private acceptance records identify module builds 64ccc953e650, 32209d16c905,
691392e6266a and door builds 0b27632c7166, 3bed8eb8de73, 886816873b09. These
were **unpublished lab artifacts**, not public releases or a complete sequence.
Records cover screen/profile polish, notice/default permissions, three-board
chat and PM isolation, persistence, and a version upgrade/rollback roundtrip.
The final lab suite recorded 109 Python tests plus native self-tests and SDK
callback checks. Gaps: earlier lab build order, complete intermediate dates and
version numbers were not recorded consistently.

## Unversioned internal development — 2026-11-27

Retained Git records document initialization of the standalone hub/door/native
project and subsequent native SDK build, installation and lifecycle acceptance.
Later feature work was uncommitted and is accounted for by a private source
manifest when this clean public snapshot was prepared. Internal VM deployment
history is intentionally not published. No earlier public release is asserted.
