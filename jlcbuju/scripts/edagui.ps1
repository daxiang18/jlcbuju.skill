param(
    [ValidateSet("cap", "click", "rclick", "key")]
    [string]$Action = "cap",
    [int]$X = 0,
    [int]$Y = 0,
    [string]$Out = "eda_win.png",
    [int]$WaitMs = 500,
    [string]$ProcessName = "lceda-pro"
)
# DPI-aware PrintWindow capture & silent PostMessage click helper for EasyEDA Pro DOM modals.
# Coordinates ($X, $Y) are relative to the captured window image (top-left = 0, 0).
# Note: Top-level OS/Electron menu bar items still require briefly focusing the window.
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Drawing
Add-Type @"
using System;
using System.Text;
using System.Runtime.InteropServices;
public class EdaGui {
    public delegate bool EnumChildProc(IntPtr hWnd, IntPtr lParam);
    [StructLayout(LayoutKind.Sequential)] public struct RECT { public int Left, Top, Right, Bottom; }
    [StructLayout(LayoutKind.Sequential)] public struct POINT { public int X, Y; }
    [DllImport("user32.dll")] public static extern bool GetWindowRect(IntPtr hWnd, out RECT lpRect);
    [DllImport("user32.dll")] public static extern bool PrintWindow(IntPtr hWnd, IntPtr hdcBlt, uint nFlags);
    [DllImport("user32.dll")] public static extern IntPtr SetProcessDpiAwarenessContext(IntPtr dpiContext);
    [DllImport("user32.dll")] public static extern bool EnumChildWindows(IntPtr hWndParent, EnumChildProc lpEnumFunc, IntPtr lParam);
    [DllImport("user32.dll", CharSet=CharSet.Auto)] public static extern int GetClassName(IntPtr hWnd, StringBuilder lpClassName, int nMaxCount);
    [DllImport("user32.dll")] public static extern bool ScreenToClient(IntPtr hWnd, ref POINT lpPoint);
    [DllImport("user32.dll")] public static extern bool PostMessage(IntPtr hWnd, uint Msg, IntPtr wParam, IntPtr lParam);
}
"@
[EdaGui]::SetProcessDpiAwarenessContext([IntPtr](-4)) | Out-Null

$proc = Get-Process -Name $ProcessName -ErrorAction SilentlyContinue |
    Where-Object { $_.MainWindowHandle -ne 0 } |
    Select-Object -First 1
if (-not $proc) { throw "No visible window found for process '$ProcessName'." }
$hwnd = $proc.MainWindowHandle

$r = New-Object EdaGui+RECT
[EdaGui]::GetWindowRect($hwnd, [ref]$r) | Out-Null
$target = $hwnd
[EdaGui]::EnumChildWindows($hwnd, {
    param($ch, $lp)
    $sb = New-Object System.Text.StringBuilder 256
    [EdaGui]::GetClassName($ch, $sb, 256) | Out-Null
    if ($sb.ToString() -eq 'Chrome_RenderWidgetHostHWND') { $script:target = $ch }
    return $true
}, [IntPtr]::Zero) | Out-Null

function Click-Img([int]$ix, [int]$iy, [bool]$right=$false) {
    $pt = New-Object EdaGui+POINT
    $pt.X = $r.Left + $ix; $pt.Y = $r.Top + $iy
    [EdaGui]::ScreenToClient($target, [ref]$pt) | Out-Null
    $lp = [IntPtr](($pt.Y -shl 16) -bor ($pt.X -band 0xFFFF))
    [EdaGui]::PostMessage($target, 0x0200, [IntPtr]::Zero, $lp) | Out-Null
    Start-Sleep -Milliseconds 60
    if ($right) {
        [EdaGui]::PostMessage($target, 0x0204, [IntPtr]2, $lp) | Out-Null
        Start-Sleep -Milliseconds 50
        [EdaGui]::PostMessage($target, 0x0205, [IntPtr]0, $lp) | Out-Null
    } else {
        [EdaGui]::PostMessage($target, 0x0201, [IntPtr]1, $lp) | Out-Null
        Start-Sleep -Milliseconds 50
        [EdaGui]::PostMessage($target, 0x0202, [IntPtr]0, $lp) | Out-Null
    }
}

function Save-Cap([string]$path) {
    $full = [System.IO.Path]::GetFullPath($path)
    $dir = [System.IO.Path]::GetDirectoryName($full)
    if ($dir -and -not (Test-Path $dir)) { New-Item -ItemType Directory -Path $dir -Force | Out-Null }
    $w = $r.Right - $r.Left; $h = $r.Bottom - $r.Top
    $bmp = New-Object System.Drawing.Bitmap $w, $h
    $g = [System.Drawing.Graphics]::FromImage($bmp)
    $hdc = $g.GetHdc()
    [EdaGui]::PrintWindow($hwnd, $hdc, 2) | Out-Null
    $g.ReleaseHdc($hdc)
    $bmp.Save($full, [System.Drawing.Imaging.ImageFormat]::Png)
    $g.Dispose(); $bmp.Dispose()
}

if ($Action -eq "click") {
    Click-Img $X $Y $false
    Start-Sleep -Milliseconds $WaitMs
    Save-Cap $Out
} elseif ($Action -eq "rclick") {
    Click-Img $X $Y $true
    Start-Sleep -Milliseconds $WaitMs
    Save-Cap $Out
} elseif ($Action -eq "cap") {
    Save-Cap $Out
} elseif ($Action -eq "key") {
    [EdaGui]::PostMessage($target, 0x0100, [IntPtr]$X, [IntPtr]0) | Out-Null
    Start-Sleep -Milliseconds 40
    [EdaGui]::PostMessage($target, 0x0101, [IntPtr]$X, [IntPtr]0) | Out-Null
    Start-Sleep -Milliseconds $WaitMs
    Save-Cap $Out
}
Write-Output "OK $Action hwnd=$hwnd rect=($($r.Left),$($r.Top),$($r.Right),$($r.Bottom)) ($X,$Y) -> $Out"
