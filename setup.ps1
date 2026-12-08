<#
Set up this tool on a Windows PC, and the TalTech cluster with it: one run, from
wherever you start. Docs: docs/getting-started/setup.md

With nothing installed yet (no Git, no code), in PowerShell:

  irm https://raw.githubusercontent.com/KevinRapo/MARLEM-Studio/marlem-studio/setup.ps1 | iex

With options, e.g. this PC only:

  & ([scriptblock]::Create((irm https://raw.githubusercontent.com/KevinRapo/MARLEM-Studio/marlem-studio/setup.ps1))) -LocalOnly

In a clone (git clone), from its folder:

  powershell -ExecutionPolicy Bypass -File .\setup.ps1

  -LocalOnly       this PC only: no SSH, no cluster
  -User <name>     your TalTech user name (asked when needed)
  -Account <acc>   the SLURM billing account (asked when needed)
  -SshHost <name>  the cluster's SSH alias in ~/.ssh/config (default taltech)
  -Folder <name>   the checkout's folder here and on the cluster (default marlem-studio):
                   a new name makes a new instance on both, next to the existing one
  -Branch <name>   the branch to clone (default marlem-studio)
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
    [string]$Folder,
    [string]$Branch,
    [switch]$SkipTests
)

# Everything runs inside this block: started with `irm | iex`, it leaves no
# variables or functions behind in the PowerShell window.
& {

$RepoUrl = "https://github.com/KevinRapo/MARLEM-Studio.git"
$DefaultFolder = "marlem-studio"    # the runner's default cluster checkout is ~/marlem-studio
$FolderGiven = [bool]$Folder                     # without -Folder, step 1 asks
if (-not $Folder) { $Folder = $DefaultFolder }   # the cluster's checkout has the same name
if (-not $Branch) { $Branch = "marlem-studio" }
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

# A folder name that is also safe as the cluster's ~/<name>: no spaces, no . or .., no path.
function Test-FolderName([string]$Name) { $Name -match "^[A-Za-z0-9_][A-Za-z0-9_.-]*$" }

# git in another folder; a failure stops the run (empty output must never read as "0" or "clean").
function Get-GitOutput([string]$Dir, [string[]]$GitArgs) {
    $out = & git -C $Dir @GitArgs
    if ($LASTEXITCODE) { Fail "git $($GitArgs -join ' ') failed in $Dir (above)." }
    return ("$out").Trim()
}

# A repository address in one form: https, no .git, lower case.
function Get-RepoId([string]$Url) {
    ($Url.Trim() -replace "^git@github\.com:", "https://github.com/" -replace "\.git$", "" -replace "/$", "").ToLower()
}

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

function Find-Uv {
    $command = Get-Command uv -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($command) { return $command.Source }
    foreach ($exe in "$env:USERPROFILE\.local\bin\uv.exe", "$env:LOCALAPPDATA\Microsoft\WinGet\Links\uv.exe",
                     "$env:USERPROFILE\.cargo\bin\uv.exe") {
        if (Test-Path $exe) { return $exe }
    }
    return $null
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
    # Your own clone: that copy as it is, no pull (you chose the copy and its version).
    $Root = $here
    Say "this checkout: $Root"
} elseif ($fromFile) {
    # A copy outside a git checkout (e.g. a ZIP download): it could not pull updates.
    Fail "This setup.ps1 is not in a git checkout. Use the one-liner, or 'git clone' the repository and run it there (docs/getting-started/setup.md)."
} else {
    # The one-liner: this script is the latest. It clones, or brings an existing copy up
    # to date when that is safe, and then finishes the setup in that copy, in this run:
    # the script and the code it works on are the same version.
    if (-not (Test-Command git)) {
        Install-WithWinget "Git.Git" "Git"
        if (-not (Test-Command git)) { Fail "Git is installed but not found yet: open a new PowerShell window." }
    }
    if (-not (Test-FolderName $Folder)) { Fail "-Folder '$Folder' is not a plain folder name (letters, digits, _ . -; no spaces, no path)." }
    # The place is this window's folder. The folder name is asked only when that folder
    # holds one already: a new name then makes a separate copy, here and on the cluster.
    $target = Join-Path $here $Folder
    if (-not $FolderGiven -and (Test-Path $target)) {
        $isCheckout = Test-Path (Join-Path $target ".git")
        $what = if ($isCheckout) { "a copy of the code, on branch $("$(git -C $target rev-parse --abbrev-ref HEAD)".Trim())" } else { "not a copy of the code" }
        Say "$target exists already ($what)."
        Say "A folder name not used yet makes a separate copy, here and on the cluster, next to it."
        $prompt = if ($isCheckout) { "New folder name, or press Enter to update and use the existing copy" } else { "New folder name" }
        $answer = Ask $prompt
        if ($answer) {
            if (-not (Test-FolderName $answer)) { Fail "'$answer' is not a plain folder name (letters, digits, _ . -; no spaces, no path)." }
            $Folder = $answer
            $target = Join-Path $here $Folder
        }
    }

    if (Test-Path (Join-Path $target ".git")) {
        # An existing copy: updated only by a fast-forward of a clean copy on $Branch;
        # anything else that leaves it behind stops, so the script never runs on older code.
        $origin = Get-GitOutput $target @("remote", "get-url", "origin")
        if ((Get-RepoId $origin) -ne (Get-RepoId $RepoUrl)) {
            Fail "$target is a copy of $origin, not of $RepoUrl. Choose a new folder name, or run that copy's own setup.ps1 there."
        }
        $onBranch = Get-GitOutput $target @("rev-parse", "--abbrev-ref", "HEAD")
        if ($onBranch -ne $Branch) {
            $where = if ($onBranch -eq "HEAD") { "is not on a branch (detached)" } else { "is on branch $onBranch" }
            Fail "$target $where, not on $Branch. Choose a new folder name, or switch it yourself (git switch $Branch)."
        }
        git -C $target fetch --quiet origin $Branch
        if ($LASTEXITCODE) { Fail "git fetch failed (above): the existing copy could not be checked against GitHub." }
        $behind = [int](Get-GitOutput $target @("rev-list", "--count", "HEAD..FETCH_HEAD"))
        $ahead = [int](Get-GitOutput $target @("rev-list", "--count", "FETCH_HEAD..HEAD"))
        $at = Get-GitOutput $target @("log", "-1", "--format=%h")
        if ($behind -eq 0) {
            $own = if ($ahead) { ", with $ahead commit(s) of your own" } else { "" }
            Say "updating: up to date with GitHub (at $at$own), used as it is"
        } elseif (Get-GitOutput $target @("status", "--porcelain", "--untracked-files=no")) {
            Fail "$target is $behind commit(s) behind and has uncommitted changes, so it cannot be updated safely. Commit them, or choose a new folder name for a separate copy."
        } elseif ($ahead) {
            Fail "$target is $behind commit(s) behind and has $ahead of its own (diverged), so it cannot be updated safely. Bring it together yourself, or choose a new folder name for a separate copy."
        } else {
            Say "updating: $behind commit(s) behind, no local changes: git pull --ff-only"
            git -C $target merge --ff-only FETCH_HEAD
            if ($LASTEXITCODE) { Fail "The update failed (above)." }
            Say "now at $(Get-GitOutput $target @("log", "-1", "--format=%h"))"
        }
    } elseif (Test-Path $target) {
        Fail "$target exists but is not a copy of the code: choose another folder name, or move it away."
    } else {
        Say "The code goes into $target, in the folder this window is in."
        Say "(Another place: stop here with Ctrl+C, go there with cd, and start the setup again.)"
        git clone -b $Branch $RepoUrl $target
        if ($LASTEXITCODE) { Fail "git clone failed (above)." }
    }
    $Root = $target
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

$gitAsked = $false
foreach ($pair in @(@("user.name", "Your name"), @("user.email", "Your e-mail"))) {
    $current = git config --get $pair[0]
    if ($current) {
        Say "git $($pair[0]): $current"
    } else {
        if (-not $gitAsked) {
            Say "git records a name and e-mail with each commit you make (kept on this PC until you push)."
            $gitAsked = $true
        }
        $value = Ask $pair[1]
        if ($value) { git config --global $pair[0] $value }
    }
}

$envCreated = -not (Test-Path $EnvFile)
if ($envCreated) { Copy-Item (Join-Path $Root ".env.example") $EnvFile }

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
        Write-Host ""
        Say "Training can run on TalTech's HPC cluster. That needs HPC access for your Uni-ID,"
        Say "the name you log in to TalTech services with. Without it everything runs on this"
        Say "PC, and the cluster can be added later by running the setup again."
        $User = Ask "Your Uni-ID, or press Enter to skip the cluster (this PC only)"
        $Cluster = [bool]$User
    }
}

$removeHelpers = @()
if ($Cluster -and -not (Test-FolderName (Split-Path $Root -Leaf))) {
    Fail "This copy's folder name, '$(Split-Path $Root -Leaf)', is also the cluster's checkout (~/<name>): it must be letters, digits, _ . - (no spaces). Rename the folder, or use -LocalOnly."
}
if ($Cluster) {
    if (-not $Account) { $Account = Get-DotEnv "MARLEM_SLURM_ACCOUNT" }
    if (-not $Account) {
        Write-Host ""
        Say "Cluster time is billed to a SLURM account. This is not a login: it is either your"
        Say "own, user_<uni-id>, or your research group's, project_<name>, from your supervisor."
        $Account = Ask "Billing account, or press Enter if you do not know it yet (add it to .env later)"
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

$installCode = $false
if (-not (Find-Code)) {
    Write-Host ""
    Say "VS Code is the editor the guide uses; it is not installed."
    $installCode = Confirm-Choice "Install it, with its Python and Jupyter extensions?"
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
    Say "PowerShell scripts allowed for you (RemoteSigned, was $policy): 'hpc' and .venv's activation can run"
}

$Uv = Find-Uv
if (-not $Uv) {
    Install-WithWinget "astral-sh.uv" "uv"
    $Uv = Find-Uv
    if (-not $Uv) { Fail "uv is installed but not found: open a new PowerShell window." }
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
Say "$(& $Uv --version)"
Say "VS Code: $(if ($Code) { 'present' } else { 'not installed' })"

# --------------------------------------------------------------------------------------
# 4  The connection to the cluster
# --------------------------------------------------------------------------------------

if ($Cluster) {
    Step "4  Connection to the TalTech cluster"
    $key = Join-Path $sshDir "id_ed25519"

    $aliasAdded = $false
    if ($hasAlias) {
        Say "SSH alias '$HostAlias': present"
    } else {
        New-Item -ItemType Directory -Force $sshDir | Out-Null
        $block = "Host $HostAlias`n    HostName $ClusterHost`n    User $User`n    IdentityFile ~/.ssh/id_ed25519`n    ServerAliveInterval 60`n"
        $before = if (Test-Path $sshConfig) { [IO.File]::ReadAllText($sshConfig).TrimEnd() + "`n`n" } else { "" }
        Write-TextFile $sshConfig ($before + $block)
        $aliasAdded = $true
        Say "SSH alias '$HostAlias' added: $User@$ClusterHost"
    }

    $problem = ""
    if (-not (Test-Port $ClusterHost 22)) {
        $problem = "$ClusterHost does not answer on port 22. From abroad, or outside Estonia's major internet providers, connect TalTech's FortiVPN first."
    } elseif (Test-KeyLogin) {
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
        if (Test-KeyLogin) {
            Say "key login: works"
        } else {
            $problem = "Key login still fails: no HPC access for this Uni-ID yet, or a wrong password. Try 'ssh $HostAlias' by hand. A key with a passphrase needs the ssh-agent service (Get-Service ssh-agent)."
        }
    }

    # No connection: go on with this PC only, or stop to fix it. An alias this run added
    # is removed, or the next run would take it as "cluster: yes" without asking.
    if ($problem) {
        Write-Host ""
        Write-Host "   $problem" -ForegroundColor Yellow
        if (-not (Confirm-Choice "Go on without the cluster, this PC only? (No: stop here, fix it, run the setup again)")) {
            Fail $problem
        }
        if ($aliasAdded) {
            $text = [IO.File]::ReadAllText($sshConfig).Replace($block, "").TrimEnd()
            if ($text) { Write-TextFile $sshConfig ($text + "`n") } else { Remove-Item $sshConfig }
            Say "SSH alias '$HostAlias' removed."
        }
        $Cluster = $false
        $Notes.Add("The cluster was left out ($problem) Run the setup again to add it.")
    }
}

# --------------------------------------------------------------------------------------
# 5  Build: this PC and the cluster, side by side
# --------------------------------------------------------------------------------------

Step "5  Build (nothing more to answer: a few minutes the first time, mostly downloads)"
if ($envCreated) { Say ".env created from .env.example (this checkout's settings)" }

# The cluster builds in the background while this PC builds its environment.
$clusterJob = $null
if ($Cluster) {
    if ($DefaultFolder -ne (Split-Path $Root -Leaf)) {
        # hpc and git pullc use the cluster folder of the same name by themselves; the
        # runner's default is ~/marlem-studio, so it needs this key.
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

# uv sync builds .venv to match uv.lock, Python 3.12 included, and brings an existing
# one up to date: a few minutes the first time (mostly torch), seconds afterwards.
Say "this PC: the environment in .venv (uv sync)"
$env:VIRTUAL_ENV = $null   # an environment active in this window is not the project's
& $Uv sync --project $Root
if ($LASTEXITCODE) { Fail "uv sync failed (above)." }
$Python = Join-Path $Root ".venv\Scripts\python.exe"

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
    Get-Content $clusterLog | Where-Object { $_.Trim() } | ForEach-Object { Say "cluster | $_" }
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
Say "- restart VS Code fully (it reads PATH at start) and open ${Root}, which uses the project's .venv;"
Say "- the Studio: 'uv run python run_studio.py' (http://localhost:8091);"
if ($Cluster) {
    $port = Get-DotEnv "MARLEM_JUPYTER_PORT"
    if (-not $port) { $port = "9437" }
    Say "- from abroad, or outside Estonia's major internet providers: TalTech's FortiVPN first, for 'hpc', 'git pushc' and cluster runs;"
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
