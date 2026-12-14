# Run ruff, mypy and pytest; stop at the first failing step.
$ErrorActionPreference = 'Stop'

python -m ruff check src tests
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

python -m mypy src
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

python -m pytest -q
exit $LASTEXITCODE
