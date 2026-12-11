
$paths = @(
  'HKCU:\Software\Classes\*\shell\Devin으로 열기',
  'HKCU:\Software\Classes\Directory\shell\Devin으로 열기',
  'HKCU:\Software\Classes\Directory\Background\shell\Devin으로 열기'
)
foreach ($p in $paths) {
  Write-Output ("=== " + $p + " ===")
  $k = Get-Item -LiteralPath $p
  Write-Output ("ValueNames: " + ($k.GetValueNames() -join ", "))
  Write-Output ("(default) raw: " + $k.GetValue(''))
  foreach ($v in $k.GetValueNames()) { Write-Output ("  " + $v + " = " + $k.GetValue($v)) }
  Write-Output ("Subkeys: " + ($k.GetSubKeyNames() -join ", "))
  foreach ($s in $k.GetSubKeyNames()) {
    $sk = $k.OpenSubKey($s)
    Write-Output ("  sub '" + $s + "' (default) = " + $sk.GetValue(''))
  }
  Write-Output ""
}
