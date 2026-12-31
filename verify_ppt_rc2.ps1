# Export an entire regression deck and optionally test edits using PowerPoint.
param(
    [string]$Source='examples/v033-live/中班.pptx',
    [string]$Output='examples/rc2/ppt-base',
    [switch]$Edit
)
$ErrorActionPreference='Stop'
$office=New-Object -ComObject PowerPoint.Application
$path=(Resolve-Path -LiteralPath $Source).Path
foreach ($opened in $office.Presentations) {
    if ($opened.FullName -eq $path) {throw "Close $path before testing"}
}
$folder=(New-Item -ItemType Directory -Path $Output -Force).FullName
$deck=$office.Presentations.Open($path,-1,-1,0)
try {
    if ($deck.Slides.Count -ne 45) {throw 'Unexpected slide count'}
    $height=[int][Math]::Round(1280*$deck.PageSetup.SlideHeight/$deck.PageSetup.SlideWidth)
    for ($i=1; $i -le $deck.Slides.Count; $i++) {
        $deck.Slides.Item($i).Export((Join-Path $folder "$i.png"),"PNG",1280,$height)
    }
    "Exported $($deck.Slides.Count) slides at 1280x$height with PowerPoint $($office.Version)"
} finally {
    $deck.Saved=-1
    $deck.Close()
}
if ($Edit) {
    & "$PSScriptRoot/verify040.ps1" -Source $Source -Prefix (Join-Path $folder 'direct')
}
