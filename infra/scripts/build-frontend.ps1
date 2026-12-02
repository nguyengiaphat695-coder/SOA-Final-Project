$ErrorActionPreference = 'Stop'
$repo = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
Push-Location -LiteralPath $repo
try {
    npm exec --yes --package tailwindcss@3.4.17 -- tailwindcss -i infra/scripts/frontend-utilities.css -o frontend/css/utilities.css --content 'frontend/*.html,frontend/js/*.js' --minify
    if ($LASTEXITCODE -ne 0) { throw 'Tailwind build failed' }
} finally {
    Pop-Location
}
