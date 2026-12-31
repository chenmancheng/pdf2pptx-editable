# Body text and synthetic stress cases on independent copies, using PowerPoint or WPS.
param([switch]$Wps,[string]$Source='examples/rc2/auto.pptx',[string]$Output)
$ErrorActionPreference='Stop'
if(!$Output){$Output=if($Wps){'examples/rc2/wps-auto'}else{'examples/rc2/ppt-auto'}}
$progId=if($Wps){'KWPP.Application'}else{'PowerPoint.Application'}
$office=New-Object -ComObject $progId
$frameName=if($Wps){'TextFrame'}else{'TextFrame2'}
$untitled=if($Wps){0}else{-1}
$root=(New-Item -Path $Output -ItemType Directory -Force).FullName
$dest=Join-Path $root 'stress.pptx'
if(Test-Path $dest){throw 'Use a fresh output folder'}
$path=(Resolve-Path $Source).Path
foreach($opened in $office.Presentations){if($opened.FullName -eq $path){throw "Close $path before testing"}}
$deck=$office.Presentations.Open($path,-1,$untitled,0)
function Get-ShapeByID($deck,$page,$id){
    foreach($obj in $deck.Slides.Item($page).Shapes){if($obj.Id -eq $id){return $obj}}
    throw "Missing shape on page $page"
}
# Shorter than a full line but longer than most slide headings.
$body=@{3=12;5=8;6=6;13=14;24=10;31=16;37=16;38=6;39=7;45=4}
$multi=@{20=8;29=12;34=8}
$tilted=@{1=5;2=6;31=7}
try{
    $records=foreach($kind in 'body','multi','tilted'){
        $map=Get-Variable $kind -ValueOnly
        foreach($page in ($map.Keys | Sort-Object)){
            $shape=Get-ShapeByID $deck $page $map[$page]
            $tr=$shape.$frameName.TextRange
            $text=$tr.Text
            $count=[int][Math]::Round($text.Length*.2,0,[MidpointRounding]::AwayFromZero)
            $edited=$text+('家园共育专题分享与实践' * 5).Substring(0,$count)
            if($kind -eq 'multi'){
                $edited=$edited.Insert([int]($edited.Length/2),[string][char]13)
            }
            if($kind -eq 'tilted'){$shape.Rotation=10}
            $tr.Text=$edited
            [pscustomobject]@{Page=$page; ID=$shape.ID; Kind=$kind; Edited=$edited; Angle=$shape.Rotation}
        }
    }
    $deck.SaveCopyAs($dest,24)
} finally {$deck.Saved=-1; $deck.Close()}
$deck=$office.Presentations.Open($dest,-1,$untitled,0)
try {
    $results=foreach($r in $records){
        $shape=Get-ShapeByID $deck $r.Page $r.ID
        if([Math]::Abs($shape.Rotation-$r.Angle) -gt .01){throw "Unexpected rotation on $($r.Page)"}
        # Measure along the local axes, not the larger axis-aligned bounding box.
        if ($r.Angle) {$shape.Rotation=0}
        $frame=$shape.$frameName
        $tr=$frame.TextRange
        if($tr.Text -cne $r.Edited){throw "Unexpected text on $($r.Page)"}
        $dx=[Math]::Max([double]($shape.Left+$frame.MarginLeft-$tr.BoundLeft),[double]($tr.BoundLeft+$tr.BoundWidth-$shape.Left-$shape.Width+$frame.MarginRight))
        $dy=[Math]::Max([double]($shape.Top+$frame.MarginTop-$tr.BoundTop),[double]($tr.BoundTop+$tr.BoundHeight-$shape.Top-$shape.Height+$frame.MarginBottom))
        [pscustomobject]@{Page=$r.Page; ShapeID=$r.ID; Kind=$r.Kind; Angle=$r.Angle; Text=$r.Edited; OverflowX=[Math]::Max(0.0,$dx); OverflowY=[Math]::Max(0.0,$dy); Overflow=($dx -gt .01 -or $dy -gt .01)}
    }
    $results | Export-Csv (Join-Path $root 'stress.csv') -Encoding utf8BOM
    $results | Group-Object Kind,Overflow | Select-Object Name,Count
} finally {$deck.Saved=-1; $deck.Close()}
