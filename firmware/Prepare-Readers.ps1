[CmdletBinding()]
param(
    [Parameter(Mandatory)]
    [ValidatePattern('^[0-9A-Fa-f]{64}$')]
    [string]$ExpectedRootSha256,

    [switch]$Replace
)

$ErrorActionPreference = 'Stop'
$nodes = @('rfid_node', 'comfort_node')
$privatePaths = @(
    foreach ($node in $nodes) {
        "$node/device_private.h"
        "$node/SETUP-WIFI-PASSWORD.txt"
    }
)

$tracked = & git -C $PSScriptRoot ls-files -- $privatePaths
if ($LASTEXITCODE -ne 0 -or $tracked) {
    throw 'Use a Git checkout with no tracked private firmware files.'
}
foreach ($path in $privatePaths) {
    & git -C $PSScriptRoot check-ignore --quiet -- $path
    if ($LASTEXITCODE -ne 0) { throw 'A private output is missing its Git ignore rule.' }
    $existing = Get-Item -LiteralPath (Join-Path $PSScriptRoot $path) -Force -ErrorAction SilentlyContinue
    if ($existing -and (-not $Replace -or $existing.PSIsContainer -or
            ($existing.Attributes -band [IO.FileAttributes]::ReparsePoint))) {
        throw 'A private output already exists. Confirm it is a regular file and use -Replace to regenerate both boards.'
    }
}

$urls = @(
    foreach ($node in $nodes) {
        $source = Get-Content -LiteralPath (Join-Path $PSScriptRoot "$node/$node.ino") -Raw
        foreach ($match in [regex]::Matches($source, '"(https://[A-Za-z0-9.-]+/api/(?:rfid-scan|node-heartbeat|comfort-reading))"')) {
            [uri]$match.Groups[1].Value
        }
    }
)
$endpoints = @($urls | ForEach-Object { $_.DnsSafeHost } | Sort-Object -Unique)
$routes = @($urls | ForEach-Object { $_.AbsolutePath } | Sort-Object -Unique)
if ($urls.Count -ne 3 -or $endpoints.Count -ne 1 -or $routes.Count -ne 3) {
    throw 'The sketches must declare the three device routes on one HTTPS hostname.'
}
$endpoint = $endpoints[0]

$tcp = [Net.Sockets.TcpClient]::new()
$tls = $null
$chain = $null
$leaf = $null
$sha256 = $null
try {
    if (-not $tcp.ConnectAsync($endpoint, 443).Wait(10000)) { throw 'Connection timed out.' }
    $tls = [Net.Security.SslStream]::new($tcp.GetStream(), $false)
    try {
        if (-not $tls.AuthenticateAsClientAsync($endpoint).Wait(15000)) { throw 'TLS handshake timed out.' }
    } catch {
        throw "Could not establish verified TLS for the endpoint $endpoint. $($_.Exception.GetBaseException().Message)"
    }
    $leaf = [Security.Cryptography.X509Certificates.X509Certificate2]::new($tls.RemoteCertificate)
    $chain = [Security.Cryptography.X509Certificates.X509Chain]::new()
    $chain.ChainPolicy.UrlRetrievalTimeout = [TimeSpan]::FromSeconds(10)
    if (-not $chain.Build($leaf) -or $chain.ChainElements.Count -lt 2) {
        $chainStatus = ($chain.ChainStatus | ForEach-Object { $_.Status }) -join ', '
        throw "Could not verify the public certificate chain for the configured endpoint. Chain status [$chainStatus]."
    }
    $root = $chain.ChainElements[$chain.ChainElements.Count - 1].Certificate
    $sha256 = [Security.Cryptography.SHA256]::Create()
    $actual = [BitConverter]::ToString($sha256.ComputeHash($root.RawData)).Replace('-', '')
    if ($actual -ne $ExpectedRootSha256) { throw 'The verified endpoint used a different root CA. Check the approved CA and network route.' }
    $pem = '-----BEGIN CERTIFICATE-----' + "`n" + [Convert]::ToBase64String($root.RawData, 'InsertLineBreaks') +
           "`n" + '-----END CERTIFICATE-----' + "`n"
} finally {
    if ($sha256) { $sha256.Dispose() }
    if ($chain) { $chain.Dispose() }
    if ($leaf) { $leaf.Dispose() }
    if ($tls) { $tls.Dispose() }
    $tcp.Dispose()
}

$secret = Read-Host 'Approved replacement device key for both nodes' -AsSecureString
if (-not $secret -or $secret.Length -eq 0) { throw 'Enter the approved replacement device key to continue.' }
$ptr = [IntPtr]::Zero
$rng = [Security.Cryptography.RandomNumberGenerator]::Create()
try {
    $ptr = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($secret)
    $key = [Runtime.InteropServices.Marshal]::PtrToStringBSTR($ptr)
    if ($key -cnotmatch '\A[A-Za-z0-9_+/=-]{24,256}\z') {
        throw 'Use an approved generated device key of 24 to 256 base64 or URL-safe characters.'
    }

    foreach ($node in $nodes) {
        $dir = Join-Path $PSScriptRoot $node
        $bytes = New-Object byte[] 18
        $rng.GetBytes($bytes)
        $portal = [Convert]::ToBase64String($bytes).Replace('+', '-').Replace('/', '_')
        $lines = @(
            '#pragma once'
            ('static const char DEVICE_API_KEY[] = "' + $key + '";')
            ('static const char SETUP_PASSWORD[] = "' + $portal + '";')
            ('static const char DEVICE_ROOT_CA[] = R"PEM(' + $pem + ')PEM";')
        )
        [IO.File]::WriteAllLines((Join-Path $dir 'device_private.h'), [string[]]$lines)
        [IO.File]::WriteAllText((Join-Path $dir 'SETUP-WIFI-PASSWORD.txt'), $portal)
    }
} finally {
    $key = $null
    $rng.Dispose()
    if ($ptr -ne [IntPtr]::Zero) { [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($ptr) }
    $secret.Dispose()
}

Write-Output 'Both private headers and the two distinct setup-password files are ready. Keep them in the private checkout.'
