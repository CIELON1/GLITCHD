param([string]$Python = 'python')
$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
function Run-Checked([string]$Program, [string[]]$Arguments) {
    & $Program @Arguments
    if ($LASTEXITCODE -ne 0) { throw "$Program failed: $LASTEXITCODE" }
}
Run-Checked $Python @('-c','import sys,struct; assert sys.platform=="win32" and sys.version_info[:2]==(3,12) and struct.calcsize("P")==8, "Python 3.12 x64 required"')
Run-Checked $Python @('-m','venv','.venv')
$py = Join-Path $PWD '.venv\Scripts\python.exe'
Run-Checked $py @('-m','pip','install','--disable-pip-version-check','-r','requirements.txt','pyinstaller>=6.11,<7')
Run-Checked $py @('-m','pip','check')
Run-Checked $py @('-m','py_compile','glitchd.py','dsp.py')
Run-Checked $py @('-m','PyInstaller','--noconfirm','--clean','--onedir','--windowed','--noupx','--name','GLITCHD','--icon','glitchd.ico','--add-data','glitchd.ico:.','--collect-all','pyaudiowpatch','--collect-all','dxcam','glitchd.py')
$exe = Join-Path $PWD 'dist\GLITCHD\GLITCHD.exe'
$report = Join-Path $PWD 'smoke-test.txt'
Remove-Item $report -ErrorAction SilentlyContinue
$process = Start-Process -FilePath $exe -ArgumentList @('--smoke-test', ('"'+$report+'"')) -PassThru
if (-not $process.WaitForExit(60000)) { $process.Kill(); throw 'Smoke test timed out' }
if (!(Test-Path $report) -or $process.ExitCode -ne 0 -or (Get-Content $report -Raw).Trim() -ne 'OK') { if (Test-Path $report) { Get-Content $report }; throw 'Packaged app smoke test failed' }
$iscc = @("${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe", "$env:ProgramFiles\Inno Setup 6\ISCC.exe", "${env:ProgramFiles(x86)}\Inno Setup 7\ISCC.exe", "$env:ProgramFiles\Inno Setup 7\ISCC.exe") | Where-Object { Test-Path $_ } | Select-Object -First 1
if (!$iscc) { $cmd = Get-Command ISCC.exe -ErrorAction SilentlyContinue; if ($cmd) { $iscc = $cmd.Source } }
if (!$iscc) { throw 'Inno Setup not found. Install from https://jrsoftware.org/isinfo.php' }
Run-Checked $iscc @('GLITCHD.iss')
$setup = Join-Path $PWD 'release\GLITCHD-Setup.exe'
if (!(Test-Path $setup)) { throw 'Installer not generated' }
$hash = Get-FileHash $setup -Algorithm SHA256
("{0}  GLITCHD-Setup.exe" -f $hash.Hash.ToLowerInvariant()) | Set-Content (Join-Path $PWD 'release\SHA256.txt') -Encoding ascii
Write-Host "Installer: $setup"
Write-Host 'Unsigned preview unless separately signed. Do not disable Smart App Control.'
