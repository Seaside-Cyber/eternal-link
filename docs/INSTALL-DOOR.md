# Install: Synchronet / Mystic POSIX door

## Prerequisites

Linux/POSIX, Python 3.10+ with termios/SSL, a standard-I/O capable BBS, trusted
per-node DOOR.SYS, and outbound connectivity to the assigned hub. ANSI/CP437 at
80x25 is recommended. Native Windows Synchronet is not supported by this POSIX
package. The hosted Eternal Link hub accepts these 0.9.4-preview.3 clients.

## First install

1. Verify the ZIP against SHA256SUMS. Extract into a versioned directory, e.g.
   `/opt/eternal-link/0.9.4-preview.3`. Keep every Python file in `door/` together.
2. Copy `board.example.json` to a private path outside that release, e.g.
   `/etc/eternal-link/board.json`. Give ownership to the BBS service account and
   permissions 0600. Replace host/port and board with the assigned values from
   [enrollment](LINK-KEYS.md), leaving token empty. Keep `tls: true` for a remote
   hub. Use `ca_file` only for a separately trusted private CA; never disable
   certificate verification to work around an invalid certificate.
3. As the BBS service account, on a private interactive operator terminal:

   ```
   python3 /opt/eternal-link/0.9.4-preview.3/door/door.py \
     --config /etc/eternal-link/board.json --user setup --setup
   ```

   Enter the privately issued board key at the hidden prompt. The setup command
   then connects as its explicit setup identity; `/quit` exits. Real callers must
   use DOOR.SYS, not a manually supplied user or alias.
4. Register the door in the host menu, using the exact per-node drop-file path.
   Do not put a token on the menu command line or in the release directory.

## Synchronet menu registration (Linux)

Use SCFG > External Programs > Online Programs; select an existing suitable
section and add an unused internal code such as ELINK. Name: Eternal Link.
Native/standard-I/O execution, DOOR.SYS drop file (type 3), stdio input/output
and ANSI enabled. The verified native stdio flag combination is settings 0x4005.
Do not select DOS emulation or socket-handle-only I/O. Example command:

```
/usr/bin/python3 /opt/eternal-link/0.9.4-preview.3/door/door.py --config /etc/eternal-link/board.json --door-sys %nDOOR.SYS
```

`%nDOOR.SYS` expands to the node-directory DOOR.SYS path. Use a quoted
wrapper for installation paths containing spaces. Keep existing menu entries intact. Save and apply
configuration with the host's safe reload method when callers are clear.
See https://wiki.synchro.net/config:cmdline for command-line macros.

## Mystic menu registration (Linux)

The previous POSIX release was verified through Mystic’s actual external-door menu. Test this update through your Mystic caller menu before enabling it for everyone.
The verified menu command is **DD**, with `%3` supplying the node number:

```
/opt/eternal-link/0.9.4-preview.3/start-mystic.example.sh %3
```

First edit BBS_ROOT and CONFIG in the included wrapper to your actual Mystic
installation and private config paths, then make the wrapper executable. Configure
DOOR.SYS generation in the node work directory. The verified layout uses
`tempNODE/DOOR.SYS` beneath the Mystic root; adjust the wrapper if yours differs.
Use native standard-I/O execution. `%n` above is a Synchronet macro, not a Mystic
macro. Never share one drop file between simultaneous callers. Keep identity from
the host-generated drop file and verify two nodes before opening the entry.
This package does not claim DOS/FOSSIL or Windows Mystic support.

## First-connect acceptance

Enter through the real BBS menu. Confirm the board-qualified caller identity,
Switchboard layout (or saved preference), usable prompt and empty Enter roster.
Have a caller on another board exchange room chat. Tab or `/pms` opens private
messages; confirm a third caller cannot see them. `/quit` returns to the BBS.
After the hub master verifies the sysop's stable ID and grants the role,
`/linkstatus` must show `0.9.4-preview.3` plus the installed build ID. Compare it
with BUILD-MANIFEST.json. Ordinary callers are denied the sysop dashboard.

## Troubleshooting

- Authentication failed: check board ID, enrollment/revocation and privately
  rotate a lost/wrong key. Do not retry indefinitely or publish config contents.
- TLS failure: verify assigned DNS name, system clock and CA chain; keep TLS on.
- Missing DOOR.SYS: check drop type, node path and service-account permissions.
- Key prompt denied: use local --setup as the owner of a 0600 config or a trusted
  configured sysop_level. An alias does not authorize setup.
- Echo/cursor problems: use native stdio, `/layout scroll`, `/height 24` or
  `/borders ascii`. `/layout split` returns to the saved ANSI layout.
- No badge/dashboard: the hub master must grant the verified board/account role.

Joining the Eternal Link network does not require running a hub. To run an
independent network, see [Self-hosted hub](SELF-HOSTED-HUB.md).
