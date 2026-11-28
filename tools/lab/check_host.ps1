# check_host.ps1 - 主机（监听端）侧环境检查
#
# 用法（普通权限即可看信息）：
#     powershell -ExecutionPolicy Bypass -File tools\lab\check_host.ps1
#
# 加防火墙规则（需要管理员）：
#     powershell -ExecutionPolicy Bypass -File tools\lab\check_host.ps1 -Port 8080 -ApplyFirewall
#
param(
    [int]$Port = 8080,
    [switch]$ApplyFirewall
)

$ErrorActionPreference = 'Continue'

Write-Host "===== 1. 网卡与 IPv4（虚拟机该连哪个地址）=====" -ForegroundColor Cyan
$ips = Get-NetIPAddress -AddressFamily IPv4 |
    Where-Object { $_.IPAddress -notlike '127.*' -and $_.IPAddress -notlike '169.254.*' } |
    Sort-Object InterfaceAlias

foreach ($ip in $ips) {
    $adapter = Get-NetAdapter -InterfaceIndex $ip.InterfaceIndex -ErrorAction SilentlyContinue
    $role = switch -Regex ($adapter.InterfaceDescription) {
        'VMware.*VMnet8' { 'VMware NAT  → 虚拟机里连这个地址（推荐）' }
        'VMware.*VMnet1' { 'VMware 仅主机' }
        'VMware.*VMnet0' { 'VMware 桥接' }
        'Hyper-V'        { 'Hyper-V 虚拟交换机' }
        default          { '' }
    }
    "{0,-46} {1,-16} {2}" -f $adapter.InterfaceDescription, $ip.IPAddress, $role
}

Write-Host "`n===== 2. 网络类别（决定防火墙用哪套规则）=====" -ForegroundColor Cyan
Get-NetConnectionProfile | Select-Object InterfaceAlias, Name, NetworkCategory |
    Format-Table -AutoSize | Out-String | Write-Host
Write-Host "提示：VMware 的 VMnet 网卡通常显示为“未识别网络”，按 Public 处理。" -ForegroundColor DarkGray

Write-Host "===== 3. 端口 $Port 当前状态 =====" -ForegroundColor Cyan
$listen = Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue
if ($listen) {
    $proc = Get-Process -Id $listen.OwningProcess -ErrorAction SilentlyContinue
    "正在监听: {0}:{1}  PID={2} ({3})" -f $listen.LocalAddress, $listen.LocalPort, $listen.OwningProcess, $proc.ProcessName
    if ($listen.LocalAddress -ne '0.0.0.0') {
        Write-Host "警告：只绑定了 $($listen.LocalAddress)，虚拟机可能连不进来。监听地址应为 0.0.0.0。" -ForegroundColor Yellow
    }
} else {
    "空闲（监听端还没启动）"
}

Write-Host "`n===== 4. 现有相关防火墙规则 =====" -ForegroundColor Cyan
Get-NetFirewallRule -Direction Inbound -Enabled True -ErrorAction SilentlyContinue |
    Where-Object { $_.DisplayName -match "WSM|$Port|python|webshell" } |
    Select-Object DisplayName, Profile, Action | Format-Table -AutoSize | Out-String | Write-Host

$ruleName = "WSM Lab TCP $Port"
$exists = Get-NetFirewallRule -DisplayName $ruleName -ErrorAction SilentlyContinue
if ($exists) {
    Write-Host "已存在规则：$ruleName" -ForegroundColor Green
} else {
    Write-Host "缺少端口放行规则。管理员 PowerShell 执行：" -ForegroundColor Yellow
    Write-Host "  New-NetFirewallRule -DisplayName `"$ruleName`" -Direction Inbound -Protocol TCP -LocalPort $Port -Action Allow -Profile Any" -ForegroundColor White
    if ($ApplyFirewall) {
        try {
            New-NetFirewallRule -DisplayName $ruleName -Direction Inbound -Protocol TCP `
                -LocalPort $Port -Action Allow -Profile Any -ErrorAction Stop | Out-Null
            Write-Host "已添加规则：$ruleName" -ForegroundColor Green
        } catch {
            Write-Host "添加失败（需要管理员权限）：$($_.Exception.Message)" -ForegroundColor Red
        }
    }
}

Write-Host "`n===== 5. VPN / 代理检查（会抢路由）=====" -ForegroundColor Cyan
$vpn = Get-NetAdapter | Where-Object { $_.Status -eq 'Up' -and $_.InterfaceDescription -match 'VPN|TAP|WireGuard|OpenVPN|Surfshark' }
if ($vpn) {
    $vpn | Select-Object Name, InterfaceDescription, Status | Format-Table -AutoSize | Out-String | Write-Host
    Write-Host "警告：有 VPN 网卡处于活动状态，可能抢走虚拟网段路由，测试前先断开。" -ForegroundColor Yellow
} else {
    "未发现活动 VPN 网卡"
}

Write-Host "`n===== 6. 给虚拟机的建议配置 =====" -ForegroundColor Cyan
$nat = $ips | Where-Object { $_.InterfaceAlias -match 'VMnet8' } | Select-Object -First 1
if ($nat) {
    "虚拟机网络选 NAT(VMnet8) 时，config.json 写: `"listener_host`": `"$($nat.IPAddress)`", `"listener_port`": $Port"
}
$lan = Get-NetIPConfiguration | Where-Object { $_.IPv4DefaultGateway -ne $null } | Select-Object -First 1
if ($lan) {
    "虚拟机网络选 桥接(VMnet0) 时，config.json 写: `"listener_host`": `"$($lan.IPv4Address.IPAddress)`", `"listener_port`": $Port"
}
