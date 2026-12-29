# Windows 11 keeps windowless background processes on the slow efficiency cores. This asks for
# normal scheduling for one process tree. It changes speed only, never results.
#   scripts/full_speed.ps1 -Root <pid> [-Until <file>]   (-Until: repeat every 30 s until it exists)
param([Parameter(Mandatory)][int]$Root, [string]$Until)
Add-Type @"
using System; using System.Runtime.InteropServices;
public static class Qos {
  [StructLayout(LayoutKind.Sequential)] struct S { public uint Version, Control, State; }
  [DllImport("kernel32.dll")] static extern IntPtr OpenProcess(uint a, bool b, int id);
  [DllImport("kernel32.dll")] static extern bool SetProcessInformation(IntPtr h, int c, ref S s, int n);
  [DllImport("kernel32.dll")] static extern bool CloseHandle(IntPtr h);
  public static bool Set(int id) {
    IntPtr h = OpenProcess(0x0200, false, id); if (h == IntPtr.Zero) return false;
    S s = new S { Version = 1, Control = 1, State = 0 };
    bool ok = SetProcessInformation(h, 4, ref s, 12); CloseHandle(h); return ok; }
}
"@
do {
    $all = Get-CimInstance Win32_Process -Property ProcessId, ParentProcessId
    $tree = @($Root)
    for ($i = 0; $i -lt $tree.Count; $i++) {
        $tree += @($all | Where-Object { $_.ParentProcessId -eq $tree[$i] -and $tree -notcontains $_.ProcessId } | ForEach-Object { $_.ProcessId })
    }
    $n = @($tree | Where-Object { [Qos]::Set($_) }).Count
    if ($Until) { Start-Sleep 30 }
} while ($Until -and -not (Test-Path $Until))
"$n of $($tree.Count) processes set to normal scheduling"
