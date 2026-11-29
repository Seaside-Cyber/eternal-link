#requires -RunAsAdministrator
[CmdletBinding()]
param([Parameter(Mandatory=$true)][string]$BoardRoot,[string]$PackageRoot=$PSScriptRoot,[string]$ConfigPath=(Join-Path $env:ProgramData 'EternalLink\companion.json'))
$ErrorActionPreference='Stop'
$BoardRoot=(Resolve-Path $BoardRoot).Path
$PackageRoot=(Resolve-Path $PackageRoot).Path
$hostExe=Join-Path $BoardRoot 'WGSERVER.EXE'
if(!(Test-Path $hostExe) -or (Get-Item $hostExe).VersionInfo.FileMajorPart -ne 10){throw 'A verified MajorBBS v10 installation is required.'}
foreach($p in @(Get-Process wgsappgo,WGSERVER -ErrorAction SilentlyContinue)){
 if(!$p.Path -or $p.Path.StartsWith($BoardRoot,[StringComparison]::OrdinalIgnoreCase)){throw 'Cleanly stop this BBS through its console before installing.'}
}
if(!(Test-Path (Join-Path $env:WINDIR 'SysWOW64\vcruntime140.dll'))){throw 'Install the Microsoft Visual C++ 2015-2022 x86 runtime first.'}
$manifest=Get-Content (Join-Path $PackageRoot 'BUILD-MANIFEST.json') -Raw|ConvertFrom-Json
foreach($name in @('ELINK.dll','ELINK.MDF','EternalLinkCompanion.exe')){
 $expected=$manifest.artifacts.$name
 if(!$expected -or (Get-FileHash (Join-Path $PackageRoot $name) -Algorithm SHA256).Hash.ToLowerInvariant() -ne $expected.ToLowerInvariant()){throw "Package hash mismatch: $name"}
}
$world=@{}
foreach($n in @('WORLNK.MDF','WORMSG.MDF','GALTLCW.MDF','WORLNK.DMD','WORMSG.DMD','GALTLCW.DMD')){if(Test-Path (Join-Path $BoardRoot $n)){$world[$n]=(Get-FileHash (Join-Path $BoardRoot $n)).Hash}}
$root=Join-Path $env:ProgramData 'EternalLink'
New-Item -ItemType Directory -Force $root | Out-Null
$acl=New-Object Security.AccessControl.DirectorySecurity
$acl.SetAccessRuleProtection($true,$false)
foreach($sid in @('S-1-5-18','S-1-5-32-544')){$acl.AddAccessRule((New-Object Security.AccessControl.FileSystemAccessRule((New-Object Security.Principal.SecurityIdentifier($sid)),'FullControl','ContainerInherit,ObjectInherit','None','Allow')))}
Set-Acl $root $acl
$backup=Join-Path $root ('backups\'+[DateTime]::UtcNow.ToString('yyyyMMddTHHmmss'))
New-Item -ItemType Directory -Force $backup,(Join-Path $root 'bin') | Out-Null
foreach($name in @('ELINK.dll','ELINK.MDF','WGSMENU2.dat')){if(Test-Path (Join-Path $BoardRoot $name)){Copy-Item (Join-Path $BoardRoot $name) $backup}}
if(Test-Path $ConfigPath){Copy-Item $ConfigPath (Join-Path $backup 'companion.json')}
$installedCompanion=Join-Path $root 'bin\EternalLinkCompanion.exe'
if(Test-Path $installedCompanion){Copy-Item $installedCompanion $backup}
$task=Get-ScheduledTask -TaskName EternalLinkCompanion -ErrorAction SilentlyContinue
if($task){Export-ScheduledTask -TaskName EternalLinkCompanion | Set-Content (Join-Path $backup 'companion-task.xml');Stop-ScheduledTask -TaskName EternalLinkCompanion;Start-Sleep -Seconds 1}
try{
 Copy-Item (Join-Path $PackageRoot 'EternalLinkCompanion.exe') $installedCompanion -Force
 foreach($name in @('ELINK.dll','ELINK.MDF')){Copy-Item (Join-Path $PackageRoot $name) $BoardRoot -Force}
 $a=New-ScheduledTaskAction -Execute $installedCompanion -Argument ('"'+$ConfigPath+'"') -WorkingDirectory $root
 $p=New-ScheduledTaskPrincipal -UserId SYSTEM -LogonType ServiceAccount -RunLevel Highest
 $t=New-ScheduledTaskTrigger -AtStartup
 $s=New-ScheduledTaskSettingsSet -ExecutionTimeLimit ([TimeSpan]::Zero) -RestartCount 999 -RestartInterval (New-TimeSpan -Minutes 1) -MultipleInstances IgnoreNew
 Register-ScheduledTask -TaskName EternalLinkCompanion -Action $a -Principal $p -Trigger $t -Settings $s -Force | Out-Null
 foreach($n in $world.Keys){if((Get-FileHash (Join-Path $BoardRoot $n)).Hash -ne $world[$n]){throw 'Unexpected WorldLink file change; stop and restore the backup.'}}
 if(Test-Path $ConfigPath){Start-ScheduledTask -TaskName EternalLinkCompanion}
 [ordered]@{version=$manifest.version;build=$manifest.build;sourceRevision=$manifest.sourceRevision;backup=$backup;worldLinkPreserved=$true;configPreserved=$true;menuRegistration='Manual; existing menu unchanged';hostRestarted=$false}|ConvertTo-Json
}catch{
 Write-Error ('Installation interrupted. Host remains stopped. Restore the matching pair from '+$backup+'. '+$_.Exception.Message)
 throw
}
