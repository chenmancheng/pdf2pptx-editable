# Read-only WPS Presentation verification. Run using pwsh.
param(
    [string]$Baseline='examples/edit040.csv',
    [string]$Prefix='examples/final040',
    [string]$Report='examples/wps040.csv'
)
$ErrorActionPreference='Stop'
if ([IO.Path]::GetExtension($Report) -ne '.csv') {throw 'Expected CSV destination'}
$tests=Import-Csv -LiteralPath $Baseline
$wps=New-Object -ComObject KWPP.Application
$results=foreach ($rate in 50,20) {
    $suffix=if ($rate -eq 20) {'-20'} else {''}
    $file=(Resolve-Path -LiteralPath "$Prefix$suffix.pptx").Path
    $records=@($tests | Where-Object Growth -eq $rate)
    if ($records.Count -ne 30) {throw "Missing cases for $rate"}
    foreach ($open in $wps.Presentations) {
        if ($open.FullName -eq $file) { throw "Close $file before testing" }
    }
    $deck=$wps.Presentations.Open($file,-1,0,0)
    try {
        if ($deck.Slides.Count -ne 45) {throw 'Unexpected slide count'}
        foreach ($case in $records) {
            $shape=$deck.Slides.Item([int]$case.Page).Shapes.Item([int]$case.Index)
            $frame=$shape.TextFrame
            $range=$frame.TextRange
            if ($shape.Id -ne $case.ShapeID -or $range.Text -cne $case.Edited) {
                throw "Shape or text mismatch on slide $($case.Page)"
            }
            $w=[double]$range.BoundWidth
            $h=[double]$range.BoundHeight
            if ($w -le 0 -or $h -le 0) {throw 'WPS returned empty bounds'}
            $x=[double]$range.BoundLeft-$shape.Left
            $y=[double]$range.BoundTop-$shape.Top
            $dx=[math]::Max($frame.MarginLeft-$x,$x+$w-$shape.Width+$frame.MarginRight)
            $dy=[math]::Max($frame.MarginTop-$y,$y+$h-$shape.Height+$frame.MarginBottom)
            [pscustomobject]@{
                Page=$case.Page;ShapeID=$shape.Id;Growth=$rate;FontPt=$range.Font.Size
                Width=$shape.Width;Height=$shape.Height;TextWidth=$w;TextHeight=$h
                OverflowX=[math]::Max($dx,0.0);OverflowY=[math]::Max($dy,0.0)
                Overflow=($dx -gt 0.01 -or $dy -gt 0.01)
            }
        }
    } finally { $deck.Close() }
}
$results | Export-Csv -LiteralPath $Report -Encoding utf8BOM
$results | Group-Object Growth,Overflow | Select-Object Name,Count
