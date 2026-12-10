# Optional owner-local, read-only Analysis Services client. No installation.
# Requires a compatible existing Microsoft.AnalysisServices.AdomdClient.dll.
[CmdletBinding()]
param(
    [Parameter(Mandatory=$true)][string]$Prepared,
    [Parameter(Mandatory=$true)][string]$Output,
    [Parameter(Mandatory=$true)][ValidatePattern('^localhost:[0-9]{1,5}$')][string]$Server,
    [Parameter(Mandatory=$true)][ValidatePattern('^[A-Za-z0-9_. -]+$')][string]$Catalog,
    [Parameter(Mandatory=$true)][string]$AdomdDll,
    [Parameter(Mandatory=$true)][string]$OpenedPbip,
    [switch]$ProbeOnly
)
$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest
$repo = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$preparedPath = (Resolve-Path $Prepared).Path
$pbip = (Resolve-Path $OpenedPbip).Path
if ($pbip -ne (Join-Path $repo 'powerbi\OnboardRevenue.pbip')) { throw 'Opened PBIP must be the approved integrated checkout' }
$port = [int]($Server.Split(':')[1])
if ($port -le 0 -or $port -gt 65535) { throw 'Invalid local port' }
$serverProcess = @(Get-NetTCPConnection -State Listen -LocalPort $port | Select-Object -ExpandProperty OwningProcess -Unique)
if ($serverProcess.Count -ne 1 -or (Get-Process -Id $serverProcess[0]).ProcessName -ne 'msmdsrv') { throw 'Port is not a local Analysis Services engine' }
$roleNames = @('director','dawn','horizon','unknown')
$manifests = @{}
Push-Location $repo
try {
    $head = (git rev-parse HEAD).Trim()
    if ($LASTEXITCODE -ne 0) { throw 'Cannot read HEAD' }
    $tree = (git rev-parse 'HEAD^{tree}').Trim()
    if ($LASTEXITCODE -ne 0) { throw 'Cannot read tree' }
    $dirty = @(git status --porcelain --untracked-files=all)
    if ($LASTEXITCODE -ne 0 -or $dirty.Count -ne 0) { throw 'Checkout is not clean' }
    git diff --quiet 43350b0d1ab905ae5bcbcf9a52361175e868aa30 HEAD -- powerbi/OnboardRevenue.SemanticModel powerbi/OnboardRevenue.pbip
    if ($LASTEXITCODE -ne 0) { throw 'Final model source differs from accepted candidate' }
} finally { Pop-Location }
foreach ($role in $roleNames) {
    $p = Join-Path $preparedPath "plans\$role\batch_manifest.json"
    $m = Get-Content -Raw -Encoding UTF8 -LiteralPath $p | ConvertFrom-Json
    if ($m.role -ne $role -or $m.commit -ne $head -or $m.tree -ne $tree -or $m.pbip -ne $pbip) { throw 'Prepared identity mismatch' }
    $manifests[$role] = $m
}
if (Test-Path -LiteralPath $Output) { throw 'Use a new external output directory' }
$target = [IO.Path]::GetFullPath($Output)
if ($target.StartsWith($repo + [IO.Path]::DirectorySeparatorChar, [StringComparison]::OrdinalIgnoreCase)) { throw 'Evidence must be external' }
if ((Split-Path -Leaf $AdomdDll) -ne 'Microsoft.AnalysisServices.AdomdClient.dll') { throw 'Expected explicit existing ADOMD.NET assembly' }
Add-Type -Path (Resolve-Path $AdomdDll).Path
[void](New-Item -ItemType Directory -Path $target)
$utf8 = [Text.UTF8Encoding]::new($false)
$base = "Data Source=$Server;Initial Catalog=$Catalog;Integrated Security=SSPI;"
function Open-Connection([string]$connectionString) {
    $connection = [Microsoft.AnalysisServices.AdomdClient.AdomdConnection]::new($connectionString)
    $connection.Open()
    return $connection
}
function Csv-Value($value) {
    if ($null -eq $value -or $value -is [DBNull]) { return '""' }
    if ($value -is [DateTime]) { $text = $value.ToString('yyyy-MM-ddTHH:mm:ss.fffffff',[Globalization.CultureInfo]::InvariantCulture) }
    elseif ($value -is [double] -or $value -is [single]) { $text = $value.ToString('R',[Globalization.CultureInfo]::InvariantCulture) }
    elseif ($value -is [IFormattable]) { $text = $value.ToString($null,[Globalization.CultureInfo]::InvariantCulture) }
    else { $text = [string]$value }
    return '"' + $text.Replace('"','""') + '"'
}
function Export-ReadOnly($connection, [string]$query, [string]$destination) {
    if ($query -notmatch '(?is)^\s*(EVALUATE\b|SELECT\b)') { throw 'Only read-only query files are supported' }
    if (Test-Path -LiteralPath $destination) { throw 'Refuse to overwrite evidence' }
    $cmd = $connection.CreateCommand()
    $cmd.CommandText = $query
    $cmd.CommandTimeout = 1800
    $reader = $cmd.ExecuteReader()
    $writer = [IO.StreamWriter]::new($destination,$false,$utf8)
    try {
        $names = for ($i=0; $i -lt $reader.FieldCount; $i++) { Csv-Value ($reader.GetName($i)) }
        $writer.WriteLine(($names -join ','))
        while ($reader.Read()) {
            $values = for ($i=0; $i -lt $reader.FieldCount; $i++) { Csv-Value ($reader.GetValue($i)) }
            $writer.WriteLine(($values -join ','))
        }
    } finally { $writer.Dispose(); $reader.Dispose(); $cmd.Dispose() }
}
function Check-Hash([string]$file,[string]$expected) {
    if ((Get-FileHash -Algorithm SHA256 -LiteralPath $file).Hash.ToLowerInvariant() -ne $expected) { throw "Query/evidence hash mismatch: $file" }
}
function Check-RoleRows([string]$path,$manifest,$keys) {
    $data = @(Import-Csv -Encoding UTF8 -LiteralPath $path)
    if ($data.Count -ne $keys.Count) { throw 'Missing native batch rows' }
    $wanted = @{}
    foreach ($key in $keys) { $wanted[([string]$key[0]+'|'+[string]$key[1])] = $true }
    foreach ($row in $data) {
        $fields = @{}
        foreach ($property in $row.PSObject.Properties) { $fields[($property.Name -replace '^\[|\]$','')] = [string]$property.Value }
        foreach ($property in $manifest.expected_native.PSObject.Properties) {
            if (-not $fields.ContainsKey($property.Name) -or $fields[$property.Name] -cne [string]$property.Value) {
                throw "Effective role/model provenance mismatch: $($property.Name)"
            }
        }
        $key = $fields['case_id']+'|'+$fields['metric_id']
        if (-not $wanted.ContainsKey($key)) { throw 'Unexpected or duplicate case' }
        $wanted.Remove($key)
    }
    if ($wanted.Count -ne 0) { throw 'Missing cases' }
}
# Metadata-only unrestricted session, explicitly NOT RLS evidence.
$identityDir = Join-Path $target 'model_identity_admin_only'
[void](New-Item -ItemType Directory -Path $identityDir)
$admin = Open-Connection $base
try {
    Export-ReadOnly $admin 'SELECT [Name] FROM $SYSTEM.TMSCHEMA_TABLES' (Join-Path $identityDir 'tables.csv')
    Export-ReadOnly $admin 'SELECT [Name],[Expression],[FormatString] FROM $SYSTEM.TMSCHEMA_MEASURES' (Join-Path $identityDir 'measures.csv')
    Export-ReadOnly $admin 'SELECT [ID] FROM $SYSTEM.TMSCHEMA_RELATIONSHIPS' (Join-Path $identityDir 'relationships.csv')
} finally { $admin.Dispose() }
# Verify names, expressions, formats and relationship count against exact integrated TMDL.
& uv run python (Join-Path $PSScriptRoot 'phase5_desktop_identity.py') $identityDir
if ($LASTEXITCODE -ne 0) { throw 'Opened model identity check failed' }
foreach ($role in $roleNames) {
    $m = $manifests[$role]
    $folder = Join-Path $preparedPath "plans\$role"
    $rawFolder = Join-Path $preparedPath "raw_queries\$role"
    $batches = Join-Path $target "$role\batches"
    $raw = Join-Path $target "$role\raw"
    [void](New-Item -ItemType Directory -Path $batches,$raw -Force)
    Check-Hash (Join-Path $folder 'expected.csv') $m.expected_sha256
    $queries = @($m.batches.PSObject.Properties | Sort-Object Name)
    $roleConnection = $base + 'Roles=Ship Manager;EffectiveUserName=' + $m.expected_native.native_identity + ';'
    $connection = Open-Connection $roleConnection
    try {
        foreach ($batch in $queries) {
            $queryPath = Join-Path $folder ($batch.Name+'.dax')
            Check-Hash $queryPath $batch.Value.sha256
            $dest = Join-Path $batches ($batch.Name+'.csv')
            Export-ReadOnly $connection (Get-Content -Raw -Encoding UTF8 -LiteralPath $queryPath) $dest
            Check-RoleRows $dest $m @($batch.Value.keys)
            if ($ProbeOnly) { break }
        }
        if (-not $ProbeOnly) {
            $rawManifest = Get-Content -Raw -Encoding UTF8 -LiteralPath (Join-Path $rawFolder 'raw_manifest.json') | ConvertFrom-Json
            foreach ($property in $rawManifest.PSObject.Properties) {
                $queryPath = Join-Path $rawFolder ($property.Name+'.dax')
                Check-Hash $queryPath $property.Value
                Export-ReadOnly $connection (Get-Content -Raw -Encoding UTF8 -LiteralPath $queryPath) (Join-Path $raw ($property.Name+'.csv'))
            }
            # Recheck effective identity in the SAME session after raw access.
            $first = $queries[0]
            $post = Join-Path $target "$role\post_raw_role.csv"
            Export-ReadOnly $connection (Get-Content -Raw -Encoding UTF8 -LiteralPath (Join-Path $folder ($first.Name+'.dax'))) $post
            Check-RoleRows $post $m @($first.Value.keys)
        }
    } finally { $connection.Dispose() }
}
[IO.File]::WriteAllText((Join-Path $target 'execution_receipt.json'),(@{
    status = $(if ($ProbeOnly) {'role_probe_only'} else {'native_exports_pending_comparison'})
    commit=$head; tree=$tree; pbip=$pbip; server=$Server; catalog=$Catalog
    engine_pid=$serverProcess[0]; utc=[DateTime]::UtcNow.ToString('o'); roles=$roleNames
    client=(Get-Item -LiteralPath $AdomdDll).VersionInfo.FileVersion
} | ConvertTo-Json -Depth 5),$utf8)
Write-Host 'Exports produced; run independent comparators. Probe-only output never certifies full coverage.'
