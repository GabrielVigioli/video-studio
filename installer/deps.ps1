# One install step of the Video Studio setup (ShortsStudio.iss runs it once per step, hidden).
# Every step skips what is already on the PC. Exit code 0 = ok. Log: <app>\logs\install.log
param([Parameter(Mandatory)][ValidateSet('python', 'webview', 'ffmpeg', 'ytdlp', 'claude', 'shortcuts', 'login', 'status')][string]$Step,
      [string]$Out)  # status: file that gets the account email
$ErrorActionPreference = 'Stop'
$App = Split-Path $PSScriptRoot -Parent
New-Item -ItemType Directory -Force (Join-Path $App 'logs') | Out-Null
Start-Transcript -Append -Path (Join-Path $App 'logs\install.log') | Out-Null
# the setup process started before the tools landed: read PATH fresh from the registry
$env:Path = [Environment]::GetEnvironmentVariable('Path', 'Machine') + ';' + [Environment]::GetEnvironmentVariable('Path', 'User') + ";$HOME\.local\bin"

function Find-Python {
    # python.exe 3.12+; skips the Microsoft Store stub in WindowsApps
    $c = @(Get-Command python.exe -All -ErrorAction SilentlyContinue | ForEach-Object Source) +
         @(Get-ChildItem "$env:LOCALAPPDATA\Programs\Python\Python3*\python.exe", "$env:ProgramFiles\Python3*\python.exe" -ErrorAction SilentlyContinue | ForEach-Object FullName)
    foreach ($p in $c | Where-Object { $_ -and $_ -notmatch 'WindowsApps' } | Select-Object -Unique) {
        & $p -c "import sys; sys.exit(sys.version_info < (3, 12))" 2>$null
        if ($LASTEXITCODE -eq 0) { return $p }
    }
}
function Find-Claude { (Get-Command claude -ErrorAction SilentlyContinue | Select-Object -First 1).Source }  # claude.exe (native) or claude.cmd (npm)
function Install-Winget($id) {
    if (-not (Get-Command winget.exe -ErrorAction SilentlyContinue)) { throw 'winget is missing: install "App Installer" from the Microsoft Store' }
    winget install -e --id $id --scope user --silent --accept-package-agreements --accept-source-agreements --disable-interactivity
    if ($LASTEXITCODE -ne 0) {  # some packages have no user scope
        winget install -e --id $id --silent --accept-package-agreements --accept-source-agreements --disable-interactivity
    }
    # -1978335189 = already installed / no newer version
    if ($LASTEXITCODE -ne 0 -and $LASTEXITCODE -ne -1978335189) { throw "winget $id failed ($LASTEXITCODE)" }
}

try {
    switch ($Step) {
        'python' { if (-not (Find-Python)) { Install-Winget 'Python.Python.3.13' } }
        'webview' {
            $py = Find-Python; if (-not $py) { throw 'Python not found' }
            & $py -m pip install --user --disable-pip-version-check --no-cache-dir -r (Join-Path $App 'requirements.txt')  # no cache: setup cannot follow a junctioned pip cache (WinError 448)
            if ($LASTEXITCODE -ne 0) { throw 'pip failed' }
        }
        'ffmpeg' { if (-not (Get-Command ffmpeg.exe -ErrorAction SilentlyContinue)) { Install-Winget 'Gyan.FFmpeg' } }
        'ytdlp' { if (-not (Get-Command yt-dlp.exe -ErrorAction SilentlyContinue)) { Install-Winget 'yt-dlp.yt-dlp' } }
        'claude' {
            if (-not (Find-Claude)) {
                Invoke-RestMethod https://claude.ai/install.ps1 | Invoke-Expression  # official Claude Code installer
                $env:Path += ";$HOME\.local\bin"
                if (-not (Find-Claude)) { throw 'Claude Code did not install' }
            }
        }
        'shortcuts' {
            $py = Find-Python; if (-not $py) { throw 'Python not found' }
            $pyw = Join-Path (Split-Path $py) 'pythonw.exe'
            $sh = New-Object -ComObject WScript.Shell
            foreach ($dir in [Environment]::GetFolderPath('Desktop'), [Environment]::GetFolderPath('Programs')) {
                Remove-Item (Join-Path $dir 'Shorts Studio.lnk') -ErrorAction SilentlyContinue  # the app's old name (before 1.2)
                $l = $sh.CreateShortcut((Join-Path $dir 'Video Studio.lnk'))
                $l.TargetPath = $pyw; $l.Arguments = 'app.py'; $l.WorkingDirectory = $App
                $l.IconLocation = (Join-Path $App 'ui\icon.ico') + ',0'; $l.Description = 'Video Studio'
                $l.Save()
            }
        }
        'login' {  # Claude subscription login: a small window shows the link, the browser opens on claude.ai
            $c = Find-Claude; if (-not $c) { throw 'Claude Code not found' }
            Start-Process $c -ArgumentList 'auth', 'login', '--claudeai' -WorkingDirectory $HOME
        }
        'status' {  # exit 0 = logged in; $Out gets the account email
            $c = Find-Claude; if (-not $c) { throw 'Claude Code not found' }
            $s = (& $c auth status --json 2>$null) -join "`n" | ConvertFrom-Json
            if (-not $s.loggedIn) { throw 'not logged in' }
            if ($Out) { Set-Content -Path $Out -Value ([string]$s.email) -Encoding Ascii -NoNewline }
        }
    }
    exit 0
} catch {
    Write-Output "STEP $Step FAILED: $_"
    exit 1
} finally { Stop-Transcript | Out-Null }
