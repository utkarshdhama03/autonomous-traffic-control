# Optional full training (README), step 1: tunes all four baseline families for every network on the
# same two validation seeds (10000, 10001). Not run for the published results.
#   scripts/tune_all.ps1 -Dir <worktree> [-WhatIf]      log in runs\tune.log, finished when runs\tune.log.end
param([Parameter(Mandatory)][string]$Dir, [switch]$WhatIf)
$root = Split-Path $PSScriptRoot
function Get-Scenarios([string[]]$Patterns) {
    $Patterns | ForEach-Object { Get-ChildItem (Join-Path $root "configs/scenarios/$_") } |
        ForEach-Object { $_.FullName.Substring($root.Length + 1).Replace('\', '/') } | Sort-Object
}
$sets = [ordered]@{
    'tuning_single4p'      = @('single/single4p_high.yaml'), 'geometric'
    'tuning_single'        = @('single/single_normal.yaml'), 'fixed'
    'tuning_grid4p'        = @('grid4p/*.yaml', 'grid4p_extra/stress.yaml'), 'geometric'
    'tuning'               = @('*.yaml'), 'fixed'
    'tuning_grid6x6'       = @('heldout/grid6x6_*.yaml'), 'geometric'
    'tuning_greater_noida' = @('greater_noida/low_signalized.yaml', 'greater_noida/normal_signalized.yaml',
        'greater_noida/high_signalized.yaml', 'greater_noida/stress_signalized.yaml', 'greater_noida/surge_signalized.yaml'), 'geometric'
}
$cmds = @()
foreach ($k in $sets.Keys) {
    $cmds += "tune --seeds 2 --workers 10 --all-red $($sets[$k][1]) --out results/$k --scenarios $((Get-Scenarios $sets[$k][0]) -join ' ')"
}
$cmds
if (-not $WhatIf) { & (Join-Path $PSScriptRoot 'run_queue.ps1') -Dir $Dir -Log runs\tune.log -Commands $cmds -Detach }
