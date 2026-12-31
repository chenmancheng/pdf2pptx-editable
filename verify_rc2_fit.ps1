$ErrorActionPreference="Stop"
foreach($kind in 'ppt','wps'){
 $id=if($kind -eq 'ppt'){'PowerPoint.Application'}else{'KWPP.Application'}
 $office=New-Object -ComObject $id
 $frame=if($kind -eq 'ppt'){'TextFrame2'}else{'TextFrame'}
 foreach($scope in "all","title"){
  $file=(Resolve-Path "examples/rc2/$kind-revised/$scope.pptx").Path
  $deck=$office.Presentations.Open($file,-1,0,0)
  try{
   $cases=if($scope -eq "all"){[pscustomobject]@{Page=34;ShapeID=8}}else{Import-Csv examples/edit040.csv | Where-Object {$_.Growth -eq '50'}}
   $bad=foreach($case in $cases){
    $shape=$deck.Slides.Item([int]$case.Page).Shapes | Where-Object {$_.Id -eq $case.ShapeID} | Select-Object -First 1
    if(!$shape){throw "Missing shape"}
    $r=$shape.$frame.TextRange
    if($r.BoundLeft -lt $shape.Left-.01 -or $r.BoundTop -lt $shape.Top-.01 -or $r.BoundLeft+$r.BoundWidth -gt $shape.Left+$shape.Width+.01 -or $r.BoundTop+$r.BoundHeight -gt $shape.Top+$shape.Height+.01){$case.Page}
   }
   "$kind $scope failed pages [$bad]"
  } finally {$deck.Close()}
 }
}
