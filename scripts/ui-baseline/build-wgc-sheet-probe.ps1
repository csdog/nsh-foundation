param([switch]$DesktopDuplicationSmoke)

$ErrorActionPreference = "Stop"
$root = Resolve-Path (Join-Path $PSScriptRoot "../..")
$output = Join-Path $root "target/wgc-sheet-probe"
New-Item -ItemType Directory -Force -Path $output | Out-Null

$vswhere = Join-Path ${env:ProgramFiles(x86)} "Microsoft Visual Studio/Installer/vswhere.exe"
$installation = & $vswhere -latest -products "*" -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath
if ($LASTEXITCODE -ne 0 -or -not $installation) {
    throw "The Visual Studio x64 C++ toolchain is unavailable"
}
Import-Module (Join-Path $installation "Common7/Tools/Microsoft.VisualStudio.DevShell.dll")
Enter-VsDevShell -VsInstallPath $installation -SkipAutomaticLocation -DevCmdArguments "-arch=amd64 -host_arch=amd64"
if (-not $env:WindowsSdkDir -or -not $env:WindowsSDKVersion) {
    throw "MSVC did not select a Windows SDK"
}
$sdk = Join-Path $env:WindowsSdkDir ("Include/" + $env:WindowsSDKVersion.TrimEnd("\"))
foreach ($header in @("cppwinrt/winrt/Windows.Graphics.Capture.h", "um/windows.graphics.capture.interop.h")) {
    if (-not (Test-Path (Join-Path $sdk $header))) {
        throw "Missing Windows SDK header: $header"
    }
}

Push-Location $output
try {
    & cl.exe /nologo /std:c++20 /EHsc /O2 /W4 (Join-Path $PSScriptRoot "wgc-sheet-probe.cpp") /Fe:wgc-sheet-probe.exe /link d3d11.lib windowsapp.lib dwmapi.lib user32.lib
    if ($LASTEXITCODE -ne 0) { throw "WGC probe compilation failed" }
    if ($DesktopDuplicationSmoke) {
        & cl.exe /nologo /std:c++20 /EHsc /O2 /W4 (Join-Path $PSScriptRoot "wgc-desktop-duplication-smoke.cpp") /Fe:nsh-desktop-duplication-smoke.exe /link d3d11.lib dxgi.lib windowsapp.lib user32.lib
        if ($LASTEXITCODE -ne 0) {
            Remove-Item -Force "nsh-desktop-duplication-smoke.exe" -ErrorAction SilentlyContinue
            Write-Warning "Desktop Duplication smoke compilation failed. WGC capture can still run."
        }
    }
}
finally {
    Pop-Location
}
