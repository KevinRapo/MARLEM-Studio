<#
Set up this tool on a Windows PC, and the TalTech cluster with it: one run, from
wherever you start. Docs: docs/getting-started/setup.md

With nothing installed yet (no Git, no code), in PowerShell:

  irm https://raw.githubusercontent.com/KevinRapo/MARLEM-Studio/marlem-studio/setup.ps1 | iex

With options, e.g. this PC only:

  & ([scriptblock]::Create((irm https://raw.githubusercontent.com/KevinRapo/MARLEM-Studio/marlem-studio/setup.ps1))) -LocalOnly

In a clone, or an unzipped download, from its folder:

  powershell -ExecutionPolicy Bypass -File .\setup.ps1

  -LocalOnly       this PC only: no SSH, no cluster
  -User <name>     your TalTech user name (asked when needed)
  -Account <acc>   the SLURM billing account (asked when needed)
  -SshHost <name>  the cluster's SSH alias in ~/.ssh/config (default taltech)
  -Update          also update an existing environment from environment.yml
  -SkipTests       skip the market tests

The questions come first. After them, and your TalTech password once, the run
needs nothing from you. Every step checks first and skips what is already done:
run it again at any time, for example once you have a TalTech account.
#>
param(
    [switch]$LocalOnly,
    [string]$User,
    [string]$Account,
    [string]$SshHost,
    [switch]$Update,
    [switch]$SkipTests
)

# Everything runs inside this block: started with `irm | iex`, it leaves no
# variables or functions behind in the PowerShell window.
& {

$RepoUrl = "https://github.com/KevinRapo/MARLEM-Studio.git"
$Branch = "marlem-studio"
$Folder = "marlem-studio"                 # the cluster's checkout has the same name
$HostAlias = "taltech"                # MARLEM_SSH_HOST's default; -SshHost or the setting wins (step 2)
$ClusterHost = "base.hpc.taltech.ee"
$Extensions = @("ms-python.python", "ms-toolsai.jupyter")
$Notes = New-Object System.Collections.Generic.List[string]

# --------------------------------------------------------------------------------------
# Helpers: messages, questions, files
# --------------------------------------------------------------------------------------

function Step([string]$Text) { Write-Host ""; Write-Host "== $Text" -ForegroundColor Cyan }
function Say([string]$Text) { Write-Host "   $Text" }
function Ask([string]$Question) { "$(Read-Host "   $Question")".Trim() }
function Confirm-Choice([string]$Question, [bool]$Default = $true) {
    $answer = Ask "$Question $(if ($Default) { '[Y/n]' } else { '[y/N]' })"
    if (-not $answer) { return $Default }
    return $answer -match "^y"
}

# Stops the run without closing the window (`exit` would, under `irm | iex`).
function Fail([string]$Text) {
    Write-Host ""
    Write-Host "   $Text" -ForegroundColor Red
    Write-Host "   Fix this and run the setup again: finished steps are skipped." -ForegroundColor Red
    throw "SETUP-STOPPED"
}

# Text files as core/settings.py and OpenSSH read them: UTF-8 without BOM, LF.
function Write-TextFile([string]$Path, [string]$Text) {
    [IO.File]::WriteAllText($Path, $Text.Replace("`r`n", "`n"), (New-Object Text.UTF8Encoding $false))
}

# .env: one KEY=VALUE per line; commented keys show their default.
function Get-DotEnv([string]$Key) {
    if (-not (Test-Path $EnvFile)) { return "" }
    foreach ($line in Get-Content $EnvFile) {
        if ($line -match "^\s*$Key\s*=\s*(.*)$") { return $Matches[1].Trim().Trim('"').Trim("'") }
    }
    return ""
}
function Set-DotEnv([string]$Key, [string]$Value) {
    $text = [IO.File]::ReadAllText($EnvFile)
    $line = [regex]"(?m)^#?\s*$Key\s*=.*$"
    if ($line.IsMatch($text)) { $text = $line.Replace($text, "$Key=$Value", 1) }
    else { $text = $text.TrimEnd() + "`n$Key=$Value`n" }
    Write-TextFile $EnvFile $text
}

# --------------------------------------------------------------------------------------
# Helpers: finding and installing tools
# --------------------------------------------------------------------------------------

function Test-Command([string]$Name) { [bool](Get-Command $Name -ErrorAction SilentlyContinue) }

# What an installer added to PATH, without opening a new window.
function Update-SessionPath {
    $env:Path = [Environment]::GetEnvironmentVariable("Path", "Machine") + ";" +
                [Environment]::GetEnvironmentVariable("Path", "User")
}

function Install-WithWinget([string]$Id, [string]$Name) {
    if (-not (Test-Command winget)) {
        Fail "$Name is missing and winget is not available: install $Name by hand."
    }
    Say "installing $Name with winget (Windows may ask you to allow it)"
    winget install --id $Id -e --source winget --accept-source-agreements --accept-package-agreements
    Update-SessionPath
}

function Find-Conda {
    $command = Get-Command conda -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($command) { return $command.Source }
    foreach ($base in "$env:USERPROFILE\miniforge3", "$env:USERPROFILE\miniconda3",
                      "$env:USERPROFILE\anaconda3", "$env:LOCALAPPDATA\miniforge3",
                      "$env:LOCALAPPDATA\miniconda3", "$env:ProgramData\miniforge3",
                      "$env:ProgramData\miniconda3", "$env:ProgramData\anaconda3") {
        $exe = Join-Path $base "Scripts\conda.exe"
        if (Test-Path $exe) { return $exe }
    }
    # Anywhere else: the folder its installer registered with Windows.
    $keys = "HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\*",
            "HKLM:\Software\Microsoft\Windows\CurrentVersion\Uninstall\*",
            "HKLM:\Software\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall\*"
    $entries = Get-ItemProperty $keys -ErrorAction SilentlyContinue |
               Where-Object { "$($_.DisplayName)" -match "^(Miniforge|Miniconda|Anaconda)" }
    foreach ($entry in $entries) {
        $base = "$($entry.InstallLocation)"
        if (-not $base -and "$($entry.UninstallString)" -match '^"?(.+?\\)[^\\]+\.exe') { $base = $Matches[1] }
        if ($base) {
            $exe = Join-Path $base.Trim('"') "Scripts\conda.exe"
            if (Test-Path $exe) { return $exe }
        }
    }
    return $null
}

function Find-MarlemEnv([string]$Conda) {
    $envs = (& $Conda env list --json | Out-String | ConvertFrom-Json).envs
    return $envs | Where-Object { (Split-Path $_ -Leaf) -eq "marlem" } | Select-Object -First 1
}

function Find-Code {
    $command = Get-Command code -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($command) { return $command.Source }
    foreach ($exe in "$env:LOCALAPPDATA\Programs\Microsoft VS Code\bin\code.cmd",
                     "$env:ProgramFiles\Microsoft VS Code\bin\code.cmd") {
        if (Test-Path $exe) { return $exe }
    }
    return $null
}

# --------------------------------------------------------------------------------------
# Helpers: SSH
# --------------------------------------------------------------------------------------

# The User line of the `taltech` block in ~/.ssh/config, or "" (no such block: $null).
function Get-SshUser([string]$Path) {
    if (-not (Test-Path $Path)) { return $null }
    $inBlock = $false
    $found = $null
    foreach ($line in Get-Content $Path) {
        if ($line -match "^\s*Host\s+(.+)$") {
            $inBlock = @($Matches[1].Trim() -split "\s+") -contains $HostAlias
            if ($inBlock -and $null -eq $found) { $found = "" }
            continue
        }
        if ($inBlock -and $line -match "^\s*User\s+(\S+)") { return $Matches[1] }
    }
    return $found
}

# The first alias in ~/.ssh/config whose HostName is the cluster's, or "": an account
# set up before this tool, under a name of its own.
function Find-ClusterAlias([string]$Path) {
    if (-not (Test-Path $Path)) { return "" }
    $aliases = @()
    foreach ($line in Get-Content $Path) {
        if ($line -match "^\s*Host\s+(.+)$") { $aliases = @($Matches[1].Trim() -split "\s+" | Where-Object { $_ -notmatch "[*?]" }) }
        elseif ($line -match "^\s*HostName\s+(\S+)" -and $Matches[1] -eq $ClusterHost -and $aliases) { return $aliases[0] }
    }
    return ""
}

# True when the host accepts a connection on the port within 5 s. (Not
# Test-NetConnection: its progress box ignores $ProgressPreference set here, as
# preference variables do not reach into module functions, and draws over the output.)
function Test-Port([string]$Name, [int]$Port) {
    $client = New-Object Net.Sockets.TcpClient
    try { return $client.ConnectAsync($Name, $Port).Wait(5000) -and $client.Connected }
    catch { return $false }
    finally { $client.Dispose() }
}

# True when the cluster answers without a password (key login, known host key).
function Test-KeyLogin {
    $null = ssh -o BatchMode=yes -o ConnectTimeout=15 $HostAlias true 2>$null
    return $LASTEXITCODE -eq 0
}

try {

# --------------------------------------------------------------------------------------
# 1  The code
# --------------------------------------------------------------------------------------

Step "1  The code"
$fromFile = [bool]$PSCommandPath
$here = if ($fromFile) { $PSScriptRoot } else { (Get-Location).Path }

if ($fromFile -and (Test-Path (Join-Path $here ".git"))) {
    $Root = $here
    Say "this checkout: $Root"
} else {
    # Started from the web or from an unzipped download: get a real checkout (a
    # ZIP has no git history, so it cannot pull updates), then go on from there.
    if (-not (Test-Command git)) {
        Install-WithWinget "Git.Git" "Git"
        if (-not (Test-Command git)) { Fail "Git is installed but not found yet: open a new PowerShell window." }
    }
    $parent = if ($fromFile) { Split-Path $here -Parent } else { $here }
    $target = Join-Path $parent $Folder

    if (Test-Path (Join-Path $target ".git")) {
        Say "using the existing checkout $target"
    } elseif (Test-Path $target) {
        Fail "$target exists but is not a git checkout: move it away first."
    } else {
        if (-not (Confirm-Choice "Put the code in $target ?")) {
            Fail "Start the setup from the folder that should hold $Folder."
        }
        git clone -b $Branch $RepoUrl $target
        if ($LASTEXITCODE) { Fail "git clone failed (above)." }
    }
    if ($fromFile) { Say "The unzipped folder $here is no longer needed: the code is in $target." }

    $forward = @()
    if ($LocalOnly) { $forward += "-LocalOnly" }
    if ($User) { $forward += @("-User", $User) }
    if ($Account) { $forward += @("-Account", $Account) }
    if ($SshHost) { $forward += @("-SshHost", $SshHost) }
    if ($Update) { $forward += "-Update" }
    if ($SkipTests) { $forward += "-SkipTests" }
    Say "continuing with $target\setup.ps1"
    & powershell -NoProfile -ExecutionPolicy Bypass -File (Join-Path $target "setup.ps1") @forward
    return
}

Set-Location $Root
$EnvFile = Join-Path $Root ".env"
$sshDir = Join-Path $HOME ".ssh"
$sshConfig = Join-Path $sshDir "config"
$hpcDir = Join-Path $Root "hpc"

# --------------------------------------------------------------------------------------
# 2  Questions, all at once
# --------------------------------------------------------------------------------------

Step "2  Questions (all of them now; the rest runs by itself)"

foreach ($pair in @(@("user.name", "Your name"), @("user.email", "Your e-mail"))) {
    $current = git config --get $pair[0]
    if ($current) {
        Say "git $($pair[0]): $current"
    } else {
        $value = Ask "$($pair[1]) for git commits"
        if ($value) { git config --global $pair[0] $value }
    }
}

if (-not (Test-Path $EnvFile)) {
    Copy-Item (Join-Path $Root ".env.example") $EnvFile
    Say ".env created from .env.example"
}

# The cluster's SSH alias: -SshHost, written to .env so hpc, the runner and the git
# aliases use it too; else MARLEM_SSH_HOST from the environment or .env; else "taltech".
if ($SshHost) {
    if ($SshHost -notmatch "^[A-Za-z0-9_.-]+$") { Fail "'$SshHost' does not look like an SSH alias." }
    $HostAlias = $SshHost
    if ($SshHost -ne (Get-DotEnv "MARLEM_SSH_HOST")) {
        Set-DotEnv "MARLEM_SSH_HOST" $SshHost
        Say "MARLEM_SSH_HOST=$SshHost in .env"
    }
} else {
    $alias = [Environment]::GetEnvironmentVariable("MARLEM_SSH_HOST")
    if (-not $alias) { $alias = Get-DotEnv "MARLEM_SSH_HOST" }
    if ($alias) { $HostAlias = $alias }

    # No setting and no `taltech` alias, but one of your own for the cluster: use it.
    $own = Find-ClusterAlias $sshConfig
    if (-not $alias -and -not $LocalOnly -and $null -eq (Get-SshUser $sshConfig) -and $own) {
        $HostAlias = $own
        Set-DotEnv "MARLEM_SSH_HOST" $own
        Say "your SSH alias '$own' for $ClusterHost is used (MARLEM_SSH_HOST=$own in .env)"
    }
}

# The cluster: from -User, from an existing `taltech` SSH alias, or asked.
$Cluster = $false
$sshUser = Get-SshUser $sshConfig
$hasAlias = $null -ne $sshUser
if (-not $LocalOnly) {
    if ($User) {
        $Cluster = $true
    } elseif ($hasAlias) {
        # An existing alias means the cluster is in use: no question, -LocalOnly opts out.
        $Cluster = $true
        $who = if ($sshUser) { ", as $sshUser" } else { "" }
        Say "TalTech cluster: yes$who (alias '$HostAlias' in ~/.ssh/config; -LocalOnly leaves it out)"
    } else {
        $User = Ask "Your TalTech HPC user name (Enter: no account yet, this PC only)"
        $Cluster = [bool]$User
    }
}

$removeHelpers = @()
if ($Cluster) {
    if (-not $Account) { $Account = Get-DotEnv "MARLEM_SLURM_ACCOUNT" }
    if (-not $Account) {
        $Account = Ask "SLURM billing account, e.g. user_<name> or project_<name> (Enter: none yet)"
    }
    if ($Account -and $Account -notmatch "^[A-Za-z0-9_.-]+$") { Fail "'$Account' does not look like a SLURM account." }
    if ($Account -and $Account -ne (Get-DotEnv "MARLEM_SLURM_ACCOUNT")) {
        Set-DotEnv "MARLEM_SLURM_ACCOUNT" $Account
        Say "MARLEM_SLURM_ACCOUNT=$Account in .env"
    }
    if (-not $Account) { $Notes.Add("No SLURM account yet: add MARLEM_SLURM_ACCOUNT to .env, here and in the cluster's checkout.") }

    # Another copy of the hpc helper on PATH would run instead of this checkout's.
    $userPath = @([Environment]::GetEnvironmentVariable("Path", "User") -split ";" | Where-Object { $_ })
    foreach ($entry in $userPath) {
        $isOther = $entry.TrimEnd("\") -ne $hpcDir -and
                   ((Test-Path (Join-Path $entry "hpc.ps1")) -or (Test-Path (Join-Path $entry "hpc.cmd")))
        if ($isOther) {
            if (Confirm-Choice "Another hpc helper is on PATH: $entry. Remove that entry?" $false) {
                $removeHelpers += $entry
            } else {
                $Notes.Add("'hpc' may run the copy in $entry, not this checkout's.")
            }
        }
    }
}

# Miniforge goes into the user folder; conda advises against paths with spaces or
# non-ASCII letters, and some packages fail there. Better to know before the build.
if (-not (Find-Conda) -and $env:USERPROFILE -match "[^\x21-\x7E]") {
    Say "Your user folder, $env:USERPROFILE, has a space or a non-ASCII letter: conda,"
    Say "installed there, may fail to build the environment."
    if (-not (Confirm-Choice "Continue anyway?" $false)) {
        Fail "Install Miniforge by hand into a plain folder such as C:\miniforge3 (https://conda-forge.org/download/), then run the setup again: it finds it."
    }
}

$installCode = $false
if (-not (Find-Code)) {
    $installCode = Confirm-Choice "VS Code is not installed. Install it, with the Python and Jupyter extensions?"
}

Say "That is all for now."

# --------------------------------------------------------------------------------------
# 3  Tools
# --------------------------------------------------------------------------------------

Step "3  Tools"

$policy = Get-ExecutionPolicy -Scope CurrentUser
if ("$policy" -notin "RemoteSigned", "Unrestricted", "Bypass") {
    # Run with -ExecutionPolicy Bypass, PowerShell reports the process scope as
    # overriding this one; the user setting is saved all the same.
    try { Set-ExecutionPolicy -Scope CurrentUser RemoteSigned -Force -ErrorAction Stop } catch { }
    Say "PowerShell scripts allowed for you (RemoteSigned, was $policy): 'hpc' and conda's hook can run"
}

$Conda = Find-Conda
if (-not $Conda) {
    Install-WithWinget "CondaForge.Miniforge3" "Miniforge"
    $Conda = Find-Conda
    if (-not $Conda) { Fail "Miniforge is installed but conda is not found: open a new PowerShell window." }
}
if (-not (Test-Command conda)) {
    & $Conda init powershell | Out-Null
    $Notes.Add("conda is set up for PowerShell: 'conda activate marlem' works in new windows.")
}

if ($installCode) { Install-WithWinget "Microsoft.VisualStudioCode" "VS Code" }
$Code = Find-Code
if ($Code) {
    $have = @(& $Code --list-extensions)
    foreach ($extension in $Extensions) {
        if ($have -notcontains $extension) { & $Code --install-extension $extension | Out-Null; Say "VS Code extension $extension added" }
    }
}

Say "$(git --version)"
Say "conda: $Conda"
Say "VS Code: $(if ($Code) { 'present' } else { 'not installed' })"

# --------------------------------------------------------------------------------------
# 4  The connection to the cluster
# --------------------------------------------------------------------------------------

if ($Cluster) {
    Step "4  Connection to the TalTech cluster"
    $key = Join-Path $sshDir "id_ed25519"

    if ($hasAlias) {
        Say "SSH alias '$HostAlias': present"
    } else {
        New-Item -ItemType Directory -Force $sshDir | Out-Null
        $block = "Host $HostAlias`n    HostName $ClusterHost`n    User $User`n    IdentityFile ~/.ssh/id_ed25519`n    ServerAliveInterval 60`n"
        $before = if (Test-Path $sshConfig) { [IO.File]::ReadAllText($sshConfig).TrimEnd() + "`n`n" } else { "" }
        Write-TextFile $sshConfig ($before + $block)
        Say "SSH alias '$HostAlias' added: $User@$ClusterHost"
    }

    if (-not (Test-Port $ClusterHost 22)) {
        Fail "$ClusterHost does not answer on port 22. Off campus: connect the TalTech VPN."
    }

    if (Test-KeyLogin) {
        Say "key login: works"
    } else {
        if (-not (Test-Path $key)) {
            # No passphrase: hpc, git pushc and the runner connect unattended.
            # Start-Process passes the empty "" through on every PowerShell version.
            Start-Process ssh-keygen -ArgumentList "-q -t ed25519 -f `"$key`" -N `"`" -C `"marlem@$env:COMPUTERNAME`"" -NoNewWindow -Wait
            Say "new SSH key $key"
        }
        Say "Adding the key on the cluster: answer 'yes' to a new host key, then your TalTech password, once."
        # Append the key unless it is there already; tr drops Windows' CR from the pipe.
        Get-Content "$key.pub" | ssh -o StrictHostKeyChecking=accept-new $HostAlias "umask 077; mkdir -p ~/.ssh; touch ~/.ssh/authorized_keys; tr -d '\r' | grep -vxFf ~/.ssh/authorized_keys >> ~/.ssh/authorized_keys || true"
        if (-not (Test-KeyLogin)) {
            Fail "Key login still fails. Try 'ssh $HostAlias' by hand. A key with a passphrase needs the ssh-agent service (Get-Service ssh-agent)."
        }
        Say "key login: works"
    }
}

# --------------------------------------------------------------------------------------
# 5  Build: this PC and the cluster, side by side
# --------------------------------------------------------------------------------------

Step "5  Build (nothing more to answer: about 25 minutes the first time)"

# The cluster builds in the background while this PC builds its environment.
$clusterJob = $null
if ($Cluster) {
    if ($Folder -ne (Split-Path $Root -Leaf)) {
        # hpc and git pushc use the cluster folder of the same name; the runner reads this key.
        Set-DotEnv "MARLEM_CLUSTER_REPO" "~/$(Split-Path $Root -Leaf)"
    }
    $url = "$(git remote get-url origin)".Trim() -replace "^git@github\.com:", "https://github.com/"
    $branchHere = "$(git rev-parse --abbrev-ref HEAD)".Trim()
    scp -q (Join-Path $hpcDir "cluster-setup.sh") "${HostAlias}:marlem-cluster-setup.sh"
    if ($LASTEXITCODE) { Fail "Copying hpc/cluster-setup.sh to the cluster failed." }
    $clusterLog = Join-Path $env:TEMP "marlem-cluster-setup.log"
    $remote = "bash ~/marlem-cluster-setup.sh '$Account' ~/$(Split-Path $Root -Leaf) '$url' '$branchHere'; s=`$?; rm -f ~/marlem-cluster-setup.sh; exit `$s"
    # -n: the background ssh must not read the keyboard while this window works.
    $clusterJob = Start-Process ssh -ArgumentList "-n -o BatchMode=yes $HostAlias `"$remote`"" `
        -RedirectStandardOutput $clusterLog -RedirectStandardError "$clusterLog.err" -NoNewWindow -PassThru
    $null = $clusterJob.Handle   # without this, ExitCode stays empty after the exit
    Say "cluster: building in the background"
}

$EnvPath = Find-MarlemEnv $Conda
if (-not $EnvPath) {
    Say "this PC: creating the 'marlem' environment (about 20 minutes, mostly downloads)"
    & $Conda env create -f environment.yml
    if ($LASTEXITCODE) { Fail "conda env create failed (above)." }
    $EnvPath = Find-MarlemEnv $Conda
} elseif ($Update) {
    & $Conda env update -f environment.yml
    if ($LASTEXITCODE) { Fail "conda env update failed (above)." }
} else {
    Say "this PC: environment 'marlem' present (-Update updates it)"
}
$Python = Join-Path $EnvPath "python.exe"

if ($Cluster) {
    $entries = @([Environment]::GetEnvironmentVariable("Path", "User") -split ";" |
                 Where-Object { $_ -and $removeHelpers -notcontains $_ })
    if (@($entries | ForEach-Object { $_.TrimEnd("\") }) -notcontains $hpcDir) { $entries += $hpcDir }
    [Environment]::SetEnvironmentVariable("Path", ($entries -join ";"), "User")
    Say "hpc helper on your PATH: $hpcDir"

    if (git config --get alias.pushc) {
        Say "git aliases pullc, pushc, shipc: present"
    } else {
        git config --local include.path (($Root -replace "\\", "/") + "/hpc/git-aliases.ini")
        Say "git aliases pullc, pushc, shipc: added (hpc/git-aliases.ini)"
    }
}

if ($SkipTests) {
    Say "market tests: skipped (-SkipTests)"
} else {
    Say "market tests (about a minute)"
    & $Python -m pytest tests/market -q
    if ($LASTEXITCODE) { $Notes.Add("The market tests failed (above): the local install needs a look.") }
}

$token = ""
if ($clusterJob) {
    if (-not $clusterJob.HasExited) { Say "waiting for the cluster" }
    $clusterJob.WaitForExit()
    Get-Content $clusterLog | ForEach-Object { Say "cluster | $_" }
    if ($clusterJob.ExitCode -ne 0) {
        Get-Content "$clusterLog.err" | Where-Object { $_ -notmatch "^tput" } | ForEach-Object { Say "cluster | $_" }
        Fail "The cluster setup stopped (above; log in $clusterLog)."
    }
    # The token only when this run created it: a later run does not print it again.
    if ((Get-Content $clusterLog -Raw) -match "Jupyter token[^\n]*\n\s*created") {
        $token = "$(ssh -o BatchMode=yes $HostAlias 'cat ~/.jupyter_token' 2>$null | Select-Object -Last 1)".Trim()
    }
}

# --------------------------------------------------------------------------------------
# 6  Done: what is left by hand
# --------------------------------------------------------------------------------------

Step "6  Done"
foreach ($note in $Notes) { Say "- $note" }
Say "Left to do by hand:"
Say "- restart VS Code fully (it reads PATH at start), open $Root and choose 'marlem' as the interpreter;"
Say "- the Studio: 'conda activate marlem', then 'python run_studio.py' (http://localhost:8091);"
if ($Cluster) {
    $port = Get-DotEnv "MARLEM_JUPYTER_PORT"
    if (-not $port) { $port = "9437" }
    Say "- off campus, connect the TalTech VPN before 'hpc', 'git pushc' or a cluster run;"
    Say "- notebooks on the cluster, once: 'hpc start', then in VS Code's kernel picker:"
    Say "  Select Another Kernel > Existing Jupyter Server > http://localhost:$port/?token=<token>"
    Say "  and name it 'TalTech'. The token is private: ssh $HostAlias `"cat ~/.jupyter_token`""
    if ($token) { Say "  (this run created it: $token)" }
} else {
    Say "- the cluster, once you have a TalTech account: run the setup again;"
}
Say "- then docs/getting-started/first-steps.md."

} catch {
    if ("$_" -ne "SETUP-STOPPED") { Write-Host "   $_" -ForegroundColor Red }
    if ($PSCommandPath) { exit 1 }
}
}
