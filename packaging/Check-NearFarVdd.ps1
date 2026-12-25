# Read-only PnP inspection. Run in Windows PowerShell (no admin required).
# Checks all device classes, including disconnected devices. Never changes a device.
$ErrorActionPreference = 'Stop'
$hardwareKey = 'DEVPKEY_Device_HardwareIds'
$keys = @('DEVPKEY_Device_IsPresent','DEVPKEY_Device_ProblemCode',
          'DEVPKEY_Device_DevNodeStatus','DEVPKEY_Device_DriverProvider',
          'DEVPKEY_Device_DriverVersion','DEVPKEY_Device_DriverInfPath')
$devices = @(Get-PnpDevice)
$ids = @($devices | Get-PnpDeviceProperty -KeyName $hardwareKey -ErrorAction SilentlyContinue)
if ($devices.Count -eq 0 -or -not ($ids | Where-Object { $_.Data } | Select-Object -First 1)) {
    throw 'No PnP hardware IDs could be read; device presence was not verified.'
}
$found = @($ids | Where-Object { $_.Data -contains 'Root\MttVDD' -or $_.Data -contains 'MttVDD' })
$rows = @(foreach ($entry in $found) {
    $device = $devices | Where-Object { $_.InstanceId -ieq $entry.InstanceId } | Select-Object -First 1
    $data = @{}
    foreach ($value in (Get-PnpDeviceProperty -InstanceId $entry.InstanceId -KeyName $keys -ErrorAction SilentlyContinue)) {
        $data[$value.KeyName] = $value.Data
    }
    $inf = $data['DEVPKEY_Device_DriverInfPath']
    $matchesBundleInf = $null
    if ($inf -match '^oem[0-9]{1,13}\.inf$') {
        try {
            $path = Join-Path $env:WINDIR ('INF\' + $inf)
            $matchesBundleInf = (Get-FileHash -Algorithm SHA256 -LiteralPath $path).Hash -ieq `
                '550d211fe481e74dfe3f9d724ed78be48b3a9113405965d683d9373e8d672f5d'
        } catch { }
    }
    [ordered]@{
        Name = $device.FriendlyName
        Class = $device.Class
        Status = $device.Status
        MatchedHardwareIds = @($entry.Data | Where-Object { $_ -in @('Root\MttVDD', 'MttVDD') })
        Present = $data['DEVPKEY_Device_IsPresent']
        ProblemCode = $data['DEVPKEY_Device_ProblemCode']
        NodeStatus = $data['DEVPKEY_Device_DevNodeStatus']
        Provider = $data['DEVPKEY_Device_DriverProvider']
        DriverVersion = $data['DEVPKEY_Device_DriverVersion']
        DriverInf = $inf
        MatchesBundleInf = $matchesBundleInf
    }
})
[ordered]@{Candidates = $rows.Count; Devices = $rows} | ConvertTo-Json -Depth 4
