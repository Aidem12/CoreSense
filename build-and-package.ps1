$ErrorActionPreference = 'Stop'
Push-Location -LiteralPath $PSScriptRoot
try {
    $pnpm = Get-Command pnpm.cmd -ErrorAction SilentlyContinue
    if ($pnpm) { $runner = $pnpm.Source; $prefix = @() }
    else { $runner = (Get-Command corepack.cmd -ErrorAction Stop).Source; $prefix = @('pnpm') }
    & $runner @prefix install --frozen-lockfile
    if ($LASTEXITCODE -ne 0) { throw 'Falló la instalación de las dependencias' }
    & $runner @prefix run build-and-package
    if ($LASTEXITCODE -ne 0) { throw 'Falló la compilación o el empaquetado' }
} finally { Pop-Location }
