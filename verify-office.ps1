param([Parameter(Mandatory)][string[]]$Decks)
$ErrorActionPreference = 'Stop'
$office = New-Object -ComObject PowerPoint.Application
foreach ($item in $Decks) {
    $path = (Resolve-Path -LiteralPath $item).Path
    $deck = $office.Presentations.Open($path, -1, 0, 0)
    try {
        $slide = $deck.Slides.Item(1)
        $slide.Export("$path.png", "PNG", 960, 540)
        $edited = 0
        $removed = 0
        for ($i=$slide.Shapes.Count; $i -ge 1; $i--) {
            $obj = $slide.Shapes.Item($i)
            if ($obj.Type -eq 13 -and $obj.Width -lt $deck.PageSetup.SlideWidth * 0.95) {
                $obj.Delete()
                $removed++
            } elseif ($obj.HasTextFrame -and $obj.TextFrame.HasText) {
                $obj.TextFrame.TextRange.Text = "Edited"
                $edited++
            }
        }
        $slide.Export("$path.edited.png", "PNG", 960, 540)
        "$item edited=$edited removed=$removed"
    } finally {
        $deck.Saved = -1
        $deck.Close()
    }
}
