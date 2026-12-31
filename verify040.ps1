# Run with pwsh. Without arguments, prepare two independent edited copies.
# Pass -Check path.pptx -Growth 20 (or 50) to assess a repaired copy.
param(
  [string]$Source='examples/v033-live/中班.pptx',
  [string]$Prefix='examples/edit040',
  [string]$Check,
  [ValidateSet(20,50)][int]$Growth=50,
  [string]$Report
)
$ErrorActionPreference='Stop'
# Evenly distributed, with the contents page and a repeated title replaced by unique headings.
$pages=1,2,3,6,8,9,10,12,13,15,16,18,19,21,22,24,25,27,28,30,31,33,34,36,37,39,40,42,43,45
$office=New-Object -ComObject PowerPoint.Application
function Open-TestDeck([string]$path) {
    $file=(Resolve-Path -LiteralPath $path).Path
    foreach ($opened in $office.Presentations) {
        if ($opened.FullName -eq $file) { throw "Close the file before testing $file" }
    }
    $office.Presentations.Open($file,-1,-1,0)
}
function Measure-Title($presentation,$record) {
    $slide=$presentation.Slides.Item([int]$record.Page)
    $item=$slide.Shapes.Item([int]$record.Index)
    if ($item.Id -ne $record.ShapeID) {
        $item=$slide.Shapes | Where-Object { $_.Id -eq $record.ShapeID } | Select-Object -First 1
    }
    if (!$item) { throw "Missing shape on page $($record.Page)" }
    $frame=$item.TextFrame2
    $tr=$frame.TextRange
    if ($tr.Text -cne $record.Edited) { throw "Text changed on page $($record.Page)" }
    $x=$tr.BoundLeft
    $y=$tr.BoundTop
    $w=$tr.BoundWidth
    $h=$tr.BoundHeight
    $dx=[Math]::Max([double]($item.Left+$frame.MarginLeft-$x),[double]($x+$w-$item.Left-$item.Width+$frame.MarginRight))
    $dy=[Math]::Max([double]($item.Top+$frame.MarginTop-$y),[double]($y+$h-$item.Top-$item.Height+$frame.MarginBottom))
    [pscustomobject]@{
        Page=$record.Page; ShapeID=$record.ShapeID; Index=$record.Index; Growth=$record.Growth
        Original=$record.Original; Edited=$record.Edited; OriginalPt=$record.OriginalPt
        FontPt=$tr.Font.Size; Width=$item.Width; Height=$item.Height; TextWidth=$w; TextHeight=$h
        OverflowX=[Math]::Max($dx,0.0); OverflowY=[Math]::Max($dy,0.0)
        Overflow=($dx -gt 0.01 -or $dy -gt 0.01)
    }
}
function Test-Copy($path,$records) {
    $p=Open-TestDeck $path
    try {
        if ($p.Slides.Count -ne 45) {throw 'Unexpected slide count'}
        foreach ($entry in $records) { Measure-Title $p $entry }
    } finally { $p.Saved=-1; $p.Close() }
}
if ($Check) {
    if (!$Report) { $Report=[IO.Path]::ChangeExtension($Check,'.verified.csv') }
    $records=@(Import-Csv "$Prefix.csv" | Where-Object { $_.Growth -eq $Growth })
    if ($records.Count -ne $pages.Count) { throw 'Missing baseline records' }
    $results=Test-Copy $Check $records
} else {
    if (!$Report) { $Report="$Prefix.csv" }
    $results=foreach ($rate in 50,20) {
        $suffix=if ($rate -eq 20) { '-20' } else { '' }
        $dest=$ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath("$Prefix$suffix.pptx")
        if (Test-Path -LiteralPath $dest) { throw "Choose a new -Prefix to avoid overwriting $dest" }
        $p=Open-TestDeck $Source
        try {
            $records=foreach ($page in $pages) {
                $slide=$p.Slides.Item($page)
                $winner=$null
                $size=0
                for ($i=1;$i -le $slide.Shapes.Count;$i++) {
                    $shape=$slide.Shapes.Item($i)
                    if (!$shape.HasTextFrame -or !$shape.TextFrame2.HasText -or $shape.Rotation -ne 0) {continue}
                    $range=$shape.TextFrame2.TextRange
                    if ($range.Text.Length -lt 4 -or $range.Text -match '[\r\n\v]') {continue}
                    if ($range.Font.Size -gt $size -or ($range.Font.Size -eq $size -and $shape.Top -lt $winner.Top)) {
                        $winner=$shape
                        $index=$i
                        $size=$range.Font.Size
                    }
                }
                if (!$winner) {throw "No eligible text on page $page"}
                $title=$winner.TextFrame2.TextRange
                $old=$title.Text
                $length=[int][Math]::Round($old.Length*$rate/100,0,[MidpointRounding]::AwayFromZero)
                $new=$old+'家园共育专题分享与实践'.Substring(0,$length)
                $title.Text=$new
                [pscustomobject]@{Page=$page;ShapeID=$winner.Id;Index=$index;Growth=$rate;Original=$old;Edited=$new;OriginalPt=$size}
            }
            $p.SaveCopyAs($dest,24)
        } finally {$p.Saved=-1; $p.Close()}
        Test-Copy $dest $records
    }
}
$results | Export-Csv -LiteralPath $Report -Encoding utf8BOM
$results | Group-Object Growth,Overflow | Select-Object Name,Count
