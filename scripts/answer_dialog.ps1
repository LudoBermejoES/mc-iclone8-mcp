# Fallback when the plugin's answer_dialog cannot reach a dialog (not Qt, or old plugin code
# loaded): press a button in an iClone window whose text matches, via Windows UI Automation.
#   powershell -NoProfile -ExecutionPolicy Bypass -File answer_dialog.ps1 -Match "bake" [-Button Cancel] [-List]
param([string]$Match = ".", [string]$Button = "Cancel", [switch]$List)
Add-Type -AssemblyName UIAutomationClient, UIAutomationTypes
$A = [System.Windows.Automation.AutomationElement]
$process = Get-Process iClone -ErrorAction Stop | Select-Object -First 1
$windows = $A::RootElement.FindAll([System.Windows.Automation.TreeScope]::Children,
    (New-Object System.Windows.Automation.PropertyCondition($A::ProcessIdProperty, $process.Id)))
foreach ($window in $windows) {
    $all = $window.FindAll([System.Windows.Automation.TreeScope]::Descendants, [System.Windows.Automation.Condition]::TrueCondition)
    $buttons = @($all | Where-Object { $_.Current.ControlType.ProgrammaticName -eq "ControlType.Button" -and $_.Current.Name })
    $texts = @($all | Where-Object { $_.Current.ControlType.ProgrammaticName -eq "ControlType.Text" } | ForEach-Object { $_.Current.Name })
    if ($buttons.Count -eq 0 -or $buttons.Count -gt 6 -or -not (($texts -join " ") -match $Match)) { continue }
    if ($List) { "{0} | {1} | buttons: {2}" -f $window.Current.Name, ($texts -join " "), (($buttons | ForEach-Object { $_.Current.Name }) -join ", "); continue }
    $target = $buttons | Where-Object { $_.Current.Name -eq $Button } | Select-Object -First 1
    if ($null -eq $target) { "no '$Button' button in: $($texts -join ' ')"; exit 1 }
    $target.GetCurrentPattern([System.Windows.Automation.InvokePattern]::Pattern).Invoke()
    "pressed $Button in: $($texts -join ' ')"
    exit 0
}
if (-not $List) { "no iClone dialog matches '$Match'"; exit 1 }
