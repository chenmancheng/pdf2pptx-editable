# WPS native rendering and direct-edit round trip. Requires verify040.ps1 baseline records.
param(
    [string]$Source='examples/v033-live/中班.pptx',
    [string]$Output='examples/rc2/wps-base',
    [string]$Cases='examples/edit040.csv',
    [switch]$SkipImages,
    [switch]$SkipEdits
)
$ErrorActionPreference='Stop'
$wps=New-Object -ComObject KWPP.Application
function Open-WpsDeck([string]$Path) {
    $file=(Resolve-Path -LiteralPath $Path).Path
    foreach ($open in $wps.Presentations) {
        if ($open.FullName -eq $file) { throw "Close $file before testing" }
    }
    $deck=$wps.Presentations.Open($file,-1,0,0)
    if ($deck.Slides.Count -ne 45) { $deck.Close(); throw 'Unexpected slide count' }
    return $deck
}
$folder=(New-Item -ItemType Directory -Path $Output -Force).FullName
if (!$SkipImages) {
    $deck=Open-WpsDeck $Source
    try {
        $height=[int][Math]::Round(1280*$deck.PageSetup.SlideHeight/$deck.PageSetup.SlideWidth)
        foreach ($page in 1..45) {
            $path=Join-Path $folder "$page.png"
            $deck.Slides.Item($page).Export($path,'PNG',1280,$height)
            if (!(Test-Path -LiteralPath $path)) { throw "Missing render: $path" }
        }
    } finally { $deck.Close() }
}
if ($SkipEdits) { return }
$tests=Import-Csv -LiteralPath $Cases
function Get-TestShape($presentation,$record) {
    $slide=$presentation.Slides.Item([int]$record.Page)
    $shape=$slide.Shapes.Item([int]$record.Index)
    if ($shape.Id -ne $record.ShapeID) {
        $shape=$slide.Shapes | Where-Object { $_.Id -eq $record.ShapeID } | Select-Object -First 1
    }
    if (!$shape) { throw "Missing shape on slide $($record.Page)" }
    return $shape
}
$results=foreach ($rate in ($tests.Growth | Select-Object -Unique)) {
    $records=@($tests | Where-Object Growth -eq $rate)
    $target=Join-Path $folder "edited-$rate.pptx"
    if (Test-Path -LiteralPath $target) { throw "Use a new -Output, $target exists" }
    $deck=Open-WpsDeck $Source
    try {
        foreach ($case in $records) {
            $shape=Get-TestShape $deck $case
            $range=$shape.TextFrame.TextRange
            if ($range.Text -cne $case.Original) {throw "Original mismatch on slide $($case.Page)"}
            $range.Text=$case.Edited
        }
        $deck.SaveCopyAs($target,24)
    } finally { $deck.Saved=-1; $deck.Close() }
    $deck=Open-WpsDeck $target
    try {
        foreach ($case in $records) {
            $shape=Get-TestShape $deck $case
            $frame=$shape.TextFrame
            $range=$frame.TextRange
            if ($range.Text -cne $case.Edited) { throw "Edited mismatch on slide $($case.Page)" }
            $angle=$shape.Rotation
            if ($angle -ne 0) { $shape.Rotation=0 }
            $w=[double]$range.BoundWidth
            $h=[double]$range.BoundHeight
            if ($w -le 0 -or $h -le 0) {throw 'WPS returned empty bounds'}
            $x=[double]$range.BoundLeft-$shape.Left
            $y=[double]$range.BoundTop-$shape.Top
            $dx=[math]::Max($frame.MarginLeft-$x,$x+$w-$shape.Width+$frame.MarginRight)
            $dy=[math]::Max($frame.MarginTop-$y,$y+$h-$shape.Height+$frame.MarginBottom)
            [pscustomobject]@{
                Page=$case.Page;ShapeID=$shape.Id;Growth=$rate;FontPt=$range.Font.Size
                Width=$shape.Width;Height=$shape.Height;TextWidth=$w;TextHeight=$h;Angle=$angle
                OverflowX=[math]::Max($dx,0.0);OverflowY=[math]::Max($dy,0.0)
                Overflow=($dx -gt 0.01 -or $dy -gt 0.01)
            }
        }
    } finally { $deck.Saved=-1; $deck.Close() }
}
$results | Export-Csv -LiteralPath (Join-Path $folder 'titles.csv') -Encoding utf8BOM
$results | Group-Object Growth,Overflow | Select-Object Name,Count
