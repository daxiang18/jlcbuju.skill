param(
    [Parameter(Mandatory)][string]$Project,          # 工程名
    [ValidateSet('arc','line')][string]$Shape = 'arc',
    [string]$ProcessName = 'lceda-pro'
)
# 桌面客户端加泪滴：接口没有这个功能，用 Windows 界面自动化点「工具 → 泪滴... → 应用」。
# 只认标题里是这个工程的那一个可见窗口；会把它临时置顶几秒，不抢焦点、不移动鼠标。由 pours.py teardrop 调用。
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
Add-Type -AssemblyName UIAutomationClient
Add-Type -Namespace JB -Name Win -MemberDefinition '[DllImport("user32.dll")] public static extern bool SetWindowPos(IntPtr h, IntPtr after, int x, int y, int cx, int cy, uint flags); [DllImport("user32.dll")] public static extern bool ShowWindow(IntPtr h, int cmd);'
$A = [System.Windows.Automation.AutomationElement]
$dialogMark = '圆形焊盘/过孔'
$titlePattern = '(^|[\\/*])' + [regex]::Escape($Project) + '(\.\w+)?\s*(\||$)'      # 本地工程的标题是完整路径，云端工程是工程名
$script:win = $null
function Get-Window {
    if ($script:win) { return $script:win }
    $ids = @(Get-Process $ProcessName -ErrorAction SilentlyContinue | ForEach-Object { $_.Id })
    $wins = @($A::RootElement.FindAll([System.Windows.Automation.TreeScope]::Children, [System.Windows.Automation.Condition]::TrueCondition) |
        Where-Object { $_.Current.ProcessId -in $ids -and $_.Current.Name -match $titlePattern })
    if ($wins.Count -ne 1) { throw "需要正好一个打开了「$Project」的可见窗口，现在有 $($wins.Count) 个" }
    $script:win = $wins[0]
    $script:win
}
function Get-Nodes {
    (Get-Window).FindAll([System.Windows.Automation.TreeScope]::Descendants, [System.Windows.Automation.Condition]::TrueCondition)
}
function Invoke-Node($node) {
    foreach ($step in 1..3) {
        $names = @($node.GetSupportedPatterns() | ForEach-Object { $_.ProgrammaticName })
        if ($names -contains 'InvokePatternIdentifiers.Pattern') {
            $node.GetCurrentPattern([System.Windows.Automation.InvokePattern]::Pattern).Invoke(); return
        }
        if ($names -contains 'SelectionItemPatternIdentifiers.Pattern') {
            $node.GetCurrentPattern([System.Windows.Automation.SelectionItemPattern]::Pattern).Select(); return
        }
        $node = [System.Windows.Automation.TreeWalker]::ControlViewWalker.GetParent($node)
    }
    throw '这个界面元素不支持自动点击'
}
function Click([string]$Pattern) {
    $hits = @(Get-Nodes | Where-Object { $_.Current.Name -match $Pattern -and -not $_.Current.IsOffscreen })
    if ($hits.Count -lt 1) { throw "界面上找不到「$Pattern」" }
    Invoke-Node $hits[0]
    Start-Sleep -Milliseconds 900
}
# 窗口被挡住时客户端不绘制界面，也就没有菜单可点：先临时置顶，等菜单出现，做完还原
$w = Get-Window
$wp = $w.GetCurrentPattern([System.Windows.Automation.WindowPattern]::Pattern)
if ($wp.Current.WindowVisualState -eq 'Minimized') { $wp.SetWindowVisualState('Normal') }
$handle = [IntPtr]$w.Current.NativeWindowHandle
function Set-Top([int]$mode) { [void][JB.Win]::SetWindowPos($handle, [IntPtr]$mode, 0, 0, 0, 0, 0x13) }     # 0x13：不移动、不改大小、不抢焦点
Set-Top -1
try {
# 后台打开的窗口有时一直是白屏：最小化再还原（不抢焦点）能让它重新绘制
foreach ($i in 1..12) {
    if (@(Get-Nodes | Where-Object { $_.Current.Name -match '^工具(\s*\(T\))?$' }).Count) { break }
    if ($i -in 2, 7) { [void][JB.Win]::ShowWindow($handle, 6); Start-Sleep -Milliseconds 700; [void][JB.Win]::ShowWindow($handle, 4); Set-Top -1 }
    Start-Sleep -Seconds 1
}
if ($dialogMark -notin (Get-Nodes).Current.Name) {
    Click '^工具(\s*\(T\))?$'
    Click '^泪滴(\.\.\.|…)?$'
}
$want = @('新增', '全部', $(if ($Shape -eq 'arc') { '圆弧' } else { '线条' }))
$radios = @(Get-Nodes | Where-Object { $_.Current.ControlType.ProgrammaticName -eq 'ControlType.RadioButton' })
foreach ($name in $want) {
    $r = @($radios | Where-Object { $_.Current.Name -eq $name })
    if (-not $r) { throw "泪滴对话框里没有选项「$name」" }
    if (-not $r[0].GetCurrentPropertyValue([System.Windows.Automation.SelectionItemPattern]::IsSelectedProperty)) { Invoke-Node $r[0]; Start-Sleep -Milliseconds 300 }
}
Click '^应用$'
Start-Sleep -Seconds 6
if ($dialogMark -in (Get-Nodes).Current.Name) { Click '^(取消|关闭)$' }
Write-Output 'applied'
} finally { Set-Top -2 }
