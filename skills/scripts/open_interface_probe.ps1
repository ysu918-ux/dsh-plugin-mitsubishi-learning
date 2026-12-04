# open_interface_probe.ps1 — 三菱 GX Works3 官方 Open Interface 只读普查（1.5.0）
#
# 做什么：在 32 位宿主里实例化 6 个 GXW3Call coclass，统计每个类的 IDispatch 方法数，
#         并调用唯一一个不带 callid 参数的业务方法 GetOpenIFVersion。
#
# 不做什么：不调用任何带 byte[32] lpbCallID 的方法（那些在 PowerShell 后期绑定下必然
#         报 DISP_E_BADVARTYPE）；不打开工程；不启动 GX Works3 主窗口；不写任何文件。
#
# 必须在 32 位 PowerShell 里运行。64 位宿主会因为 DLL 是 PE32 而 CoCreateInstance 失败。
# 启动方式（64 位 pwsh 里执行）：
#   & "$env:SystemRoot\SysWOW64\WindowsPowerShell\v1.0\powershell.exe" -NoProfile -ExecutionPolicy Bypass -File <本文件>
#
# 参数：
#   -Json   输出机器可读 JSON
#
# 退出码：0 六类全部实例化成功；3 至少一类失败；4 宿主不是 32 位。

[CmdletBinding()]
param([switch]$Json)

$ErrorActionPreference = 'Stop'

$CLSIDS = [ordered]@{
    Project       = '{B8FB0F14-3102-4C45-BC50-DDD931402475}'
    Session       = '{6896A2FF-5F4E-4540-A167-00E220C5A521}'
    Communication = '{59F35404-36D9-4291-92DE-1E8F5F540F13}'
    Transmitter   = '{538F4CA5-CC9D-4E21-AA5E-AE293CDEAF9A}'
    Product       = '{8DA501E2-A5C2-48F5-9E18-B396FE88C5DC}'
    View          = '{9B637ECA-AD0C-44A8-A8DC-8D84AA631894}'
}

if ([Environment]::Is64BitProcess) {
    $msg = '当前宿主是 64 位，GXW3Call.dll 是 PE32(x86)，CoCreateInstance 会失败。' +
           '请改用 SysWOW64 下的 32 位 Windows PowerShell 运行本脚本。'
    if ($Json) {
        [pscustomobject]@{ host_bits = 64; error = 'need_32bit_host'; detail = $msg } | ConvertTo-Json -Compress
    } else {
        Write-Output ('FAIL：' + $msg)
    }
    exit 4
}

$result = [ordered]@{
    host_bits       = 32
    checked_at      = (Get-Date).ToString('yyyy-MM-dd HH:mm:ss')
    coclasses       = [ordered]@{}
    total_methods   = 0
    openif_version  = $null
    invoked_methods = @()
    failed          = @()
}

foreach ($name in $CLSIDS.Keys) {
    $clsid = $CLSIDS[$name]
    $entry = [ordered]@{ clsid = $clsid; methods = 0; ok = $false; error = $null }
    try {
        $type = [Type]::GetTypeFromCLSID([Guid]$clsid)
        $obj = [Activator]::CreateInstance($type)
        $methods = @($obj | Get-Member | Where-Object { $_.MemberType -eq 'Method' })
        $entry.methods = $methods.Count
        $entry.ok = $true
        $result.total_methods += $methods.Count

        if ($name -eq 'Product') {
            # GetOpenIFVersion 是唯一不带 byte[32] lpbCallID 的业务方法，可以安全调用
            $ver = 0
            try {
                $obj.GetOpenIFVersion([ref]$ver)
                $result.openif_version = $ver
                $result.invoked_methods += 'GetOpenIFVersion'
            } catch {
                $entry.error = 'GetOpenIFVersion: ' + $_.Exception.Message.Split([char]10)[0]
            }
        }

        try { [void][Runtime.InteropServices.Marshal]::ReleaseComObject($obj) } catch { }
    } catch {
        $entry.error = $_.Exception.Message.Split([char]10)[0]
        $result.failed += $name
    }
    $result.coclasses[$name] = $entry
}

if ($Json) {
    $result | ConvertTo-Json -Depth 5
} else {
    Write-Output '=== GX Works3 官方 Open Interface 只读普查 ==='
    Write-Output ("宿主位数 : " + $result.host_bits)
    Write-Output ''
    Write-Output ('{0,-15} {1,8}  {2}' -f '类', '方法数', '状态')
    foreach ($name in $result.coclasses.Keys) {
        $e = $result.coclasses[$name]
        $state = if ($e.ok) { 'OK' } else { 'FAILED  ' + $e.error }
        Write-Output ('{0,-15} {1,8}  {2}' -f $name, $e.methods, $state)
    }
    Write-Output ('{0,-15} {1,8}' -f '合计', $result.total_methods)
    Write-Output ''
    Write-Output ("GetOpenIFVersion : " + $(if ($null -ne $result.openif_version) { $result.openif_version } else { '未取到' }))
    Write-Output ''
    Write-Output '说明：以上是 IDispatch 可见方法数，含 7 个 IDispatch 基础方法；'
    Write-Output '     第三方 README 声称 302 个方法，与本机实测数不一致，本包以实测为准。'
    Write-Output '     只实例化了对象并读方法表，未打开工程、未调用带 callid 的方法、未写文件。'
    Write-Output '     验证层：第 2 层（依赖在位 + 对象可建），不是第 6 层。'
}

if ($result.failed.Count -gt 0) { exit 3 }
exit 0
