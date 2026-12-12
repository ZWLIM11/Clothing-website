$ErrorActionPreference='Stop'
Set-Location $PSScriptRoot
function Invoke-Checked([string]$program,[string[]]$arguments) {
  & $program @arguments
  if ($LASTEXITCODE -ne 0) { throw "Failed to run $program" }
}
if ($env:PRODUCTION -eq '1' -or $env:POSTGRES_HOST) {throw 'Use the production instructions for a live database.'}
$python=Join-Path $PSScriptRoot '.venv/Scripts/python.exe'
if (!(Test-Path -LiteralPath $python)) {
  if (Get-Command py -ErrorAction SilentlyContinue) {Invoke-Checked 'py' @('-3.12','-m','venv','.venv')}
  elseif (Get-Command python -ErrorAction SilentlyContinue) {Invoke-Checked 'python' @('-m','venv','.venv')}
  else {throw 'Install Python 3.12 and rerun.'}
}
Invoke-Checked $python @('-m','pip','install','-r','requirements.txt')
Invoke-Checked $python @('manage.py','migrate','--noinput')
Invoke-Checked $python @('manage.py','seed')
Invoke-Checked $python @('manage.py','local_accounts')
Invoke-Checked $python @('manage.py','sample_orders')
$env:SITE_URL='http://127.0.0.1:8765'
Write-Host 'Open http://127.0.0.1:8765/ . Newly generated test passwords appear above. To reset one run .venv/Scripts/python manage.py changepassword operator.'
Invoke-Checked $python @('-m','uvicorn','studio.asgi:application','--host','127.0.0.1','--port','8765','--no-access-log','--lifespan','off','--timeout-graceful-shutdown','5')
