# Run after editing the exported deck. Select only pages where the first text
# shape is the title, or pass an explicit 1-based shape index for one page.
param(
 [Parameter(Mandatory)][string]$Deck,
 [Parameter(Mandatory)][string]$Output,
 [Parameter(Mandatory)][int[]]$Pages,
 [ValidateRange(0,10000)][int]$ShapeIndex=0,
 [ValidateRange(8,72)][double]$MinSize=12
)
$ErrorActionPreference='Stop'
$file=(Resolve-Path -LiteralPath $Deck).Path
$dest=$ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($Output)
if((Test-Path -LiteralPath $dest) -or $dest -notlike '*.pptx' -or $file -notlike '*.pptx'){throw 'Use a PPTX source and a new PPTX destination.'}
$office=New-Object -ComObject PowerPoint.Application
foreach($opened in $office.Presentations){if($opened.FullName -eq $file){throw 'Close this source file before fitting.'}}
$p=$office.Presentations.Open($file,-1,-1,0)
try {
 foreach($page in ($Pages | Sort-Object -Unique)){
  $slide=$p.Slides.Item($page)
  $shape=$null
  foreach($item in $slide.Shapes){
   if($item.HasTextFrame -and $item.TextFrame2.HasText){$shape=$item;break}
  }
  if($ShapeIndex){$shape=$slide.Shapes.Item($ShapeIndex)}
  if(!$shape -or !$shape.HasTextFrame -or !$shape.TextFrame2.HasText -or $shape.Rotation -ne 0){throw "Page $page requires a horizontal text shape."}
  $frame=$shape.TextFrame2
  $tr=$frame.TextRange
  $original=[double]$tr.Font.Size
  if($original -le 0){throw "Page $page has mixed font sizes."}
  $width=$shape.Width-$frame.MarginLeft-$frame.MarginRight
  $height=$shape.Height-$frame.MarginTop-$frame.MarginBottom
  if($tr.BoundWidth -le $width -and $tr.BoundHeight -le $height -and $tr.BoundLeft -ge $shape.Left -and $tr.BoundTop -ge $shape.Top -and $tr.BoundLeft+$tr.BoundWidth -le $shape.Left+$shape.Width -and $tr.BoundTop+$tr.BoundHeight -le $shape.Top+$shape.Height){continue}
  $frame.AutoSize=0
  $frame.WordWrap=-1
  $lo=[int][math]::Ceiling($MinSize*10)
  $hi=[int][math]::Floor($original*10)
  $best=0
  while($lo -le $hi){
   $mid=[math]::Floor(($lo+$hi)/2)
   $tr.Font.Size=[single]($mid/10)
   if($tr.BoundWidth -le $width -and $tr.BoundHeight -le $height -and $tr.BoundLeft -ge $shape.Left -and $tr.BoundTop -ge $shape.Top -and $tr.BoundLeft+$tr.BoundWidth -le $shape.Left+$shape.Width -and $tr.BoundTop+$tr.BoundHeight -le $shape.Top+$shape.Height){
    $best=$mid
    $lo=$mid+1
   }else{$hi=$mid-1}
  }
  if(!$best){throw "Page $page cannot fit above the minimum. Shorten the title."}
  $tr.Font.Size=[single]($best/10)
  [pscustomobject]@{Page=$page;Shape=$shape.Name;Before=$original;After=$tr.Font.Size}
 }
 $p.SaveCopyAs($dest,24)
} finally {$p.Saved=-1;$p.Close()}

