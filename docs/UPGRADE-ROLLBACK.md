# Upgrade and rollback

Always preserve private config/keys, menu entries, hub databases, archive keys
and unrelated BBS modules. Back up first. Stop new Eternal Link entries while
changing the installed version and verify one board before proceeding to the next.

## POSIX door

Extract the new verified ZIP beside the old version. Keep the same external
private board.json and stable board/account identities. Back up the menu entry,
then switch its command or a deployment symlink to the new door directory. Enter
through the BBS menu and compare `/linkstatus` with BUILD-MANIFEST.json. Verify
chat/PM/exit. If any acceptance fails, point the command/symlink back to the
previous directory and restore the previous menu entry. Do not copy a token from
a package example or overwrite saved profile/appearance data.

## Native MajorBBS

Cleanly stop WGServer. Run Install-EternalLink.ps1 from the new ZIP, preserving
its backup location. Keep the existing companion.json; use New-Connection only
for a new installation. Start the host normally and verify the actual module
menu, version/build, authentication, cross-board chat, private delivery and exit.

Rollback: cleanly stop the host; stop the EternalLinkCompanion task; restore the
previous ELINK.dll/MDF and matching EternalLinkCompanion.exe from the installer
backup. Restore the saved WGSMENU2.dat only if its menu change must be undone,
then restore/re-register the previous companion task if one existed. If this was
first install, remove only the new Eternal Link menu page/link and module files,
and unregister only its companion task. Keep the saved configuration privately.
Start the BBS normally and compare the previous version/build. Never mix DLL/EXE
pairs or change WorldLink module state as part of Eternal Link rollback.

## Hub (separate from joining the existing network)

Back up the SQLite state with SQLite's backup API and preserve key registry,
room ACLs, profiles and appearance preferences. Install source in a versioned
release directory; retain the previous directory. Stop only the hub, switch its
launch symlink and restart. Restore software first; do not restore an old DB over
subsequent caller activity. Schema additions in this preview are additive, but
future release migration notes take precedence. Protect and rotate credentials
separately from code rollback. Archive files/key are not public release assets.
