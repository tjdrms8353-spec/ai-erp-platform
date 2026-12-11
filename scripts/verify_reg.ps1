
$paths = @(
  'HKCU:\Software\Classes\*\shell\Devin으로 열기',
  'HKCU:\Software\Classes\Directory\shell\Devin으로 열기',
  'HKCU:\Software\Classes\Directory\Background\shell\Devin으로 열기'
)
foreach ($p in $paths) {
  Write-Output ("=== " + $p + " ===")
  $item = Get-ItemProperty -LiteralPath $p
  Write-Output ("Default: " + $item.'(default)')
  Write-Output ("Icon: " + $item.Icon)
  $cmd = Get-ItemProperty -LiteralPath ($p + '\command')
  Write-Output ("Command: " + $cmd.'(default)')
  Write-Output ""
}
