# Install FAQ

If Eternal Link flashes and sends you back to the BBS menu, check the executable or wrapper path first. Then check the caller file and board key.

## Windows

### The executable path is right, but Mystic still closes the door

Use Mystic's `DD` action so it writes a fresh `DOOR.SYS`. The Windows pilot opened the lobby with an absolute executable path and `--door-sys %PDOOR.SYS` in a local console. Test remote callers separately. Follow the [Windows pilot setup notes](https://eternalbbs.com/eternal-link/windows-mystic/).

### Windows shows a Queue<T> or mscorlib error

Use a build checked on Windows with the required .NET Framework. The Windows lab hit this error with a build made under Mono. A Windows-native build passed `ELINKWIN.exe --self-test` and ran through the Mystic menu.

### The local Mystic console shows codes like `[25;1H`

Those are ANSI cursor and color commands. The [Windows Mystic pilot](https://eternalbbs.com/eternal-link/windows-mystic/) enables ANSI processing for the local Windows console. Remote Telnet acceptance is pending. Use an ANSI terminal such as SyncTERM for the remote caller test.

### Windows cannot decrypt the board key

Use the door's hidden `--setup` prompt on the Windows machine that will run it. Windows protects the saved key for that machine. Copying a protected field from elsewhere, or typing the bare key into `token_protected`, can fail. Give only the door account, Administrators, and SYSTEM access to the private config.

### MajorBBS opens the menu, but the companion is missing

Check the **EternalLinkCompanion** scheduled task and its Windows account. The module and companion should come from the same release ZIP. Follow the [MajorBBS guide](INSTALL-MAJORBBS.md) for the masked key prompt.

## Linux

### The command works in my shell but fails from the menu

Check it using the BBS service account. Use an absolute path to Python 3.10 or newer, make the wrapper executable, and give the service account read access to its private config. Use permission mode `0600` on that config.

### The caller file is missing or stale

Use a new `DOOR.SYS` for each call and each node. Synchronet supplies `%nDOOR.SYS`. The Linux Mystic wrapper uses `%3` to locate that node's `tempNODE/DOOR.SYS`. See the [door setup guide](INSTALL-DOOR.md) for both commands.

## Any board

- **Key rejected.** Keep the board ID and key from the same enrollment. A replacement makes the older key stop working. The setup prompt confirms a local save. Seeing the lobby confirms the hub accepted the login.
- **TLS or time-out.** Check the assigned hostname and port, the system clock, and the trusted certificate store. Keep TLS verification enabled.
- **First test.** Enter through the real caller menu, look for your handle, ask a caller from another board for a reply, and type `/quit` to return. Try a second caller node and the same Telnet or SSH path you advertise.
- **Report a problem.** Include the BBS platform, client build, connection type, and exact error. Leave out the board key and the contents of `DOOR.SYS`.
