param([string]$Cmd, [int]$X=0, [int]$Y=0, [int]$X2=0, [int]$Y2=0, [string]$Text="", [string]$Out="", [string]$Proc="tableau")
# Desktop automation helper for Tableau: screenshot, focus, click, keys.
Add-Type -AssemblyName System.Drawing, System.Windows.Forms
Add-Type @"
using System; using System.Runtime.InteropServices;
public class U {
 [DllImport("user32.dll")] public static extern bool SetCursorPos(int x,int y);
 [DllImport("user32.dll")] public static extern void mouse_event(int f,int x,int y,int d,int e);
 [DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr h);
 [DllImport("user32.dll")] public static extern bool ShowWindow(IntPtr h,int c);
 [DllImport("user32.dll")] public static extern bool SetProcessDPIAware();
 [DllImport("user32.dll")] public static extern void keybd_event(byte k,byte s,int f,int e);
}
"@
[U]::SetProcessDPIAware() | Out-Null
function Focus { $p = Get-Process $Proc -EA SilentlyContinue | ? MainWindowHandle -ne 0 | select -First 1
  if ($p) { [U]::ShowWindow($p.MainWindowHandle,3)|Out-Null; [U]::SetForegroundWindow($p.MainWindowHandle)|Out-Null; Start-Sleep -Milliseconds 300 } }
function Down { [U]::mouse_event(2,0,0,0,0) }  function Up { [U]::mouse_event(4,0,0,0,0) }
switch ($Cmd) {
 "focus" { Focus }
 "shot" {
   $b = [System.Windows.Forms.Screen]::PrimaryScreen.Bounds
   $bmp = New-Object System.Drawing.Bitmap $b.Width, $b.Height
   $g = [System.Drawing.Graphics]::FromImage($bmp); $g.CopyFromScreen(0,0,0,0,$bmp.Size)
   if ($Text -eq "small") { $sm = New-Object System.Drawing.Bitmap $bmp, 1280, 720; $sm.Save($Out); "small 1280x720 from $($b.Width)x$($b.Height)" }
   else { $bmp.Save($Out); "screen $($b.Width)x$($b.Height)" } }
 "click"  { Focus; [U]::SetCursorPos($X,$Y); Start-Sleep -Milliseconds 150; Down; Up }
 "dclick" { Focus; [U]::SetCursorPos($X,$Y); Start-Sleep -Milliseconds 150; Down; Up; Start-Sleep -Milliseconds 80; Down; Up }
 "rclick" { Focus; [U]::SetCursorPos($X,$Y); Start-Sleep -Milliseconds 150; [U]::mouse_event(8,0,0,0,0); [U]::mouse_event(16,0,0,0,0) }
 "move"   { [U]::SetCursorPos($X,$Y) }
 "keys"   { Focus; [System.Windows.Forms.SendKeys]::SendWait($Text) }
 "scroll" { Focus; [U]::SetCursorPos($X,$Y); [U]::mouse_event(0x0800,0,0,$Y2,0) }
}
