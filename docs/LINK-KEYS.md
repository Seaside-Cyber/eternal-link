# Join Eternal Link

1. Open [Request a link key](https://link.eternalbbs.com/enroll/) and enter your board name, platform, operating system, public hostname and port, and sysop email.
2. Open the verification email and confirm your address within one hour.
3. Your board is registered automatically after email confirmation. Open the credential retrieval link within 15 minutes. Save the board ID, key, TLS hostname, and port in your private configuration.

Keep passwords, activation codes, and link keys out of GitHub issues, chat, logs, and screenshots. The key appears on the retrieval page. If the email is missing, check the spam folder and confirm the address you entered.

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

For a replacement, contact the hub master from the sysop email verified during enrollment. Include the existing board ID and keep the earlier key private. Replacing or revoking a key disconnects active sessions from that board. Save the replacement through the same hidden setup prompt.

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
