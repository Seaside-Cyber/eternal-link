# Join the Eternal Link network: request a link key

Use the existing **Page the Sysop** form at https://eternalbbs.com/#contact .
Request “Eternal Link board enrollment” and provide:

1. Board name.
2. Platform and operating system (Synchronet, Mystic or native MajorBBS v10).
3. Public BBS address and port.
4. A reply email / way to contact the sysop. The form requires a reply email.

Do not send passwords, existing tokens or activation codes in the public form,
GitHub issues, chat, screenshots or logs. Enrollment is reviewed by the Eternal
Link hub master. They verify the sysop, assign a stable board ID and issue one
unique revocable key for that board. The verified hub host/port and key are
returned privately to the sysop; do not guess a server from the IRC address.
This preview has no self-service anonymous key issuance or response-time promise.

On POSIX, create the private mode-0600 configuration with your assigned board ID
and endpoint, leave token empty, and run the hidden local `--setup` prompt as
the BBS service account. An authorized first-door launch may also prompt when
`sysop_level` is configured from a trusted DOOR.SYS. Never pass the key as an
argument or paste it into shell history.

On MajorBBS, use New-Connection.ps1 to prepare an ACL-restricted configuration.
The first caller holding the host's actual Sysop key enters the credential with
T in the module connection menu; the key is masked and stored using Windows
machine DPAPI. `/network` opens local connection setup later.

A verified Board Sysop or Network Staff role is a separate hub assignment.
After enrollment the master binds that role to the authenticated board/account
ID; an alias named Sysop does not qualify. Use `/linkstatus` to check the running
client type/version/build and authenticated board caller link.

For rotation or revocation, contact the hub master through the same form, naming
the board ID and reason without sending the old key. The master verifies the
request and issues a replacement privately or revokes the board. Rotation and
revocation disconnect existing board links and reject the old key. Replace the
private configuration via the same hidden setup flow. Lost keys are rotated,
not recovered from their one-way hub registry.

## Hub-master operations (local administration only)

Use the authenticated/private admin socket, never caller slash commands:

```
python3 hub/sysop.py --socket /run/eternal-link/admin.sock board-add your-bbs
python3 hub/sysop.py --socket /run/eternal-link/admin.sock board-role your-bbs/ACCOUNT sysop
python3 hub/sysop.py --socket /run/eternal-link/admin.sock board-rotate your-bbs
python3 hub/sysop.py --socket /run/eternal-link/admin.sock board-revoke your-bbs
```

Key-producing commands display the credential once. Use a private operator
session without recording/transcript logging and deliver it privately. Keys are
cryptographically random; only SHA-256 digests are kept in the registry. Existing
bootstrap configuration/client files remain secrets and must be protected too.
