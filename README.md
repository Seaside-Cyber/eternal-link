# Eternal Link

A standalone cross-BBS chat network by Seaside Cyber. Callers stay inside their
own BBS while sharing public rooms and private conversations with other boards.
Eternal Link is separate from Eternal Globals and WorldLink Teleconference.

Current release: **0.9.3-preview.3**. This is the first public preview, not a
claim of a long public version history. Original source is MIT licensed.

- [Get a board ID and unique link key](docs/LINK-KEYS.md)
- [Install the Synchronet / Mystic POSIX door](docs/INSTALL-DOOR.md)
- [Install the native MajorBBS v10 module](docs/INSTALL-MAJORBBS.md)
- [Upgrade or roll back](docs/UPGRADE-ROLLBACK.md)
- [Run your own separate hub](docs/SELF-HOSTED-HUB.md)
- [Caller commands and terminal controls](docs/CALLERS.md)
- [Release history](CHANGELOG.md)
- [Source and binary provenance](docs/RELEASE.md)
- [External dependencies and rights](THIRD-PARTY-NOTICES.md)

Canonical downloads are the two ZIP assets and SHA256SUMS on the versioned
[GitHub Release](https://github.com/Seaside-Cyber/eternal-link/releases/tag/v0.9.3-preview.3).

## Features and compatibility

Switchboard (default), Corner Booth and Night Shift ANSI layouts; a stable input
row and separate controls bar; room roster, unread PM views, profile editor and
cards, public status/AFK, public catch-up/ghost mode, persistent room notices,
room ownership/moderation, per-board defaults, canvas and play-point blackjack.
Network roles and board keys are administered by the hub, not chosen by callers.
Public-room moderation archives are optional and encrypted with a 24-hour limit;
PMs and private/staff-room conversations are excluded.

Full feature support requires **Eternal Link hub 0.9.3-preview.3 from this source
release**. The additive newline/JSON protocol keeps older authenticated clients
usable, but earlier hubs are not certified for the complete UI/permissions in
this release. MajorBBS DLL and companion must be installed as a matching pair.
`/linkstatus` shows the running client version/build ID to verified Board Sysops
or Network Staff. Missing metadata is Unknown. A BBS display name grants no role.

Supported: Linux/POSIX Synchronet and Mystic with Python 3.10+, trusted DOOR.SYS
and native standard I/O; licensed MajorBBS v10 Win32 x86 on Windows with .NET
Framework 4.7.2+ and the x86 Visual C++ 2015-2022 runtime. Native Windows
Synchronet and DOS/16-bit MajorBBS are not supported by these packages.
Native v10.34 was tested on Windows Server 2019/2022; other builds need acceptance.

The original internal lab used real BBS menus on all three platforms, 80x25 ANSI
and SyncTERM. Other terminal brands and payload-internal host status bars remain
unverified. Use `/height 24`, ASCII borders or scrolling fallback where needed.

## Source checks

```
python3 -m unittest discover -s tests
cc -std=c99 -Wall -Wextra -Werror -fsanitize=address,undefined \
  -I tests/majorbbs_stubs tests/test_majorbbs_lifecycle.c -o /tmp/elink-lifecycle
/tmp/elink-lifecycle
```

The C headers in `tests/majorbbs_stubs` are original callback test doubles, not
a replacement for the external official SDK. Build instructions are in the
MajorBBS installation guide. SDK files, host BBS software, runtime DLLs,
credentials, local configuration, private transcripts and internal history are
not distributed. Room themes, opt-in sound, radio controls, board-menu paging
and Discord/Matrix bridges remain on the roadmap.
