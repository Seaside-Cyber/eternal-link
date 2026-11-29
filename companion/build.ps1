[CmdletBinding()]
param()
$ErrorActionPreference='Stop'
$csc=Join-Path $env:WINDIR 'Microsoft.NET\Framework\v4.0.30319\csc.exe'
if(!(Test-Path $csc)){throw 'Existing .NET Framework 4 compiler required.'}
$out=Join-Path $PSScriptRoot '..\artifacts\companion'
New-Item -ItemType Directory -Force $out | Out-Null
& $csc /nologo /target:exe /platform:x86 /optimize+ /warn:4 /r:System.Web.Extensions.dll /r:System.Security.dll "/out:$out\EternalLinkCompanion.exe" (Join-Path $PSScriptRoot 'EternalLinkCompanion.cs') (Join-Path $PSScriptRoot 'TerminalUI.cs') (Join-Path $PSScriptRoot 'TerminalMenus.cs') (Join-Path $PSScriptRoot 'TerminalNavigation.cs')
if($LASTEXITCODE -ne 0){throw 'Companion build failed.'}
& "$out\EternalLinkCompanion.exe" --self-test
if($LASTEXITCODE -ne 0){throw 'Companion self-test failed.'}
Get-FileHash "$out\EternalLinkCompanion.exe" -Algorithm SHA256
