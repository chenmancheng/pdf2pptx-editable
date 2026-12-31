# Local desktop acceptance test. Run under pwsh with Office and WPS installed.
param(
    [string]$Root = 'examples/release040',
    [ValidateSet(1,2,3,4)][int[]]$Documents = @(1,2,3,4),
    [ValidateSet('ppt','wps')][string[]]$Apps = @('ppt','wps'),
    [int]$WaitMinutes = 20
)
$ErrorActionPreference = 'Stop'
$rootPath = (New-Item -ItemType Directory -Path $Root -Force).FullName
$expected = @(12,12,12,45)
$run = [Guid]::NewGuid().ToString('N').Substring(0,8)

function Find-EditableText($shapes) {
    foreach ($shape in $shapes) {
        if ($shape.HasTextFrame -and $shape.TextFrame.HasText -and $shape.TextFrame.TextRange.Text.Trim().Length) {
            return $shape
        }
        if ($shape.Type -eq 6) {
            $child = Find-EditableText $shape.GroupItems
            if ($child) { return $child }
        }
    }
}

function Open-TestPresentation($app, $file, $program) {
    foreach ($opened in $app.Presentations) {
        if ($opened.FullName -eq $file) { throw "File already open: $file" }
    }
    $untitled = if ($program -eq 'ppt') { -1 } else { 0 }
    return $app.Presentations.Open($file,-1,$untitled,0)
}

function Test-OfficeDeck($document, $program, $source, $attempt) {
    $directory = (New-Item -ItemType Directory -Path "$rootPath/$document/$program" -Force).FullName
    $target = Join-Path $directory "edited-$run-$attempt.pptx"
    $id = if ($program -eq 'ppt') { 'PowerPoint.Application' } else { 'KWPP.Application' }
    $app = New-Object -ComObject $id
    $version = $app.Version
    $count = $expected[$document - 1]
    $deck = Open-TestPresentation $app $source $program
    try {
        if ($deck.Slides.Count -ne $count) { throw 'Unexpected page count' }
        $height = [int][Math]::Round(1280 * $deck.PageSetup.SlideHeight / $deck.PageSetup.SlideWidth)
        foreach ($page in 1..$count) {
            $image = Join-Path $directory "$page.png"
            $deck.Slides.Item($page).Export($image,'PNG',1280,$height)
            if ((Get-Item -LiteralPath $image).Length -lt 100) { throw "Empty slide image $image" }
        }
        Write-Host "Document $document $program exported $count PNG files"
        $cases = @(foreach ($page in 1..$count) {
            $shape = Find-EditableText $deck.Slides.Item($page).Shapes
            if (!$shape) { continue }
            $range = $shape.TextFrame.TextRange
            $original = $range.Text
            $edited = $original + '校'
            $range.Text = $edited
            [pscustomobject]@{
                Page = $page
                Shape = $shape.Id
                Original = $original
                Edited = $edited
                Verified = $false
            }
        })
        if (!$cases.Count) { throw 'No editable text in file' }
        $deck.SaveCopyAs($target,24)
    } finally {
        $deck.Saved = -1
        $deck.Close()
    }
    $deck = Open-TestPresentation $app $target $program
    try {
        if ($deck.Slides.Count -ne $count) { throw 'Unexpected page count after saving' }
        foreach ($record in $cases) {
            $shape = Find-EditableText $deck.Slides.Item($record.Page).Shapes
            if (!$shape -or $shape.TextFrame.TextRange.Text -cne $record.Edited) {
                throw "Edit mismatch page $($record.Page)"
            }
            $record.Verified = $true
        }
    } finally {
        $deck.Close()
    }
    $cases | Export-Csv -LiteralPath "$directory/edits.csv" -Encoding utf8BOM
    [pscustomobject]@{
        Document = $document
        App = $program
        Version = $version
        Slides = $count
        CheckedEdits = $cases.Count
        Reopened = $true
        Copy = [IO.Path]::GetFileName($target)
        InputSHA256 = (Get-FileHash -LiteralPath $source).Hash
    }
}

$deadline = (Get-Date).AddMinutes($WaitMinutes)
foreach ($document in $Documents) {
    $source = Join-Path $rootPath "$document.pptx"
    while (!(Test-Path -LiteralPath $source)) {
        if ((Get-Date) -gt $deadline) { throw "Missing $source" }
        Start-Sleep -Seconds 3
    }
    foreach ($program in $Apps) {
        foreach ($attempt in 1..3) {
            try {
                $row = Test-OfficeDeck $document $program $source $attempt
                $row | Export-Csv -LiteralPath "$rootPath/$document/$program/result.csv" -Encoding utf8BOM
                Write-Host "Document $document $program $($row.CheckedEdits) edits verified"
                break
            } catch {
                if ($attempt -eq 3) { throw }
                Write-Warning "Document $document $program retry after $_"
                Start-Sleep -Seconds 3
            }
        }
    }
}
