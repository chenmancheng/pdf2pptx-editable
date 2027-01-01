# Export temporary, unsaved movement and title checks in both desktop editors.
param([string]$Root="examples/release041", [string[]]$Apps=@("ppt","wps"), [int[]]$Documents=@(2,3,4))
$ErrorActionPreference="Stop"
$dest=(Resolve-Path $Root).Path
foreach ($program in $Apps) {
    $id=if ($program -eq "ppt") {"PowerPoint.Application"} else {"KWPP.Application"}
    foreach ($n in $Documents) {
        $app=New-Object -ComObject $id
        $file=Join-Path $dest "$n.pptx"
        foreach ($opened in $app.Presentations) {
            if ($opened.FullName -eq $file) {throw "Close test copy $file first"}
        }
        $deck=$app.Presentations.Open($file,-1,0,0)
        try {
            if ($n -eq 2) {
                $slide=$deck.Slides.Item(3)
                $shape=$slide.Shapes.Item(6)
                $shape.TextFrame.TextRange.Text="冬天来敲门安全课"
                $slide.Export("$dest/$program-winter.png","PNG",1280,720)
                "$program winter $($shape.TextFrame.TextRange.BoundWidth) / $($shape.Width)"
                continue
            }
            if ($n -eq 4) {
                foreach ($number in 6,32,34) {
                    $slide=$deck.Slides.Item($number)
                    $shape=$slide.Shapes | Where-Object Id -eq 5 | Select-Object -First 1
                    if (!$shape) {throw "Missing heading $number"}
                    $range=$shape.TextFrame.TextRange
                    $length=[int][Math]::Ceiling($range.Text.Length / 2)
                    $range.Text=$range.Text+'家园共育专题分享与实践'.Substring(0,$length)
                    "$program page $number $($range.BoundWidth) / $($shape.Width)"
                    if ($range.BoundWidth -gt $shape.Width+.01) {
                        throw "$program title overflow $number"
                    }
                    $slide.Export("$dest/$program-title-$number.png","PNG",1280,720)
                }
            }
            $page=if ($n -eq 3) {7} else {39}
            $slide=$deck.Slides.Item($page)
            $pic=$slide.Shapes.Item(2)
            if ($pic.Type -ne 13) {throw "Expected foreground image"}
            $pic.Left=10
            $pic.Top=10
            $slide.Export("$dest/$program-moved-$page.png","PNG",1280,720)
        } finally {
            try { $deck.Saved=-1 } finally { $deck.Close() }
        }
    }
}
