$ErrorActionPreference = 'Stop'
$endpoint = ([regex]::Match((Get-Content (Join-Path $PSScriptRoot 'rfid_node/rfid_node.ino') -Raw),'https://([^/]+)/')).Groups[1].Value
$tcp = [Net.Sockets.TcpClient]::new($endpoint,443)
$tls = [Net.Security.SslStream]::new($tcp.GetStream(),$false)
try {
    $tls.AuthenticateAsClient($endpoint)
    $chain = [Security.Cryptography.X509Certificates.X509Chain]::new()
    if (-not $chain.Build([Security.Cryptography.X509Certificates.X509Certificate2]::new($tls.RemoteCertificate))) {throw "Could not verify certificate chain"}
    $root = $chain.ChainElements[$chain.ChainElements.Count-1].Certificate
    $pem = "-----BEGIN CERTIFICATE-----" + [Environment]::NewLine + [Convert]::ToBase64String($root.RawData,'InsertLineBreaks') + [Environment]::NewLine + "-----END CERTIFICATE-----"
} finally { $tls.Dispose(); $tcp.Dispose() }
$secret = Read-Host 'Device key for the configured API' -AsSecureString
$ptr = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($secret)
try {
    $key = [Runtime.InteropServices.Marshal]::PtrToStringBSTR($ptr)
    if ($key -notmatch '^[A-Za-z0-9_+/=-]{24,256}$') { throw "Use a generated device key with at least 24 URL-safe or base64 characters." }
    foreach ($node in 'rfid_node','comfort_node') {
        $dir = Join-Path $PSScriptRoot $node
        $bytes = New-Object byte[] 18
        $rng = [Security.Cryptography.RandomNumberGenerator]::Create()
        $rng.GetBytes($bytes)
        $rng.Dispose()
        $portal = [Convert]::ToBase64String($bytes)
        $lines = @("const char* DEVICE_API_KEY = "+[char]34+$key+[char]34+';')
        $lines += "const char* SETUP_PASSWORD = "+[char]34+$portal+[char]34+';'
        $lines += 'const char* DEVICE_ROOT_CA = R"PEM('+$pem+')PEM";'
        [IO.File]::WriteAllLines((Join-Path $dir 'device_private.h'),[string[]]$lines)
        [IO.File]::WriteAllText((Join-Path $dir 'SETUP-WIFI-PASSWORD.txt'),$portal)
    }
} finally { [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($ptr) }
Write-Output 'Sketches prepared. Wi-Fi setup passwords are in the private files beside each sketch.'
