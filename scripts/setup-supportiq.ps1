# Run as a normal Windows user from a separate, trusted copy of this script.
[CmdletBinding()]
param(
    [Parameter(Mandatory)][string]$Archive,
    [Parameter(Mandatory)][ValidatePattern('^[a-fA-F0-9]{64}$')][string]$ArchiveSha256,
    [Parameter(Mandatory)][ValidatePattern('^[a-fA-F0-9]{64}$')][string]$ManifestSha256,
    [Parameter(Mandatory)][string]$AssetsDirectory,
    [string]$AssetArchive,
    [ValidatePattern('^[a-fA-F0-9]{64}$')][string]$AssetArchiveSha256,
    [Parameter(Mandatory)][string]$Destination,
    [ValidateSet('auto', 'cpu', 'cuda')][string]$ComputeDevice = 'auto',
    [string]$UvCacheDirectory,
    [switch]$Offline
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'
$Archive = (Resolve-Path -LiteralPath $Archive).Path
$AssetsDirectory = (Resolve-Path -LiteralPath $AssetsDirectory).Path
$Destination = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($Destination)
$package = Join-Path $Destination 'application'
$environment = Join-Path $Destination 'environment'
$workspace = Join-Path $Destination 'workspace'
$hasNvidia = $false
if ($ComputeDevice -eq 'auto') {
    $nvidia = Get-Command nvidia-smi -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($null -ne $nvidia) {
        $names = @(& $nvidia.Source --query-gpu=name --format=csv,noheader 2>$null)
        $hasNvidia = $LASTEXITCODE -eq 0 -and @($names | Where-Object { $_ -match '\bNVIDIA\b' }).Count -gt 0
    }
}
$extra = if ($ComputeDevice -eq 'cuda' -or $hasNvidia) { 'dense' } else { 'dense-cpu' }

if (Test-Path -LiteralPath $Destination) { throw 'Choose a new installation directory.' }
if ((Get-FileHash -LiteralPath $Archive -Algorithm SHA256).Hash -ne $ArchiveSha256) {
    throw 'Archive SHA-256 differs from the independently trusted release value.'
}
if ([bool]$AssetArchive -ne [bool]$AssetArchiveSha256) {
    throw 'Supply both the asset archive and its independently trusted archive SHA-256.'
}
if ($AssetArchive) {
    $AssetArchive = (Resolve-Path -LiteralPath $AssetArchive).Path
    if ((Get-FileHash -LiteralPath $AssetArchive -Algorithm SHA256).Hash -ne $AssetArchiveSha256) {
        throw 'Asset archive SHA-256 differs from the independently trusted release value.'
    }
}
$uv = (Get-Command uv -CommandType Application | Select-Object -First 1).Source
if ((& $uv --version) -notmatch '^uv 0\.12\.7( |$)') { throw 'Install the pinned uv 0.12.7 first.' }

New-Item -ItemType Directory -Path $Destination | Out-Null
Expand-Archive -LiteralPath $Archive -DestinationPath $package
$manifestPath = Join-Path $package 'application-manifest.json'
if ((Get-FileHash -LiteralPath $manifestPath -Algorithm SHA256).Hash -ne $ManifestSha256) {
    throw 'Application manifest SHA-256 differs from the independently trusted release value.'
}

$priorEnvironment = $env:UV_PROJECT_ENVIRONMENT
$priorCache = $env:UV_CACHE_DIR
try {
    $env:UV_PROJECT_ENVIRONMENT = $environment
    $env:UV_CACHE_DIR = if ($UvCacheDirectory) {
        $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($UvCacheDirectory)
    } else { Join-Path $Destination 'uv-cache' }
    $uvOptions = @('sync', '--project', $package, '--locked', '--no-dev', '--python', '3.12.12', '--extra', 'api', '--extra', $extra)
    if ($Offline) { $uvOptions += '--offline' }
    & $uv @uvOptions
    if ($LASTEXITCODE -ne 0) { throw 'Locked Python environment setup failed.' }
} finally {
    $env:UV_PROJECT_ENVIRONMENT = $priorEnvironment
    $env:UV_CACHE_DIR = $priorCache
}

$python = Join-Path $environment 'Scripts\python.exe'
$stage = Join-Path $package 'scripts\stage55_runtime.py'
$stageOptions = @('--retrieval-assets', $AssetsDirectory)
if ($AssetArchive) {
    $verifiedAssets = Join-Path $Destination 'verified-retrieval-assets'
    & $python -I -B -m supportiq.portfolio_assets unpack $AssetArchive $verifiedAssets
    if ($LASTEXITCODE -ne 0) { throw 'Asset manifest or archive verification failed.' }
    $stageOptions = @('--retrieval-assets', $verifiedAssets, '--model-assets', $AssetsDirectory)
}
& $python -I -B $stage $package $ManifestSha256.ToLowerInvariant() $workspace @stageOptions
if ($LASTEXITCODE -ne 0) { throw 'The corpus, model, index, or staged workspace failed verification.' }

$launch = @'
param([ValidateSet('auto', 'cpu', 'cuda')][string]$ComputeDevice = '__MODE__')
$ErrorActionPreference = 'Stop'
Push-Location (Join-Path $PSScriptRoot 'workspace')
try {
    & (Join-Path $PSScriptRoot 'environment\Scripts\python.exe') -I -B -m supportiq.evidence_api --frontend frontend/dist --compute-device $ComputeDevice
    if ($LASTEXITCODE -ne 0) { throw 'SupportIQ exited unsuccessfully.' }
} finally {
    Pop-Location
}
'@
$launch.Replace('__MODE__', $ComputeDevice) | Set-Content -LiteralPath (Join-Path $Destination 'start.ps1') -Encoding ASCII
Write-Output 'Setup verified. Run start.ps1 and open http://127.0.0.1:8000/en once the server is ready.'
