"""Local read-only reusable UI Automation client for the exact Codex usage menu."""
import base64,json,os,pathlib,queue,subprocess,threading
SCRIPT=r'''
[Console]::InputEncoding=[Text.Encoding]::UTF8
[Console]::OutputEncoding=[Text.Encoding]::UTF8
Add-Type -AssemblyName UIAutomationClient
Add-Type -AssemblyName UIAutomationTypes
Add-Type -AssemblyName WindowsBase
$names=@('用量','Usage','Usage limits','Rate limits','使用量','使用情况','配额')
$script:cachedKey='';$script:root=$null;$script:button=$null;$script:buttonName='';$script:menu=$null;$script:lastBox=''
$buttonType=[System.Windows.Automation.PropertyCondition]::new([System.Windows.Automation.AutomationElement]::ControlTypeProperty,[System.Windows.Automation.ControlType]::Button)
$menuType=[System.Windows.Automation.PropertyCondition]::new([System.Windows.Automation.AutomationElement]::ControlTypeProperty,[System.Windows.Automation.ControlType]::Menu)
$walker=[System.Windows.Automation.TreeWalker]::ControlViewWalker
function Query-Usage($data){
 $hwnd=[long]$data.hwnd;$l=[int]$data.rect[0];$t=[int]$data.rect[1];$r=[int]$data.rect[2];$b=[int]$data.rect[3]
 $scale=[Math]::Max(.5,[Math]::Min(4,([double]$data.dpi/96)))
 $min=[Math]::Round(12*$scale);$max=[Math]::Round(100*$scale);$mid=($l+$r)/2;$top=[Math]::Max($t,$b-[Math]::Round(200*$scale))
 $key="$hwnd,$l,$t,$r,$b,$scale"
 if($key -ne $script:cachedKey){
  $script:cachedKey=$key;$script:root=[System.Windows.Automation.AutomationElement]::FromHandle([IntPtr]$hwnd)
  $script:button=$null;$script:menu=$null;$script:lastBox=''
 }
 if(-not $script:root){return $null}
 # Cached element property access is much faster than scanning on every query.
 if($script:button){
  try{$q=$script:button.Current.BoundingRectangle;if($q.IsEmpty -or ($names -notcontains $script:button.Current.Name)){$script:button=$null;$script:menu=$null}}catch{$script:button=$null;$script:menu=$null}
 }
 if(-not $script:button){
  $matches=[System.Collections.Generic.List[object]]::new()
  foreach($name in $names){
   $named=[System.Windows.Automation.PropertyCondition]::new([System.Windows.Automation.AutomationElement]::NameProperty,$name)
   $all=$script:root.FindAll([System.Windows.Automation.TreeScope]::Descendants,[System.Windows.Automation.AndCondition]::new($buttonType,$named))
   foreach($item in $all){try{
    $q=$item.Current.BoundingRectangle;$cx=($q.Left+$q.Right)/2;$cy=($q.Top+$q.Bottom)/2
    if($q.IsEmpty -or $q.Width -lt $min -or $q.Height -lt $min -or $q.Width -gt $max -or $q.Height -gt $max -or $cx -lt $l -or $cx -gt $mid -or $cy -lt $top -or $cy -gt $b){continue}
    $matches.Add(@{node=$item;name=$name})
   }catch{}}
   if($matches.Count -gt 0){break}
  }
  if($matches.Count -ne 1){return $null}
  $script:button=$matches[0].node;$script:buttonName=$matches[0].name;$script:lastBox=''
 }
 $q=$script:button.Current.BoundingRectangle
 $box=@([int]$q.Left,[int]$q.Top,[int]$q.Right,[int]$q.Bottom)
 $boxKey=$box -join ','
 $cx=($q.Left+$q.Right)/2;$cy=($q.Top+$q.Bottom)/2
 if($q.IsEmpty -or $q.Width -lt $min -or $q.Height -lt $min -or $q.Width -gt $max -or $q.Height -gt $max -or $cx -lt $l -or $cx -gt $mid -or $cy -lt $top -or $cy -gt $b){$script:button=$null;$script:menu=$null;return $null}
 if($boxKey -ne $script:lastBox){
  $hit=[System.Windows.Automation.AutomationElement]::FromPoint([Windows.Point]::new($cx,$cy));$ok=$false
  for($j=0;$j -lt 6 -and $hit;$j++){
   if($hit.Current.ControlType -eq [System.Windows.Automation.ControlType]::Button -and $names -contains $hit.Current.Name){$ok=$true;break}
   $hit=$walker.GetParent($hit)
  }
  if(-not $ok){$script:button=$null;$script:menu=$null;return $null}
  $script:lastBox=$boxKey
 }
 $opened=$false
 try{$pattern=$script:button.GetCurrentPattern([System.Windows.Automation.ExpandCollapsePattern]::Pattern);$opened=$pattern.Current.ExpandCollapseState -eq [System.Windows.Automation.ExpandCollapseState]::Expanded}catch{}
 $menuBox=$null
 if($opened){
  if($script:menu){try{$mr=$script:menu.Current.BoundingRectangle;if($mr.IsEmpty){$script:menu=$null}}catch{$script:menu=$null}}
  if(-not $script:menu){
   $menuName=[System.Windows.Automation.PropertyCondition]::new([System.Windows.Automation.AutomationElement]::NameProperty,$script:buttonName)
   $menus=$script:root.FindAll([System.Windows.Automation.TreeScope]::Descendants,[System.Windows.Automation.AndCondition]::new($menuType,$menuName))
   $candidates=[System.Collections.Generic.List[object]]::new()
   foreach($m in $menus){try{
    $mr=$m.Current.BoundingRectangle;$mcx=($mr.Left+$mr.Right)/2
    if($mr.IsEmpty -or $mr.Width -lt $min -or $mr.Height -lt $min -or [Math]::Abs($mcx-$cx) -gt (700*$scale) -or $mr.Bottom -gt ($q.Bottom+$max) -or $mr.Top -gt $q.Top){continue}
    $candidates.Add($m)
   }catch{}}
   if($candidates.Count -eq 1){$script:menu=$candidates[0]}
  }
  if($script:menu){try{
   $mr=$script:menu.Current.BoundingRectangle
   if(-not $mr.IsEmpty){
    $parent=$walker.GetParent($script:menu)
    if($parent -and $parent.Current.ControlType -eq [System.Windows.Automation.ControlType]::Group){
      $pr=$parent.Current.BoundingRectangle
      if($pr.Left -le $mr.Left -and $pr.Top -le $mr.Top -and $pr.Right -ge $mr.Right -and $pr.Bottom -ge $mr.Bottom -and ($pr.Width-$mr.Width) -le (24*$scale) -and ($pr.Height-$mr.Height) -le (24*$scale)){$mr=$pr}
    }
    $menuBox=@([int]$mr.Left,[int]$mr.Top,[int]$mr.Right,[int]$mr.Bottom)
   }
  }catch{$script:menu=$null}}
 }else{$script:menu=$null}
 return @{button=$box;expanded=$opened;menu=$menuBox}
}
while($null -ne ($line=[Console]::ReadLine())){
 try{$data=$line|ConvertFrom-Json;$answer=Query-Usage $data;if($null -eq $answer){[Console]::WriteLine('null')}else{[Console]::WriteLine((ConvertTo-Json -InputObject $answer -Compress))}}
 catch{$script:cachedKey='';$script:button=$null;$script:menu=$null;[Console]::WriteLine('null')}
}
'''
def _valid_state(data,rect):
    if not isinstance(data,dict):return None
    l,t,r,b=rect
    def box(value):
        if not isinstance(value,list) or len(value)!=4 or any(type(v) is not int for v in value):return None
        x1,y1,x2,y2=value
        if not (x1<x2 and y1<y2 and l<=(x1+x2)//2<r and t<=(y1+y2)//2<b):return None
        return tuple(value)
    button=box(data.get('button'))
    if not button:return None
    opened=data.get('expanded') is True
    return {'button':button,'expanded':opened,'menu':box(data.get('menu')) if opened else None}
class UsageStateClient:
    """Single hidden helper process; sends only HWND/geometry and receives geometry/state."""
    def __init__(self):
        self.proc=None;self.responses=None;self.lock=threading.Lock()
    def _start(self):
        encoded=base64.b64encode(SCRIPT.encode('utf-16le')).decode('ascii')
        exe=pathlib.Path(os.environ.get('SystemRoot',r'C:\Windows'))/'System32/WindowsPowerShell/v1.0/powershell.exe'
        self.proc=subprocess.Popen([str(exe),'-NoLogo','-NoProfile','-NonInteractive','-EncodedCommand',encoded],
            stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,encoding='utf-8',errors='replace',text=True,bufsize=1,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        self.responses=queue.Queue();proc=self.proc;q=self.responses
        def read():
            for line in proc.stdout:q.put(line)
            q.put(None)
        threading.Thread(target=read,daemon=True,name='uia-read').start()
    def warmup(self):
        # Start the assembly-loaded helper without querying any UI element.
        with self.lock:
            if not self.proc or self.proc.poll() is not None:
                try:self._start()
                except OSError:self._close()
    def query(self,hwnd,rect,dpi=96):
        if not hwnd or not rect:return None
        with self.lock:
            try:
                if not self.proc or self.proc.poll() is not None:self._start()
                self.proc.stdin.write(json.dumps({'hwnd':int(hwnd),'rect':list(rect),'dpi':int(dpi)},separators=(',',':'))+'\n');self.proc.stdin.flush()
                line=self.responses.get(timeout=3)
                if line is None:raise EOFError
                return _valid_state(json.loads(line),rect)
            except (OSError,EOFError,ValueError,queue.Empty):
                self._close();return None
    def _close(self):
        p=self.proc;self.proc=None
        if p:
            try:p.stdin.close()
            except OSError:pass
            try:p.wait(timeout=.7)
            except subprocess.TimeoutExpired:
                p.terminate()
                try:p.wait(timeout=.7)
                except subprocess.TimeoutExpired:p.kill();p.wait()
    def close(self):
        with self.lock:self._close()
def locate_usage_state(hwnd,rect,dpi=96):
    client=UsageStateClient()
    try:return client.query(hwnd,rect,dpi)
    finally:client.close()
def locate_usage_button(hwnd,rect,dpi=96):
    value=locate_usage_state(hwnd,rect,dpi)
    return value.get('button') if value else None
