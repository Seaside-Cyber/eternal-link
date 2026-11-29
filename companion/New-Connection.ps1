# Run locally as Administrator to prepare first-run Sysop key entry, without a key in shell history.
[CmdletBinding()]
param([Parameter(Mandatory=$true)][string]$BoardRoot,[Parameter(Mandatory=$true)][string]$HubHost,[Parameter(Mandatory=$true)][string]$Board,[int]$Port=8765,[switch]$LoopbackTunnel)
$ErrorActionPreference='Stop'
if($Board -notmatch '^[a-z0-9-]{1,20}$' -or $HubHost -notmatch '^[A-Za-z0-9.-]{1,253}$' -or $Port -lt 1 -or $Port -gt 65535){throw 'Invalid board or hub endpoint.'}
if($LoopbackTunnel -and $HubHost -ne '127.0.0.1'){throw 'Plain transport is restricted to loopback tunnels.'}
$root=Join-Path $env:ProgramData 'EternalLink'
$path=Join-Path $root 'companion.json'
if(Test-Path $path){throw 'Configuration exists. Use local Sysop /network controls to replace its key.'}
New-Item -ItemType Directory -Force $root | Out-Null
$acl=New-Object Security.AccessControl.DirectorySecurity
$acl.SetAccessRuleProtection($true,$false)
foreach($sid in @('S-1-5-18','S-1-5-32-544')){$acl.AddAccessRule((New-Object Security.AccessControl.FileSystemAccessRule((New-Object Security.Principal.SecurityIdentifier($sid)),'FullControl','ContainerInherit,ObjectInherit','None','Allow')))}
Set-Acl $root $acl
@{host=$HubHost;port=$Port;board=$Board;token_protected='';bbs_executable=(Join-Path (Resolve-Path $BoardRoot) 'WGSERVER.EXE');tls=(!$LoopbackTunnel);mode='client';max_sessions=32}|ConvertTo-Json|Set-Content $path -Encoding UTF8
Write-Output 'First-run configuration prepared. A caller with the BBS Sysop key must enter the hub-issued link key with T in the module setup menu.'

if(Get-ScheduledTask -TaskName EternalLinkCompanion -ErrorAction SilentlyContinue){Start-ScheduledTask -TaskName EternalLinkCompanion}
