# Verify only PPTX outputs created locally, never the source PDF or a user-edited file.
param(
    [string]$Root = 'examples/release042/base',
    [ValidateRange(1,100)][int[]]$Documents = @(1,2,3,4,5,6),
    [ValidateSet('ppt','wps')][string[]]$Apps = @('ppt','wps')
)
$ErrorActionPreference = 'Stop'
$rootPath = (Resolve-Path -LiteralPath $Root).Path
$run = [Guid]::NewGuid().ToString('N').Substring(0,8)

function Open-CheckDeck($app, $file, $program) {
    foreach ($opened in $app.Presentations) {
        if ($opened.FullName -eq $file) { throw "Already open: $file" }
    }
    $untitled = if ($program -eq 'ppt') { -1 } else { 0 }
    return $app.Presentations.Open($file,-1,$untitled,0)
}

function Get-LeafShapes($shapes) {
    foreach ($shape in $shapes) {
        if ($shape.Type -eq 6) { Get-LeafShapes $shape.GroupItems }
        else { $shape }
    }
}

function Measure-Outside($shape, $frameName) {
    $angle = $shape.Rotation
    try {
        if ($angle) { $shape.Rotation = 0 }
        $frame = $shape.$frameName
        $text = $frame.TextRange
        if ($text.BoundWidth -le 0 -or $text.BoundHeight -le 0) {
            throw "Empty text bounds for shape $($shape.Id)"
        }
        $dx = [Math]::Max([double]($shape.Left + $frame.MarginLeft - $text.BoundLeft),
            [double]($text.BoundLeft + $text.BoundWidth - $shape.Left - $shape.Width + $frame.MarginRight))
        $dy = [Math]::Max([double]($shape.Top + $frame.MarginTop - $text.BoundTop),
            [double]($text.BoundTop + $text.BoundHeight - $shape.Top - $shape.Height + $frame.MarginBottom))
        return [pscustomobject]@{
            X = [Math]::Max(0.0, $dx)
            Y = [Math]::Max(0.0, $dy)
            Outside = ($dx -gt .01 -or $dy -gt .01)
        }
    } finally {
        if ($angle) { $shape.Rotation = [double]$angle }
    }
}

function Export-CheckPage($slide, $path, $width, $height) {
    $slide.Export($path,'PNG',$width,$height)
    if ((Get-Item -LiteralPath $path).Length -lt 100) { throw "Bad export $path" }
}

function Test-CheckDeck($document, $program, $source, $attempt) {
    $dir = (New-Item -ItemType Directory -Path "$rootPath/$document/$program" -Force).FullName
    $target = Join-Path $dir "edited-$run-$attempt.pptx"
    $id = if ($program -eq 'ppt') { 'PowerPoint.Application' } else { 'KWPP.Application' }
    $frameName = if ($program -eq 'ppt') { 'TextFrame2' } else { 'TextFrame' }
    $app = New-Object -ComObject $id
    $version = $app.Version
    $deck = Open-CheckDeck $app $source $program
    try {
        $count = $deck.Slides.Count
        $w = $deck.PageSetup.SlideWidth
        $h = $deck.PageSetup.SlideHeight
        $scale = 1280 / [Math]::Max($w, $h)
        $width = [Math]::Max(1,[int][Math]::Round($w*$scale))
        $height = [Math]::Max(1,[int][Math]::Round($h*$scale))
        $cases = @(foreach ($page in 1..$count) {
            $slide = $deck.Slides.Item($page)
            Export-CheckPage $slide "$dir/$page.png" $width $height
            $textBox = $picture = $null
            $area = 0
            foreach ($item in (Get-LeafShapes $slide.Shapes)) {
                if ($item.Type -eq 13 -and ($item.Width -lt .95*$w -or $item.Height -lt .95*$h)) {
                    $size = $item.Width * $item.Height
                    if ($size -gt $area) { $area = $size; $picture = $item }
                }
                if ($item.HasTextFrame -and $item.$frameName.HasText) {
                    $length = $item.$frameName.TextRange.Text.Trim().Length
                    if ($length -gt 0 -and (!$textBox -or ($selectedLength -lt 4 -and $length -ge 4))) {
                        $textBox = $item
                        $selectedLength = $length
                    }
                }
            }
            $case = [pscustomobject]@{
                Page=$page; ShapeID=$null; Original=$null; Edited=$null; Verified=$null
                Width=$null; Height=$null; BeforeOutside=$null; BeforeX=$null; BeforeY=$null
                AfterOutside=$null; AfterX=$null; AfterY=$null; MovedID=$null
                LeftPx=$null; TopPx=$null; WidthPx=$null; HeightPx=$null
            }
            if ($picture) {
                $case.MovedID = $picture.Id
                $case.LeftPx = $picture.Left * $scale
                $case.TopPx = $picture.Top * $scale
                $case.WidthPx = $picture.Width * $scale
                $case.HeightPx = $picture.Height * $scale
                # Export before changing text. Moving past the right edge fully exposes the old footprint.
                $oldLeft = $picture.Left
                try {
                    $picture.Left = [double]$w + 5
                    if ($picture.Left -lt $w) { throw "Picture did not move on page $page" }
                    Export-CheckPage $slide "$dir/moved-$page.png" $width $height
                } finally { $picture.Left = [double]$oldLeft }
            }
            if ($textBox) {
                $before = Measure-Outside $textBox $frameName
                $case.BeforeOutside=$before.Outside; $case.BeforeX=$before.X; $case.BeforeY=$before.Y
                $case.Width=$textBox.Width; $case.Height=$textBox.Height
                $case.ShapeID=$textBox.Id
                $range=$textBox.$frameName.TextRange
                $case.Original=$range.Text
                $n = [Math]::Max(1,[int][Math]::Round($case.Original.Trim().Length*.2))
                $tail = if ($case.Original -match '[\u3400-\u9fff]') { '课堂练习与分享' } else { 'review ' }
                $case.Edited=$case.Original + ($tail * $n).Substring(0,$n)
                $range.Text=$case.Edited
            }
            $case
        })
        $deck.SaveCopyAs($target,24)
    } finally { $deck.Saved=-1; $deck.Close() }

    $deck = Open-CheckDeck $app $target $program
    try {
        if ($deck.Slides.Count -ne $count) { throw 'Slide count changed' }
        foreach ($case in $cases) {
            if (!$case.ShapeID) { continue }
            $slide=$deck.Slides.Item($case.Page)
            $box=Get-LeafShapes $slide.Shapes | Where-Object Id -eq $case.ShapeID | Select-Object -First 1
            $case.Verified=($box -and $box.$frameName.TextRange.Text -ceq $case.Edited)
            if (!$case.Verified) { continue }
            $after = Measure-Outside $box $frameName
            $case.AfterOutside=$after.Outside; $case.AfterX=$after.X; $case.AfterY=$after.Y
            Export-CheckPage $slide "$dir/edited-$($case.Page).png" $width $height
        }
    } finally { $deck.Saved=-1; $deck.Close() }

    $cases | Export-Csv -LiteralPath "$dir/edits.csv" -Encoding utf8BOM
    [pscustomobject]@{
        Document=$document; App=$program; Version=$version; Slides=$count
        PixelWidth=$width; PixelHeight=$height; Reopened=$true
        TextPages=@($cases | Where-Object ShapeID).Count
        Verified=@($cases | Where-Object Verified).Count
        BeforeOutside=@($cases | Where-Object BeforeOutside).Count
        AfterOutside=@($cases | Where-Object AfterOutside).Count
        Moved=@($cases | Where-Object MovedID).Count
        Copy=[IO.Path]::GetFileName($target)
        InputSHA256=(Get-FileHash -LiteralPath $source).Hash
    }
}

foreach ($document in $Documents) {
    $source = (Resolve-Path -LiteralPath "$rootPath/$document.pptx").Path
    foreach ($program in $Apps) {
        foreach ($attempt in 1..3) {
            try {
                $result=Test-CheckDeck $document $program $source $attempt
                $result | Export-Csv -LiteralPath "$rootPath/$document/$program/result.csv" -Encoding utf8BOM
                Write-Host "$document $program slides=$($result.Slides) edits=$($result.Verified)/$($result.TextPages) overflow=$($result.BeforeOutside)->$($result.AfterOutside) moved=$($result.Moved)"
                break
            } catch {
                if ($attempt -eq 3) { throw }
                Write-Warning "$document $program retry after $_"
                Start-Sleep -Seconds 3
            }
        }
    }
}
