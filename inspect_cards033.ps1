param(
    [Parameter(Mandatory)][string]$Deck,
    [Parameter(Mandatory)][int]$Page,
    [Parameter(Mandatory)][string]$Output
)
$ErrorActionPreference = 'Stop'
$source = (Resolve-Path -LiteralPath $Deck).Path
$target = [IO.Path]::GetFullPath($Output, (Get-Location).Path)
$office = New-Object -ComObject PowerPoint.Application
$presentation = $office.Presentations.Open($source, -1, 0, 0)
try {
    $slide = $presentation.Slides.Item($Page)
    $slide.Export($target + '.before.png', 'PNG', 960, 540)
    $moved = 0
    for ($index = 1; $index -le $slide.Shapes.Count; $index++) {
        $shape = $slide.Shapes.Item($index)
        if ($shape.Type -in 6,13 -and (
            $shape.Width -lt 0.95 * $presentation.PageSetup.SlideWidth -or
            $shape.Height -lt 0.95 * $presentation.PageSetup.SlideHeight
        )) {
            $shape.Left = $presentation.PageSetup.SlideWidth + 20
            $moved++
        }
    }
    $slide.Export($target + '.moved.png', 'PNG', 960, 540)
    "Moved $moved independent pictures on page $Page."
} finally {
    $presentation.Saved = -1
    $presentation.Close()
}
