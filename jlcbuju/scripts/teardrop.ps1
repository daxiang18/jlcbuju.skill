param([Parameter(Mandatory)][ValidatePattern('^JLCBUJU-TEST-[a-zA-Z0-9_-]+$')][string]$Project,
      [switch]$Apply)
$ErrorActionPreference='Stop'
Add-Type -AssemblyName UIAutomationClient
function Get-PracticeControls {
    $wins=@(Get-Process lceda-pro|Where-Object {$_.MainWindowTitle.StartsWith("$Project | ")})
    if($wins.Count -ne 1){throw 'Select a single visible practice window'}
    $root=[System.Windows.Automation.AutomationElement]::FromHandle($wins[0].MainWindowHandle)
    $root.FindAll([System.Windows.Automation.TreeScope]::Descendants,[System.Windows.Automation.Condition]::TrueCondition)
}
function Invoke-PracticeCommand([string]$Label){
    $hits=@(Get-PracticeControls|Where-Object {$_.Current.Name -match $Label -and !$_.Current.IsOffscreen})
    if($hits.Count -ne 1){throw "Ambiguous or missing command $Label"}
    $node=$hits[0]
    foreach($step in 1..2){
        if($node.GetSupportedPatterns().ProgrammaticName -contains 'InvokePatternIdentifiers.Pattern'){
            $node.GetCurrentPattern([System.Windows.Automation.InvokePattern]::Pattern).Invoke()
            Start-Sleep -Milliseconds 900
            return
        }
        $node=[System.Windows.Automation.TreeWalker]::ControlViewWalker.GetParent($node)
    }
    throw 'Unsupported action'
}
$nodes=Get-PracticeControls
if(!($nodes.Current.Name -contains '圆形焊盘/过孔')){
    Invoke-PracticeCommand '^工具$'
    Invoke-PracticeCommand '^泪滴(\.\.\.|…)?$'
}
$nodes=Get-PracticeControls
$selected=@($nodes|Where-Object {$_.Current.ControlType.ProgrammaticName -eq 'ControlType.RadioButton' -and
    $_.GetCurrentPropertyValue([System.Windows.Automation.SelectionItemPattern]::IsSelectedProperty)}|ForEach-Object {$_.Current.Name})
foreach($key in '新增','全部','圆弧'){
    if($key -notin $selected){throw "Check dialog option $key"}
}
if('圆形焊盘/过孔' -notin $nodes.Current.Name){throw 'Unexpected dialog'}
if($Apply){
    Invoke-PracticeCommand '^应用$'
    Start-Sleep -Seconds 6
    $nodes=Get-PracticeControls
    if('圆形焊盘/过孔' -in $nodes.Current.Name){Invoke-PracticeCommand '^取消$'}
    Write-Output 'Requested teardrops. Rebuild copper, run DRC and check saved TEARDROP records.'
}else{Write-Output 'Preview only. Inspect settings and run with -Apply.'}
