#!/usr/bin/env bash
set -euo pipefail

find_shebang_scripts() {
  local shells="$1"
  local first_line script
  local pattern="^#!.*[/[:space:]](${shells})([[:space:]]|$)"
  while IFS= read -r -d '' script; do
    IFS= read -r first_line <"$script" || true
    if [[ "$first_line" =~ $pattern ]]; then
      printf '%s\n' "$script"
    fi
  done < <(find . -type f -not -path './.git/*' -not -path './.venv*/*' -print0)
}

mapfile -t shellcheck_scripts < <(
  {
    find . -type f \( -name '*.sh' -o -name '*.bash' \) -not -path './.venv*/*'
    find_shebang_scripts 'sh|bash|dash|ksh|zsh'
  } | sort -u
)
mapfile -t bats_scripts < <(find . -type f -name '*.bats' -not -path './.venv*/*' | sort)
mapfile -t bash_scripts < <(
  {
    find . -type f \( -name '*.sh' -o -name '*.bash' \) -not -path './.venv*/*'
    find_shebang_scripts 'sh|bash'
  } | sort -u
)

# yamllint (YAML)
echo "Validate YAML with yamllint"
yamllint --config-file .github/linters/.yamllint .

# pymarkdown (Markdown)
echo "Validate Markdown with pymarkdown"
pymarkdown \
  --config .github/linters/.pymarkdown.json \
  scan \
  --recurse \
  --exclude '**/.venv*/**' \
  --exclude '**/.git/**' \
  .

# bash -n (shell scripts)
if [[ ${#bash_scripts[@]} -gt 0 ]]; then
  echo "Validate shell scripts with bash -n"
  for script in "${bash_scripts[@]}"; do
    bash -n "${script}"
  done
fi

# run shellcheck (shell scripts)
if [[ ${#shellcheck_scripts[@]} -gt 0 ]]; then
  echo "Validate shell scripts with shellcheck"
  shellcheck -x "${shellcheck_scripts[@]}"
fi

# run shellcheck (Bats tests)
if [[ ${#bats_scripts[@]} -gt 0 ]]; then
  echo "Validate Bats tests with shellcheck"
  shellcheck -x -e SC2154,SC2218 "${bats_scripts[@]}"
fi

# Schemas
echo "Validate agent.yml files with schema"
check-jsonschema \
  --schemafile config/validation/agent.schema.json \
  config/agent-build/agents/*/agent.yml

echo "Validate base.yml files with schema"
check-jsonschema \
  --schemafile config/validation/base.schema.json \
  config/base-build/bases/*/base.yml

# ruff (Python)
echo "Validate Python with ruff"
ruff --quiet check .

# pyright (Python)
echo "Validate Python with pyright"
pyright .

# mypy (Python)
echo "Validate Python with mypy"
mypy --config-file .github/linters/.mypy.ini .

# no __all__ (Python)
echo "Validate no __all__ in Python"
# Ignore generated version metadata from setuptools-scm.
if rg_output=$(rg -n --glob '*.py' --glob '!src/*/_version.py' '__all__' src); then
  printf '%s\n' "$rg_output"
  echo "Found __all__ usage in src; remove it to satisfy visibility checks."
  exit 1
else
  rg_status=$?
  if [[ $rg_status -ne 1 ]]; then
    exit $rg_status
  fi
fi

# flake8 (Python)
echo "Validate Python with flake8"
flake8 --config .github/linters/.flake8 .

# bandit (Python)
echo "Validate Python vulnerabilities with bandit"
bandit --quiet -c .github/linters/.bandit.yml -r src scripts 2>/dev/null

# pylint (Python)
echo "Validate Python with pylint"
# find all .venv* folders and pass them as comma separated list to pylint --ignore
venv_directories=$(printf '%s\n' .venv*/ | sed -E 's#/$##' | paste -sd, -)
PYTHONPATH=src pylint --rcfile=.github/linters/.pylintrc --ignore="$venv_directories" .

# powershell (PowerShell)
echo "Validate PowerShell scripts with PowerShell"
repo_root=$(git rev-parse --show-toplevel)
docker run --rm \
  --mount "type=bind,src=$repo_root,dst=/workspace,readonly" \
  mcr.microsoft.com/powershell:latest \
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
