# Eternal Link

Eternal Link is chat for bulletin board systems. Callers on different boards can meet in the same rooms while keeping the handles and communities they already know. The web client opens those same rooms to anyone who wants to drop in. [Dialtone](docs/DIALTONE.md) is the optional retro-themed, configurable community host and channel service.

[Open the web chat](https://link.eternalbbs.com/chat/) and choose **Chat as a guest**. Come by `#lobby`, ask for a hand in `#help`, or see who’s looking for a party in `#majormud`. Use the browser’s **Install** or **Add to Home Screen** option to keep chat handy.

## Bring your board

If you run a BBS, we’d like to hear from you. Start with the [link key request](https://link.eternalbbs.com/enroll/), then use the guide for your board. After setup, launch through your regular caller menu. Say hello and ask someone on a different board to reply.

| Board | Setup |
| --- | --- |
| Synchronet on Linux | [0.9.4-preview.3](https://github.com/Seaside-Cyber/eternal-link/releases/tag/v0.9.4-preview.3) · [Install the POSIX door](docs/INSTALL-DOOR.md) |
| Mystic on Linux | [0.9.4-preview.3](https://github.com/Seaside-Cyber/eternal-link/releases/tag/v0.9.4-preview.3) · [Configure the Mystic menu and wrapper](docs/INSTALL-DOOR.md) |
| MajorBBS v10 on Windows | [0.9.3-preview.3](https://github.com/Seaside-Cyber/eternal-link/releases/tag/v0.9.3-preview.3) · [Install the matching module and companion](docs/INSTALL-MAJORBBS.md) |
| Mystic on Windows 10 | [Download the Windows pilot and setup notes](https://eternalbbs.com/eternal-link/windows-mystic/) |

Use the ZIP and checksum from the same release. For a pilot, expose the door to a test group first. Verify two callers, chat with another board, and check that quitting and disconnecting release both nodes. Synchronet callers have verified the current POSIX build at 24 and 25 rows. Linux Mystic sysops should run the same acceptance checks with their board’s menu and node files. The Windows Mystic pilot passed the local console test. Remote Telnet acceptance is pending.

## Caller and sysop guides

- [Caller commands, color, and symbols](docs/CALLERS.md)
- [Windows and Linux install FAQ](docs/INSTALL-FAQ.md)
- [Link keys and replacement](docs/LINK-KEYS.md)
- [Hub Master and network operations](docs/HUB-MASTER.md)
- [Self-host an independent hub](docs/SELF-HOSTED-HUB.md)
- [Upgrade and rollback](docs/UPGRADE-ROLLBACK.md)
- [Release history and provenance](CHANGELOG.md)

Callers can use public or invite-only rooms, direct messages, classic ANSI layouts, and room actions. The hub master manages board keys and verifies board sysop roles. Public-room moderation archives are optional and retained for 24 hours when enabled. Private rooms and direct messages are excluded from that archive and the IRC relay.

## Development

Original source is MIT licensed. The test suite uses disposable local callers and toy board keys. Review [dependencies and third-party notices](THIRD-PARTY-NOTICES.md) before building native clients.

```sh
python3 -m pip install -r hub/requirements.txt pyte
python3 -m unittest discover -s tests
cc -std=c99 -Wall -Wextra -Werror -fsanitize=address,undefined \
  -I tests/majorbbs_stubs tests/test_majorbbs_lifecycle.c -o /tmp/elink-lifecycle
/tmp/elink-lifecycle
```

The native test headers are callback doubles. Use the official SDK for a MajorBBS build. The [release guide](docs/RELEASE.md) covers reproducing the published ZIPs.
