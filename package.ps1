$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
function Invoke-Step($exe, $params) {
    & ".\.venv\Scripts\$exe.exe" @params
    if ($LASTEXITCODE -ne 0) { throw "$exe failed: $params" }
}
Invoke-Step python @('assets.py')
Invoke-Step pyinstaller @('--noconfirm','MCP-Bridge.spec')
Invoke-Step python @('-m','unittest','test_manager','test_extensions','test_integrations')
Invoke-Step pyinstaller @('--noconfirm','--distpath','release','MCP-Manager.spec')
Invoke-Step python @('smoke.py')
Invoke-Step python @('bundle.py')
& '.\build\tools\nsis-3.11\makensis.exe' /V2 installer.nsi
if ($LASTEXITCODE -ne 0) { throw 'Installer build failed' }
