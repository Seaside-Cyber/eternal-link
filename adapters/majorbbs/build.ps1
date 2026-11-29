[CmdletBinding()]
param(
    [string]$SdkRoot = (Join-Path $PSScriptRoot '..\..\sdk'),
    [ValidateSet('Debug', 'Release')][string]$Configuration = 'Release',
    [string]$TestBoardRoot = ''
)
$ErrorActionPreference = 'Stop'
& (Join-Path $PSScriptRoot 'preflight.ps1') -SdkRoot $SdkRoot -TestBoardRoot $TestBoardRoot
$SdkRoot = (Resolve-Path $SdkRoot).Path
$clientVersion=(Get-Content (Join-Path $PSScriptRoot '..\..\VERSION') -Raw).Trim()
if($clientVersion -notmatch '^[0-9A-Za-z.-]{1,40}$'){throw 'Invalid client version'}
$sourceFiles = @((Join-Path $PSScriptRoot 'ELINK.c'), (Join-Path $PSScriptRoot 'transport.c'), (Join-Path $PSScriptRoot 'transport.h'), (Join-Path $PSScriptRoot 'ELINK.vcxproj'), (Join-Path $PSScriptRoot 'build.ps1'), (Join-Path $PSScriptRoot '..\..\companion\build.ps1'), (Join-Path $PSScriptRoot '..\..\VERSION')) + @(Get-ChildItem (Join-Path $PSScriptRoot '..\..\companion\*.cs') | Sort-Object Name | ForEach-Object FullName)
$sourceBytes = New-Object IO.MemoryStream
foreach($sourceFile in $sourceFiles){$part=[IO.File]::ReadAllBytes($sourceFile);$sourceBytes.Write($part,0,$part.Length)}
$buildId = ([BitConverter]::ToString([Security.Cryptography.SHA256]::Create().ComputeHash($sourceBytes.ToArray()))).Replace('-','').ToLowerInvariant().Substring(0,12)
[IO.File]::WriteAllText((Join-Path $PSScriptRoot 'client_build.h'), "#define ETERNAL_CLIENT_VERSION `"$clientVersion`"`r`n#define ETERNAL_CLIENT_BUILD `"$buildId`"`r`n", [Text.Encoding]::ASCII)
$vswhere = Join-Path ${env:ProgramFiles(x86)} 'Microsoft Visual Studio\Installer\vswhere.exe'
$vs = & $vswhere -latest -products '*' -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath
$msbuild = Join-Path $vs 'MSBuild\Current\Bin\MSBuild.exe'
& $msbuild (Join-Path $PSScriptRoot 'ELINK.vcxproj') /t:Rebuild "/p:Configuration=$Configuration" /p:Platform=Win32 "/p:SdkRoot=$SdkRoot" /nologo
if ($LASTEXITCODE -ne 0) { throw "MSBuild failed: $LASTEXITCODE" }
$repo = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
$output = Join-Path $repo "build\majorbbs\$Configuration"
$dll = Join-Path $output 'ELINK.dll'
$bytes = [System.IO.File]::ReadAllBytes($dll)
$pe = [BitConverter]::ToInt32($bytes, 0x3c)
if ([BitConverter]::ToUInt16($bytes, $pe + 4) -ne 0x14c) { throw 'Output is not an x86 PE image.' }
$dumpbin = Get-ChildItem (Join-Path $vs 'VC\Tools\MSVC\*\bin\Hostx64\x86\dumpbin.exe') | Sort-Object FullName -Descending | Select-Object -First 1
if (!$dumpbin) { throw 'Missing dumpbin; export verification required.' }
$exports = & $dumpbin.FullName /exports $dll
if ($LASTEXITCODE -ne 0 -or !(($exports -join "`n") -match '(?m)\s_init__elink(?:\s+=.*)?\s*$')) {
    throw 'Required SDK export _init__elink not found.'
}
$package = Join-Path $repo "artifacts\majorbbs\$Configuration"
New-Item -ItemType Directory -Force $package | Out-Null
Copy-Item $dll $package
Copy-Item (Join-Path $PSScriptRoot 'dist\ELINK.MDF') $package
$manifest = [ordered]@{
    clientVersion = $clientVersion
    clientBuild = $buildId
    builtUtc = [DateTime]::UtcNow.ToString('o')
    projectCommit = $(if(Test-Path (Join-Path $repo 'SOURCE_REVISION')){(Get-Content (Join-Path $repo 'SOURCE_REVISION') -Raw).Trim()}else{& git -C $repo rev-parse HEAD})
    sdkCommit = (& git -C $SdkRoot rev-parse HEAD)
    configuration = $Configuration
    platform = 'Win32'
    toolBin = $dumpbin.Directory.FullName
    dllSha256 = (Get-FileHash $dll -Algorithm SHA256).Hash
    workingTreeDirty = $(if(Test-Path (Join-Path $repo 'SOURCE_REVISION')){$false}else{@(& git -C $repo status --porcelain).Count -gt 0})
    transportSha256 = (Get-FileHash (Join-Path $PSScriptRoot 'transport.c') -Algorithm SHA256).Hash
    transportHeaderSha256 = (Get-FileHash (Join-Path $PSScriptRoot 'transport.h') -Algorithm SHA256).Hash
    sourceSha256 = (Get-FileHash (Join-Path $PSScriptRoot 'ELINK.c') -Algorithm SHA256).Hash
    mdfSha256 = (Get-FileHash (Join-Path $package 'ELINK.MDF') -Algorithm SHA256).Hash
    callerAcceptance = 'NOT RUN'
}
$manifest | ConvertTo-Json | Set-Content (Join-Path $package 'build-manifest.json')
Write-Output "Built and checked x86/export: $package. No board files were changed."
