# Install: native MajorBBS v10

## Prerequisites

Licensed MajorBBS v10 Win32 x86 on Windows, .NET Framework 4.7.2 or newer and
Microsoft Visual C++ 2015-2022 **x86** runtime. Server 2019 and Server 2022 with
v10.34 are the verified environments. This is not a DOS/16-bit/WorldGroup-emulator
module. The runtime package contains ELINK.dll, ELINK.MDF and the matching
EternalLinkCompanion.exe; no compiler/SDK is needed to install those binaries.
The hosted Eternal Link hub accepts these 0.9.3-preview.3 clients.

## First install

1. Verify the ZIP checksum and extract it to a staging directory. Back up the
   current BBS menu/configuration before changing anything. Record running host
   version and existing Eternal Link artifact versions, if any.
2. Schedule a short clean BBS stop using its normal console shutdown. Do not
   force-kill WGServer or replace a loaded DLL. Keep WorldLink and unrelated
   modules configured exactly as they are.
3. In an elevated local PowerShell, run from the extracted ZIP:

   ```powershell
   .\Install-EternalLink.ps1 -BoardRoot 'C:\Path\To\MajorBBS'
   .\New-Connection.ps1 -BoardRoot 'C:\Path\To\MajorBBS' `
     -HubHost 'hub.example.net' -Port 8765 -Board 'your-bbs'
   ```

   Substitute the privately assigned endpoint and board ID. The installer verifies
   artifact hashes, backs up prior module/menu/configuration and companion task,
   installs only Eternal Link files, and registers its companion task. It does
   not modify WorldLink, restart the BBS or overwrite an existing private config.
   New-Connection creates a SYSTEM/Administrators-only config. Skip that second
   command on an upgrade with a valid existing configuration.
4. In the host's Menu Tree Editor, add one unused selection to your chosen parent
   menu. Create an ELINK module page whose Module Name is **Eternal Link**, and
   point the parent selection at it. Preserve all other menu entries. Save.
5. Start the BBS normally. The companion task must be running. Enter Eternal Link
   as a caller with the BBS's actual Sysop key. On first setup, press T and enter
   the privately issued board key; input is masked and protected with machine
   DPAPI. Configure/save the connection and re-enter the module as directed.
   `/network` reopens local connection settings later.
6. Confirm room chat with a second board, PM isolation with a third caller, and
   `/quit` returning cleanly to the parent BBS menu. Ask the hub master to bind
   your verified board/account ID to the Sysop role, then `/linkstatus` must show
   **MajorBBS module 0.9.3-preview.3** and the DLL build ID in BUILD-MANIFEST.json.

Do not replace the lab's board/key/configuration with production values. The
matching DLL/EXE pair communicates over an ACL-protected local named pipe;
network/SSH/IRC operations never run inside the SDK callbacks. The companion
is a client, not a hub, and the module is separate from Eternal Globals.

## Troubleshooting

- Module missing: verify ELINK.MDF/DLL names, x86 runtime, module page name and
  startup load errors. The initializer is `_init__elink`.
- Companion unavailable: check the scheduled task, private config ACLs and that
  bbs_executable names this exact WGServer executable; do not disable pipe ACLs.
- Sysop setup denied: the host's real Sysop key is required, not a display name.
- Hub rejected board: verify board ID/revocation and use the hidden replacement
  key flow. Never put a key in a support screenshot or command-line argument.
- TLS errors: fix endpoint/clock/trust store; remote TLS verification stays on.
- Poor key handling: use slash fallbacks, `/layout scroll`, `/height 24` and
  ASCII borders. Tab remains dedicated to PM/public navigation.

## Build from public source (optional)

Obtain the official SDK separately; do not redistribute its .LIB files. Use
Visual Studio 2022 C++ tools/v143, Windows SDK and Win32 x86. Inspected SDK commit:
fa5c3a0b4d202568e5757ff4e524713a1cbf2960.

```powershell
git clone https://github.com/TheMajorBBS/MBBS-v10-module-SDK.git sdk
git -C sdk checkout fa5c3a0b4d202568e5757ff4e524713a1cbf2960
.\companion\build.ps1
.\adapters\majorbbs\build.ps1 -SdkRoot .\sdk -Configuration Release
```

The build wrapper generates the compiled version/build header, verifies x86 and
exports, and stages the pair. It does not install/restart the BBS. SDK warnings
must be distinguished from build failures. See THIRD-PARTY-NOTICES.md.
