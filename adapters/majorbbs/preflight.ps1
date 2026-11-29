[CmdletBinding()]
param(
    [string]$SdkRoot = (Join-Path $PSScriptRoot '..\..\sdk'),
    [string]$TestBoardRoot
)
$ErrorActionPreference = 'Stop'
if ($env:OS -ne 'Windows_NT') { throw 'Run on the Windows development machine.' }
$vswhere = Join-Path ${env:ProgramFiles(x86)} 'Microsoft Visual Studio\Installer\vswhere.exe'
if (!(Test-Path $vswhere)) { throw 'Missing Visual Studio Installer/vswhere.exe.' }
$vs = & $vswhere -latest -products '*' -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath
if (!$vs) { throw 'Missing Visual Studio C++ x86/x64 build tools.' }
$msbuild = Join-Path $vs 'MSBuild\Current\Bin\MSBuild.exe'
if (!(Test-Path $msbuild)) { throw "Missing MSBuild: $msbuild" }
$cl = Get-ChildItem (Join-Path $vs 'VC\Tools\MSVC\*\bin\Hostx64\x86\cl.exe') | Sort-Object FullName -Descending | Select-Object -First 1
if (!$cl) { throw 'Missing x86 compiler (Hostx64\x86\cl.exe).' }
$kits = Join-Path ${env:ProgramFiles(x86)} 'Windows Kits\10\Lib'
if (!(Get-ChildItem "$kits\*\um\x86\kernel32.lib" -ErrorAction SilentlyContinue)) {
    throw 'Missing Windows SDK x86 libraries.'
}
foreach ($relative in @('inc\GCOMM.H', 'inc\MAJORBBS.H', 'lib\importlibs\WGSERVER_LIB.LIB', 'lib\importlibs\GALGSBL_LIB.LIB')) {
    if (!(Test-Path (Join-Path $SdkRoot $relative))) { throw "Missing official SDK dependency: $relative" }
}
$sdkCommit = & git -C $SdkRoot rev-parse HEAD
if ($LASTEXITCODE -ne 0) { throw 'SDK must be an official Git checkout with recorded revision.' }
[pscustomobject]@{
    Computer = $env:COMPUTERNAME
    VisualStudio = $vs
    MSBuild = $msbuild
    CompilerX86 = $cl.FullName
    SdkRoot = (Resolve-Path $SdkRoot).Path
    SdkCommit = $sdkCommit
    TestBoardRoot = $TestBoardRoot
}
if ($TestBoardRoot) {
    if (!(Test-Path $TestBoardRoot -PathType Container)) { throw 'Test board directory does not exist.' }
    Get-ChildItem $TestBoardRoot -File | Where-Object { $_.Extension -in '.exe', '.dll', '.mdf' } | Select-Object Name
    Write-Warning 'Files alone do not establish v10 version, isolation, listener binding, or license validity. Verify these before installation.'
} else {
    Write-Warning 'No isolated v10 test board path supplied; board inspection remains blocked.'
}
