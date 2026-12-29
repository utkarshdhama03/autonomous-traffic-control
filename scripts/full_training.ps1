# Optional full training (README), step 2: 3 variants x 3 training seeds, then validation and the final
# test on new test seeds (20100-20109). Not run for the published results. Continues if started again.
#   scripts/full_training.ps1 [-Dir <folder with .venv>] [-WhatIf]     log in runs\full_training.log
param([string]$Dir = (Split-Path $PSScriptRoot), [switch]$WhatIf)
$cmds = @()
foreach ($k in 0, 1, 2) {
    foreach ($v in 'ippo', 'mappo', 'gat') { $cmds += "train configs/train/m5_$v.yaml --seed $k --name m5_${v}_s$k" }
}
$cmds += 'evaluate configs/eval/full_training/validation.yaml --run-dir runs/full_validation'
$tests = 'full_grid4p', 'full_grid6x6', 'full_greater_noida', 'full_greater_noida_current'
foreach ($t in $tests) { $cmds += "evaluate configs/eval/full_training/$t.yaml --allow-test --run-dir runs/$t" }
$cmds += "report --runs $(($tests | Where-Object { $_ -ne 'full_greater_noida_current' } | ForEach-Object { "runs/$_" }) -join ' ')"
$cmds
if (-not $WhatIf) { & (Join-Path $PSScriptRoot 'run_queue.ps1') -Dir $Dir -Log runs\full_training.log -Commands $cmds -Detach }
