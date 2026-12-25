"""Explicit Google Images commands. Use Windows accessibility, never global input."""
import json
import os
from pathlib import Path
import re
import subprocess
from urllib.parse import urlencode

NUMBERS = "first second third fourth fifth sixth seventh eighth ninth tenth eleventh twelfth".split()
CARDINAL = "one two three four five six seven eight nine ten eleven twelve".split()
TERM = r"(?:image|picture|photo|result|thumbnail|one)"
NUMBER = r"(?:"+"|".join(NUMBERS+CARDINAL)+r"|\d{1,2}(?:st|nd|rd|th)?)"


def selection(text):
    t = text.lower().strip(" .!?")
    match = re.fullmatch(r"(?:(?:open|select|choose|use|pick|model|recreate|build|click on) (?:the )?)?"
                         r"(?:("+NUMBER+r") "+TERM+r"|"+TERM+r" (?:number )?("+NUMBER+r"))"
                         r"(?: and (?:model|build|recreate|make|3d model) (?:it|that)(?: in blender)?)?",t)
    if not match:
        return None
    word = match[1] or match[2]
    if word[0].isdigit():
        return int(re.match(r"\d+",word)[0])
    return (NUMBERS if word in NUMBERS else CARDINAL).index(word)+1


def query(text):
    t = text.lower().strip(" .!?")
    if selection(t) is not None:
        return None
    if not re.match(r"^(?:open|go to|find|look up|search|show me|google)\b",t) or re.search(r"\b(?:don't|do not|never)\b",t):
        return None
    if not re.search(r"\b(?:images?|pictures?|photos?|references?)\b",t):
        return None
    t = re.sub(r"^(?:open|go to) (?:the )?(?:google chrome|chrome|brave|google|browser)\b[, ]*(?:and |then )?","",t)
    t = re.sub(r"^when you open (?:the )?(?:chrome|brave|browser)[, ]+","",t)
    if re.match(r"^(?:open|go to) ",t):
        return None
    t = re.sub(r"^(?:search(?: in| on)?|find|look up|show me|google)\s+(?:google )?(?:for )?", "",t)
    t = re.sub(r"^(?:reference )?(?:images?|pictures?|photos?|references?)(?: tab)? (?:of |for )?", "", t)
    t = re.split(r"[,.;!?]|\b(?:and then|and (?:in|open|go|let|model|select|build|wait|i)|in (?:the )?(?:google )?images?(?: tab)?|on google|i will|i'll)\b",t)[0]
    t = re.sub(r" (?:reference )?(?:images|photos|pictures|references)$","",t).strip()
    if re.fullmatch(r"(?:(?:this|that|my|the) )?(?:images?|pictures?|photos?|references?|image tab)",t):
        return None
    if not 2 <= len(t) <= 125 or not re.fullmatch(r"[\w '()-]+",t) or re.search(r"\b(?:password|token|key|secret)\b|thk_",t):
        return None
    return t


def search(subject):
    url="https://www.google.com/search?"+urlencode({"udm":2,"q":subject})
    for suffix in (r"Google\Chrome\Application\chrome.exe",r"BraveSoftware\Brave-Browser\Application\brave.exe"):
        for base in ("PROGRAMFILES","LOCALAPPDATA","PROGRAMFILES(X86)"):
            if os.getenv(base):
                exe=Path(os.environ[base])/suffix
                if exe.is_file():
                    subprocess.Popen([str(exe),url],close_fds=True)
                    return
    raise ValueError("Google Images needs Chrome or Brave on this PC.")


def ordered(rects,width,height):
    # Exclude icons, filters and partial tiles at the viewport edges.
    found=[]
    for x,y,w,h in sorted(rects,key=lambda r:(r[1],r[0])):
        if min(w,h)<85 or w>width*.6 or h>height*.65 or x<0 or y<0 or x+w>width+2 or y+h>height+2:
            continue
        if any(abs(x-a)<10 and abs(y-b)<10 for a,b,_,_ in found):
            continue
        found.append((x,y,w,h))
    result=[]
    while found:
        top=found[0][1]
        row=[r for r in found if r[1]-top<40]
        result.extend(sorted(row,key=lambda r:r[0]))
        found=found[len(row):]
    return result


# Read only the current Google Images document. Do not invoke links or run page code.
_UIA = r"""
$ErrorActionPreference='Stop'
Add-Type -AssemblyName UIAutomationClient,UIAutomationTypes
$ae=[Windows.Automation.AutomationElement]
$ct=[Windows.Automation.ControlType]
$scope=[Windows.Automation.TreeScope]::Descendants
$root=$ae::FromHandle([IntPtr]HANDLE)
$doc=$root.FindFirst($scope,[Windows.Automation.PropertyCondition]::new($ae::ControlTypeProperty,$ct::Document))
if(!$doc){exit 2}
$url=$doc.GetCurrentPropertyValue([Windows.Automation.ValuePattern]::ValueProperty)
if($url -notmatch '^https://(www\.)?google\.(com|co\.in)/search\?' -or $url -notmatch '[?&](udm=2|tbm=isch)(&|$)'){exit 3}
$bounds=$doc.Current.BoundingRectangle
$all=$doc.FindAll($scope,[Windows.Automation.PropertyCondition]::new($ae::ControlTypeProperty,$ct::Image))
$tiles=@()
foreach($el in $all){
 $b=$el.Current.BoundingRectangle
 if(!$el.Current.IsOffscreen -and $b.Width -ge 85 -and $b.Height -ge 85 -and $b.Top -ge $bounds.Top -and $b.Bottom -le $bounds.Bottom+2){
   $tiles+=,@([int]$b.X,[int]$b.Y,[int]$b.Width,[int]$b.Height)
 }
}
ConvertTo-Json -InputObject $tiles -Compress
"""


def pick(number,subject=None):
    from . import windows as win
    gui=win.win32gui
    matches=[]
    def collect(hwnd,_):
        if not gui.IsWindowVisible(hwnd) or gui.IsIconic(hwnd):
            return
        title=gui.GetWindowText(hwnd)
        if " - Google Search" not in title:
            return
        pid=win.win32process.GetWindowThreadProcessId(hwnd)[1]
        if win.process_name(pid) in ("chrome.exe","brave.exe"):
            name=title.split(" - Google Search")[0]
            if not subject or name.casefold()==subject.casefold():
                matches.append((hwnd,title,name))
    gui.EnumWindows(collect,None)
    if not matches:
        raise ValueError("Show the Google Images results in Chrome or Brave, then repeat the image number.")
    if len(matches)>1 and matches[0][0]!=gui.GetForegroundWindow():
        raise ValueError("Several results windows are open. Bring one forward and repeat the number.")
    hwnd,title,name=matches[0]
    bounds=gui.GetWindowRect(hwnd)
    x,y,r,b=bounds
    try:
        proc=subprocess.run(["powershell.exe","-NoProfile","-NonInteractive","-Command",
                             _UIA.replace("HANDLE",str(hwnd))],capture_output=True,timeout=10,
                            creationflags=subprocess.CREATE_NO_WINDOW)
        if proc.returncode:
            raise ValueError("Show the Images tab in Chrome or Brave. I couldn't read its visible images.")
        rects=json.loads(proc.stdout)
    except (subprocess.TimeoutExpired,OSError,json.JSONDecodeError) as exc:
        raise ValueError("The browser didn't expose image positions. Try again after the page loads.") from exc
    tiles=ordered([(a-x,c-y,w,h) for a,c,w,h in rects],r-x,b-y)
    if not 1<=number<=len(tiles):
        raise ValueError("I can see {} full thumbnails. Scroll or choose a visible number.".format(len(tiles)))
    left,top,w,h=tiles[number-1]
    # Only keep the chosen thumbnail. Avoid screen grabs containing other apps.
    frame=win._printwindow_image(hwnd,r-x,b-y)
    if frame is None or gui.GetWindowText(hwnd)!=title or gui.GetWindowRect(hwnd)!=bounds:
        raise ValueError("Browser view changed. Repeat the image number.")
    image=frame.crop((left,top,left+w,top+h))
    lo,hi=image.convert("L").getextrema()
    if hi-lo<12:
        raise ValueError("The thumbnail looks blank. Wait for the images to load.")
    return image,name


def ship_style(image):
    """Estimate a palette and broadside aspect ratio, without sending pixels off-device."""
    import numpy as np
    from PIL import Image
    im=image.convert("RGB")
    im.thumbnail((512,512),Image.Resampling.LANCZOS)
    rgb=np.asarray(im,dtype=float)
    h,w=rgb.shape[:2]
    corners=np.array([rgb[y,x] for y in (h//12,h-h//12-1) for x in (w//12,w-w//12-1)])
    background=np.median(corners,axis=0)
    fg=np.linalg.norm(rgb-background,axis=2)>48
    ys,xs=np.where(fg)
    if len(xs)<max(12,w*h*.025):
        fg[:]=True
        ys,xs=np.where(fg)
    left,right=np.percentile(xs,[2,98])
    top,bottom=np.percentile(ys,[1,99])
    def tone(a,b):
        region=rgb[fg & (np.arange(h)[:,None]>=top+a*(bottom-top))
                   & (np.arange(h)[:,None]<=top+b*(bottom-top))]
        if not len(region):
            region=rgb[fg]
        color=np.clip(np.percentile(region,40,axis=0),25,225).astype(int)
        return "#%02x%02x%02x"%tuple(color)
    aspect=(right-left)/max(1,bottom-top)
    return dict(sail=tone(.08,.64),hull=tone(.73,.97),
                height=round(max(.8,min(1.24,1.32/max(.25,aspect))),3))
