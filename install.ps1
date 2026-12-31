# Installs or updates Infinite radio on Windows, with everything it needs (about 18 GB). In PowerShell:
#   irm https://github.com/Dirvann/infinite-radio/releases/latest/download/install.ps1 | iex
# $env:RADIO_FOLDER chooses the folder (normally infinite-radio in your user folder), $env:RADIO_VERSION a version such as v1.0.0.
function Install-InfiniteRadio {
    $repo = if ($env:RADIO_REPO) { $env:RADIO_REPO } else { "https://github.com/Dirvann/infinite-radio.git" }
    $folder = if ($env:RADIO_FOLDER) { $env:RADIO_FOLDER } else { Join-Path $HOME "infinite-radio" }
    $programs = [ordered]@{ git = "Git.Git"; ffmpeg = "Gyan.FFmpeg"; uv = "astral-sh.uv" }
    foreach ($name in $programs.Keys) {
        if (Get-Command $name -ErrorAction SilentlyContinue) { continue }
        if (-not (Get-Command winget -ErrorAction SilentlyContinue)) { Write-Host "Install $name first, then run this again."; return }
        Write-Host "Installing $name"
        winget install --id $programs[$name] --exact --source winget --accept-package-agreements --accept-source-agreements
        $env:Path = [Environment]::GetEnvironmentVariable("Path", "Machine") + ";" + [Environment]::GetEnvironmentVariable("Path", "User")
        if (-not (Get-Command $name -ErrorAction SilentlyContinue)) { Write-Host "Open a new terminal and run this again, so it finds $name."; return }
    }
    $version = $env:RADIO_VERSION
    if (-not $version) { $version = (git ls-remote --tags --refs --sort=-v:refname $repo "v*" | Select-Object -First 1) -replace ".*/", "" }
    if (-not $version) { Write-Host "I couldn't find a version to install. Is there an internet connection?"; return }
    Write-Host "Infinite radio $version, in $folder"
    if (Test-Path (Join-Path $folder ".git")) { git -C $folder fetch -q --tags origin } else { git clone -q $repo $folder }
    if ($LASTEXITCODE) { Write-Host "Getting the radio didn't work, see above."; return }
    git -C $folder -c advice.detachedHead=false checkout -q $version
    if ($LASTEXITCODE) { Write-Host "Changing to $version didn't work, see above."; return }
    & (Join-Path $folder "setup.cmd")
    if ($LASTEXITCODE -eq 0) { Write-Host "The radio is in $folder" }
}
Install-InfiniteRadio
