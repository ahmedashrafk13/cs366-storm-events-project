param([string]$Pptx, [string]$OutDir, [string]$Docx, [string]$Pdf)
if ($Pptx) {
  $app = New-Object -ComObject PowerPoint.Application
  $pres = $app.Presentations.Open($Pptx, $true, $false, $false)
  New-Item -ItemType Directory -Force $OutDir | Out-Null
  $i = 1; foreach ($s in $pres.Slides) { $s.Export("$OutDir\slide_$('{0:D2}' -f $i).png", "PNG", 1600, 900); $i++ }
  $pres.Close(); $app.Quit(); "exported $($i-1) slides"
}
if ($Docx) {
  $w = New-Object -ComObject Word.Application; $w.Visible = $false
  $d = $w.Documents.Open($Docx, $false, $true)
  $d.SaveAs([ref]$Pdf, [ref]17); $d.Close([ref]0); $w.Quit(); "pdf saved"
}
