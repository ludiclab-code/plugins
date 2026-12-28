# 앱(pid)이 띄운 확인 창의 글을 읽고 버튼을 누른다: dialog.ps1 <pid> <yes|no|read>
param([int]$p,[string]$do='read')
[Console]::OutputEncoding=[Text.Encoding]::UTF8
Add-Type @'
using System;using System.Text;using System.Runtime.InteropServices;
public class W{public delegate bool E(IntPtr h,IntPtr l);[DllImport("user32.dll")]public static extern bool EnumWindows(E e,IntPtr l);[DllImport("user32.dll")]public static extern bool EnumChildWindows(IntPtr p,E e,IntPtr l);
[DllImport("user32.dll")]public static extern uint GetWindowThreadProcessId(IntPtr h,out uint p);[DllImport("user32.dll",CharSet=CharSet.Unicode)]public static extern int GetClassName(IntPtr h,StringBuilder s,int n);
[DllImport("user32.dll",CharSet=CharSet.Unicode)]public static extern int GetWindowText(IntPtr h,StringBuilder s,int n);[DllImport("user32.dll")]public static extern bool PostMessage(IntPtr h,uint m,IntPtr w,IntPtr l);
public static IntPtr Find(uint pid){IntPtr r=IntPtr.Zero;EnumWindows((h,l)=>{uint q;GetWindowThreadProcessId(h,out q);var s=new StringBuilder(64);GetClassName(h,s,64);if(q==pid&&s.ToString()=="#32770"){r=h;return false;}return true;},IntPtr.Zero);return r;}
public static string Text(IntPtr d){var o=new StringBuilder();EnumChildWindows(d,(h,l)=>{var s=new StringBuilder(2000);GetWindowText(h,s,2000);o.AppendLine(s.ToString());return true;},IntPtr.Zero);return o.ToString();}}
'@
$h=[IntPtr]::Zero; for($i=0;$i -lt 40 -and $h -eq [IntPtr]::Zero;$i++){ $h=[W]::Find($p); if($h -eq [IntPtr]::Zero){Start-Sleep -Milliseconds 200} }
if($h -eq [IntPtr]::Zero){'NO DIALOG';exit}
[W]::Text($h); if($do -eq 'yes'){[void][W]::PostMessage($h,0x111,[IntPtr]6,[IntPtr]0)} elseif($do -eq 'no'){[void][W]::PostMessage($h,0x111,[IntPtr]7,[IntPtr]0)}
