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
    # --source winget: without it winget also asks the Microsoft Store, and one Store error stops the install (seen on a clean Windows)
    if (-not (Get-Command winget.exe -ErrorAction SilentlyContinue)) { throw 'winget is missing: install "App Installer" from the Microsoft Store' }
    winget install -e --id $id --source winget --scope user --silent --accept-package-agreements --accept-source-agreements --disable-interactivity
    if ($LASTEXITCODE -ne 0) {  # some packages have no user scope
        winget install -e --id $id --source winget --silent --accept-package-agreements --accept-source-agreements --disable-interactivity
    }
    # -1978335189 = already installed / no newer version
    if ($LASTEXITCODE -ne 0 -and $LASTEXITCODE -ne -1978335189) { throw "winget $id failed ($LASTEXITCODE)" }
}

function Install-Python {
    # python.org's own zip instead of its installer: Smart App Control on a new Windows 11 holds each MSI package for 2 minutes.
    # New version: take url and sha256 of "pythoncore-3.13-64" from https://www.python.org/ftp/python/index-windows.json
    $url = 'https://www.python.org/ftp/python/3.13.17/python-3.13.17-amd64.zip'
    $sha = 'b26ca4b4ee51e157836049934d2b8eabd55939be296f3130254251b6df96ec2f'
    $dir = "$env:LOCALAPPDATA\Programs\Python\Python313-VideoStudio"
    $zip = Join-Path $env:TEMP 'video-studio-python.zip'
    $ProgressPreference = 'SilentlyContinue'  # the progress bar makes the download many times slower
    Invoke-WebRequest $url -OutFile $zip -UseBasicParsing
    if ((Get-FileHash $zip -Algorithm SHA256).Hash -ne $sha) { Remove-Item $zip; throw 'Python download is damaged' }
    New-Item -ItemType Directory -Force $dir | Out-Null
    & "$env:SystemRoot\System32\tar.exe" -xf $zip -C $dir
    if ($LASTEXITCODE -ne 0) { throw 'Python did not unpack' }
    Remove-Item $zip
    & "$dir\python.exe" -m pip --version
    if ($LASTEXITCODE -ne 0) { throw 'Python does not run' }
    # first on the user's PATH, before the Microsoft Store stub; read raw so entries like %USERPROFILE% stay as they are
    $key = [Microsoft.Win32.Registry]::CurrentUser.OpenSubKey('Environment', $true)
    $old = [string]$key.GetValue('Path', '', 'DoNotExpandEnvironmentNames')
    if (($old -split ';') -notcontains $dir) { $key.SetValue('Path', "$dir;$dir\Scripts;$old", 'ExpandString') }
    $key.Close()
    [Environment]::SetEnvironmentVariable('VideoStudioSetup', $null, 'User')  # tells the open programs that PATH changed
}

try {
    switch ($Step) {
        'python' {
            if (-not (Find-Python)) {
                try { Install-Python } catch { Write-Output "zip: $_"; Install-Winget 'Python.Python.3.13' }
            }
        }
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
            # a double click on a downloaded style opens it in the app. For this user only; the uninstaller takes it out
            $classes = 'HKCU:\Software\Classes'
            foreach ($key in '.ssengine', 'VideoStudio.Style\DefaultIcon', 'VideoStudio.Style\shell\open\command') { New-Item -Force "$classes\$key" | Out-Null }
            Set-Item "$classes\.ssengine" 'VideoStudio.Style'
            Set-Item "$classes\VideoStudio.Style" 'Video Studio style'
            Set-Item "$classes\VideoStudio.Style\DefaultIcon" "$(Join-Path $App 'ui\icon.ico'),0"
            Set-Item "$classes\VideoStudio.Style\shell\open\command" "`"$pyw`" `"$(Join-Path $App 'app.py')`" `"%1`""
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
