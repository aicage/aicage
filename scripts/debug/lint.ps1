$ErrorActionPreference = "Stop"

function Get-RepositoryFile {
    Get-ChildItem -Path . -Recurse -Force -File |
        Where-Object {
            $_.FullName -notmatch '[\\/]\.git[\\/]' -and
            $_.FullName -notmatch '[\\/]\.venv[^\\/]*[\\/]'
        }
}

function Get-ShebangScript {
    param([string]$Shells)

    $pattern = "^#!.*[\\/\s](?:$Shells)(?:\s|`$)"
    Get-RepositoryFiles |
        Where-Object {
            $firstLine = Get-Content -LiteralPath $_.FullName -TotalCount 1
            $firstLine -match $pattern
        }
}

$repositoryFiles = @(Get-RepositoryFiles)
$shellScripts = @(
    $repositoryFiles |
        Where-Object { $_.Extension -in ".sh", ".bash" }
)
$shellcheckScripts = @(
    $shellScripts + (Get-ShebangScripts "sh|bash|dash|ksh|zsh") |
        Sort-Object -Property FullName -Unique
)
$batsScripts = @(
    $repositoryFiles |
        Where-Object { $_.Extension -eq ".bats" } |
        Sort-Object -Property FullName
)
$bashScripts = @(
    $shellScripts + (Get-ShebangScripts "sh|bash") |
        Sort-Object -Property FullName -Unique
)

function Invoke-Tool {
    param(
        [string]$Name,
        [scriptblock]$Command
    )

    & $Command
    if ($LASTEXITCODE -ne 0) {
        throw "$Name failed with exit code $LASTEXITCODE."
    }
}

# yamllint (YAML)
Write-Output "Validate YAML with yamllint"
Invoke-Tool "yamllint" { yamllint --config-file .github/linters/.yamllint . }

# pymarkdown (Markdown)
Write-Output "Validate Markdown with pymarkdown"
Invoke-Tool "pymarkdown" {
    pymarkdown --config .github/linters/.pymarkdown.json `
        scan `
        --recurse `
        --exclude "**/.venv*/**" `
        --exclude "**/.git/**" `
        .
}

# bash -n (shell scripts)
if ($bashScripts.Count -gt 0) {
    Write-Output "Validate shell scripts with bash -n"
    foreach ($script in $bashScripts) {
        Invoke-Tool "bash -n $($script.FullName)" { bash -n $script.FullName }
    }
}

# shellcheck (shell scripts)
if ($shellcheckScripts.Count -gt 0) {
    Write-Output "Validate shell scripts with shellcheck"
    $shellcheckArguments = @("-x") + $shellcheckScripts.FullName
    Invoke-Tool "shellcheck" { & shellcheck @shellcheckArguments }
}

# shellcheck (Bats tests)
if ($batsScripts.Count -gt 0) {
    Write-Output "Validate Bats tests with shellcheck"
    $batsShellcheckArguments = @("-x", "-e", "SC2154,SC2218") + $batsScripts.FullName
    Invoke-Tool "shellcheck Bats tests" { & shellcheck @batsShellcheckArguments }
}

# ruff (Python)
Write-Output "Validate Python with ruff"
Invoke-Tool "ruff" { ruff check . }

# pyright (Python)
Write-Output "Validate Python with pyright"
Invoke-Tool "pyright" { pyright . }

# mypy (Python)
Write-Output "Validate Python with mypy"
Invoke-Tool "mypy" { mypy --config-file .github/linters/.mypy.ini . }

# no __all__ (Python)
Write-Output "Validate no __all__ in Python"
# Ignore generated version metadata from setuptools-scm.
$allExports = rg -n --glob "*.py" --glob "!src/*/_version.py" "__all__" src
if ($LASTEXITCODE -eq 0) {
    $allExports
    Write-Error "Found __all__ usage in src; remove it to satisfy visibility checks."
    exit 1
}
if ($LASTEXITCODE -ne 1) {
    throw "rg failed with exit code $LASTEXITCODE."
}

# flake8 (Python)
Write-Output "Validate Python with flake8"
Invoke-Tool "flake8" { flake8 --config .github/linters/.flake8 . }

# bandit (Python)
Write-Output "Validate Python vulnerabilities with bandit"
Invoke-Tool "bandit" { bandit --quiet -c .github/linters/.bandit.yml -r src scripts 2>$null }

# pylint (Python)
$venvDirectories = Get-ChildItem -Path . -Directory -Filter ".venv*" |
    ForEach-Object Name
$pylintArguments = @("--rcfile=.github/linters/.pylintrc")
if ($venvDirectories) {
    $pylintArguments += "--ignore=$($venvDirectories -join ',')"
}
$pylintArguments += "."
$previousPythonPath = $env:PYTHONPATH
try {
    Write-Output "Validate Python with pylint"
    $env:PYTHONPATH = "src"
    Invoke-Tool "pylint" { pylint @pylintArguments }
}
finally {
    $env:PYTHONPATH = $previousPythonPath
}

# powershell (PowerShell)
Write-Output "Validate PowerShell scripts with PowerShell"
$repoRoot = (git rev-parse --show-toplevel).Trim()
docker run --rm `
    --mount "type=bind,src=$repoRoot,dst=/workspace,readonly" `
    mcr.microsoft.com/powershell:latest `
    pwsh -NoProfile -Command '
    $scripts = Get-ChildItem -Path /workspace -Recurse -Force -File -Filter *.ps1 |
      Where-Object {
        $_.FullName -notlike "/workspace/.git/*" -and
        $_.FullName -notlike "/workspace/.venv*/*"
      }
    foreach ($script in $scripts) {
      $tokens = $null
      $errors = $null
      [System.Management.Automation.Language.Parser]::ParseFile(
        $script.FullName, [ref]$tokens, [ref]$errors
      ) | Out-Null
      if ($errors.Count) {
        $errors | Format-List | Out-String | Write-Error
        exit 1
      }
    }
  '
if ($LASTEXITCODE -ne 0) {
    throw "PowerShell syntax validation failed with exit code $LASTEXITCODE."
}
