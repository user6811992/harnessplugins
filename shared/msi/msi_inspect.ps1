param(
    [Parameter(Mandatory = $true)][string]$Path,
    [int]$MaxRows = 200,
    [string]$Table = "",
    [string]$OutFile = ""
)

$ErrorActionPreference = "Stop"

function Test-SecretName([string]$Name) {
    return $Name -match '(?i)(key|serial|licen[cs]e|password|secret|token|credential)'
}

function Get-Columns($Database, [string]$TableName) {
    $view = $Database.OpenView('SELECT `Table`,`Number`,`Name` FROM `_Columns`')
    [void]$view.Execute()
    $columns = @()
    while ($record = $view.Fetch()) {
        if ($record.StringData(1) -eq $TableName) {
            $columns += [pscustomobject]@{
                Number = $record.IntegerData(2)
                Name   = $record.StringData(3)
            }
        }
    }
    [void]$view.Close()
    return @($columns | Sort-Object Number)
}

function Get-Rows($Database, [string]$TableName, [int]$Limit) {
    $columns = Get-Columns $Database $TableName
    if (-not $columns -or $columns.Count -eq 0) {
        throw "table has no columns"
    }
    $names = @($columns | ForEach-Object { $_.Name })
    $query = 'SELECT * FROM `{0}`' -f $TableName
    $view = $Database.OpenView($query)
    [void]$view.Execute()
    $rows = @()
    $count = 0
    while ($record = $view.Fetch()) {
        $row = [ordered]@{}
        for ($i = 1; $i -le $names.Count; $i++) {
            $name = $names[$i - 1]
            $value = $null
            try { $value = $record.StringData($i) } catch { }
            if ($null -eq $value) {
                try { $value = $record.IntegerData($i) } catch { }
            }
            if ($null -eq $value) { $value = "<binary>" }
            if ($value -ne "<binary>" -and $value -ne "" -and (Test-SecretName $name)) {
                $value = "<redacted>"
            }
            $row[$name] = $value
        }
        if ($TableName -eq "Property" -and $row.Contains("Property") -and (Test-SecretName "$($row["Property"])")) {
            if ($row.Contains("Value")) { $row["Value"] = "<redacted>" }
        }
        if ($TableName -eq "Registry" -and (Test-SecretName "$($row["Name"])$($row["Key"])")) {
            if ($row.Contains("Value")) { $row["Value"] = "<redacted>" }
        }
        $rows += $row
        $count++
        if ($count -ge $Limit) { break }
    }
    [void]$view.Close()
    return $rows
}

function Get-TableNames($Database) {
    $view = $Database.OpenView('SELECT `Name` FROM `_Tables`')
    [void]$view.Execute()
    $names = @()
    while ($record = $view.Fetch()) {
        $names += $record.StringData(1)
    }
    [void]$view.Close()
    return @($names | Sort-Object)
}

$result = [ordered]@{
    ok                = $false
    tool              = "msi_inspect"
    path              = $Path
    sha256            = $null
    size              = $null
    signature         = $null
    summary           = [ordered]@{}
    tables            = @()
    properties        = @()
    custom_actions    = @()
    launch_conditions = @()
    features          = @()
    files             = @()
    dialogs           = @()
    registry          = @()
    shortcuts         = @()
    services          = @()
    media             = @()
    binaries          = @()
    icons             = @()
    errors            = @()
}

try {
    $item = Get-Item -LiteralPath $Path
    if ($item.Extension -ne ".msi") { throw "not an .msi file" }
    $result.size = $item.Length
    $result.sha256 = (Get-FileHash -LiteralPath $Path -Algorithm SHA256).Hash

    try {
        $sig = Get-AuthenticodeSignature -LiteralPath $Path
        $sigMessage = "$($sig.StatusMessage)"
        if ("$($sig.Status)" -eq "NotSigned") { $sigMessage = "Not signed" }
        $result.signature = [ordered]@{
            status  = "$($sig.Status)"
            message = $sigMessage
            subject = if ($sig.SignerCertificate) { $sig.SignerCertificate.Subject } else { $null }
            issuer  = if ($sig.SignerCertificate) { $sig.SignerCertificate.Issuer } else { $null }
            thumbprint = if ($sig.SignerCertificate) { $sig.SignerCertificate.Thumbprint } else { $null }
        }
    } catch {
        $result.errors += "signature: $($_.Exception.Message)"
    }

    $installer = New-Object -ComObject WindowsInstaller.Installer
    $database = $installer.OpenDatabase($Path, 0)
    $result.tables = @(Get-TableNames $database)

    if ($Table -ne "") {
        if ($result.tables -notcontains $Table) { throw "table not found: $Table" }
        $selected = [ordered]@{
            ok             = $true
            tool           = "msi_inspect"
            path           = $result.path
            sha256         = $result.sha256
            size           = $result.size
            selected_table = $Table
            rows           = @(Get-Rows $database $Table $MaxRows)
            errors         = $result.errors
        }
        $json = $selected | ConvertTo-Json -Depth 12 -Compress
        if ($OutFile -ne "") { $json | Set-Content -LiteralPath $OutFile -Encoding UTF8 } else { $json }
        exit 0
    }

    $tableMap = @{
        custom_actions    = "CustomAction"
        launch_conditions = "LaunchCondition"
        features          = "Feature"
        dialogs           = "Dialog"
        registry          = "Registry"
        shortcuts         = "Shortcut"
        services          = "ServiceInstall"
        media             = "Media"
        binaries          = "Binary"
        icons             = "Icon"
    }

    $propertyRows = @()
    try {
        $propertyRows = Get-Rows $database "Property" 10000
        $result.properties = @($propertyRows | Select-Object -First $MaxRows)
    } catch {
        $result.errors += "Property: $($_.Exception.Message)"
    }

    $fileRows = @()
    try {
        $fileRows = Get-Rows $database "File" 10000
        $result.files = @($fileRows | Select-Object -First $MaxRows)
    } catch {
        $result.errors += "File: $($_.Exception.Message)"
    }

    foreach ($key in $tableMap.Keys) {
        $tableName = $tableMap[$key]
        try {
            if ($result.tables -contains $tableName) {
                $result[$key] = @(Get-Rows $database $tableName $MaxRows)
            }
        } catch {
            $result.errors += "${tableName}: $($_.Exception.Message)"
        }
    }

    $propertyMap = @{}
    foreach ($row in $propertyRows) {
        $propertyMap["$($row.Property)"] = "$($row.Value)"
    }
    $wanted = @(
        "ProductName", "ProductVersion", "Manufacturer", "ProductCode",
        "UpgradeCode", "ProductLanguage", "ALLUSERS", "INSTALLSCOPE",
        "ARPNOMODIFY", "ARPNOREPAIR", "ARPPRODUCTICON"
    )
    foreach ($name in $wanted) {
        if ($propertyMap.ContainsKey($name)) {
            $result.summary[$name] = $propertyMap[$name]
        }
    }
    $fileBytes = 0
    foreach ($row in $fileRows) {
        $size = 0
        if ([int]::TryParse("$($row.FileSize)", [ref]$size)) { $fileBytes += $size }
    }
    $result.summary["FileCount"] = @($fileRows).Count
    $result.summary["FileBytes"] = $fileBytes

    $result.ok = $true
} catch {
    $result.errors += "$($_.Exception.Message)"
}

$json = $result | ConvertTo-Json -Depth 12 -Compress
if ($OutFile -ne "") { $json | Set-Content -LiteralPath $OutFile -Encoding UTF8 } else { $json }

