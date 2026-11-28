# setup_client.ps1 - 在 Windows 11 虚拟机里配置并自检服务端
#
# 用法（在虚拟机里，仓库根目录或任意位置执行）：
#     powershell -ExecutionPolicy Bypass -File tools\lab\setup_client.ps1 -HostIP 192.168.111.1 -Port 8080
#
# 它会：
#   1. 检查本机 IP / 到主机的 TCP 连通性
#   2. 写入 server\config.json
#   3. 如果装了 python，跑一次 --check 并回显日志尾部
param(
    [Parameter(Mandatory = $true)][string]$HostIP,
    [int]$Port = 8080,
    [switch]$NoWrite
)

$ErrorActionPreference = 'Continue'
$root = Resolve-Path (Join-Path $PSScriptRoot '..\..')
$serverDir = Join-Path $root 'server'
$configFile = Join-Path $serverDir 'config.json'

Write-Host "===== 1. 本机 IPv4 =====" -ForegroundColor Cyan
Get-NetIPAddress -AddressFamily IPv4 |
    Where-Object { $_.IPAddress -notlike '127.*' -and $_.IPAddress -notlike '169.254.*' } |
    Select-Object InterfaceAlias, IPAddress | Format-Table -AutoSize | Out-String | Write-Host

Write-Host "===== 2. 测试到监听端 $HostIP`:$Port =====" -ForegroundColor Cyan
$probe = Test-NetConnection -ComputerName $HostIP -Port $Port -WarningAction SilentlyContinue
if ($probe.TcpTestSucceeded) {
    Write-Host "TCP 可达：$HostIP`:$Port" -ForegroundColor Green
} else {
    Write-Host "TCP 不可达：$HostIP`:$Port" -ForegroundColor Red
    Write-Host "先确认：监听端已启动且绑 0.0.0.0、主机防火墙已放行、虚拟机网络模式与 IP 对得上。" -ForegroundColor Yellow
}

Write-Host "===== 3. 写入 config.json =====" -ForegroundColor Cyan
$cfg = [ordered]@{
    '_note'             = 'lab test'
    'listener_host'     = $HostIP
    'listener_port'     = $Port
    'reconnect_interval' = 10
}
$json = $cfg | ConvertTo-Json
if ($NoWrite) {
    Write-Host "(NoWrite) 将要写入 $configFile :" -ForegroundColor DarkGray
    Write-Host $json
} else {
    # 必须写无 BOM 的 UTF-8：PS 5.1 的 Set-Content -Encoding UTF8 会加 BOM
    [System.IO.File]::WriteAllText($configFile, $json, (New-Object System.Text.UTF8Encoding($false)))
    Write-Host "已写入 $configFile" -ForegroundColor Green
}

Write-Host "===== 4. 自检 --check =====" -ForegroundColor Cyan
$py = Get-Command python -ErrorAction SilentlyContinue
if (-not $py) {
    Write-Host "本机没有 python，跳过 --check；可直接运行 reverse_client.exe（需先打包）。" -ForegroundColor Yellow
    return
}

# 让子进程按 UTF-8 输出，避免中文在 PS 5.1 控制台变乱码
$prevIO = $env:PYTHONIOENCODING
$env:PYTHONIOENCODING = 'utf-8'
try { [Console]::OutputEncoding = [System.Text.Encoding]::UTF8 } catch { }

Push-Location $serverDir
try {
    # 显式带 --host/--port：确保测的就是目标地址，不受 config.json 影响
    & $py.Source reverse_client.py --check --host $HostIP --port $Port
    $rc = $LASTEXITCODE
    Write-Host "`n--check 退出码: $rc  (0=链路可用)" -ForegroundColor $(if ($rc -eq 0) { 'Green' } else { 'Red' })
    $log = Join-Path $serverDir 'reverse_client.log'
    if (Test-Path $log) {
        Write-Host "`n--- reverse_client.log 末尾 12 行 ---" -ForegroundColor Cyan
        Get-Content $log -Tail 12 -Encoding UTF8
    }
} finally {
    Pop-Location
    $env:PYTHONIOENCODING = $prevIO
}
