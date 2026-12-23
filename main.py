import json
import os
import queue
import re
import sqlite3
import subprocess
import threading
import tkinter as tk
from pathlib import Path
from tkinter import messagebox, simpledialog
from html.parser import HTMLParser
from urllib.parse import urlsplit
from urllib.request import Request, urlopen, build_opener, HTTPRedirectHandler
from urllib.error import HTTPError

BG, PANEL, INK, MINT = "#10162c", "#1c2643", "#eef5ff", "#83f5cb"


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def parse(text):
    short = re.search(r'https?://b23\.tv/([A-Za-z0-9]+)', text)
    if short:
        try:
            with build_opener(NoRedirect).open(
                Request("https://b23.tv/" + short[1], method="GET"), timeout=8
            ):
                raise ValueError("请复制视频地址栏的完整链接")
        except HTTPError as exc:
            if exc.code not in (301, 302, 303, 307, 308):
                raise
            text = exc.headers.get("Location", "")
    match = re.search(r'(?<![A-Za-z0-9])(BV[A-Za-z0-9]{10}|av[0-9]{1,15})(?![A-Za-z0-9])', text)
    if not match:
        raise ValueError("请粘贴 B 站视频链接或 BV 号")
    part = re.search(r'[?&]p=(\d{1,5})\b', text)
    return match[1], max(1, int(part[1])) if part else 1


import base64

SCRIPT = r"""
$ErrorActionPreference='Stop'
[Console]::OutputEncoding=New-Object System.Text.UTF8Encoding($false)
Add-Type -AssemblyName System.Windows.Forms
$d=Join-Path $env:ProgramFiles 'Microsoft Office\root\Office16\ADDINS\Microsoft Power Query for Excel Integrated\bin'
Add-Type -Path "$d\Microsoft.Web.WebView2.Core.dll"
Add-Type -Path "$d\Microsoft.Web.WebView2.WinForms.dll"
$f=New-Object Windows.Forms.Form
$f.Text='Orbit  /  Player'
$f.Width=1040
$f.Height=750
$v=New-Object Microsoft.Web.WebView2.WinForms.WebView2
$v.Dock='Fill'
$v.CreationProperties=New-Object Microsoft.Web.WebView2.WinForms.CoreWebView2CreationProperties
$v.CreationProperties.UserDataFolder=$env:ORBIT_PROFILE
$f.Controls.Add($v)
$t=New-Object Windows.Forms.Timer
$t.Interval=1200
$script:view=0
$f.ShowInTaskbar=$false
$f.StartPosition='Manual'
$f.Left=[Windows.Forms.SystemInformation]::VirtualScreen.Left-1200
$f.Top=0
$f.Opacity=0
$f.add_FormClosing({
 param($sender,$e)
 if(!$script:exitNow -and $e.CloseReason -eq 'UserClosing'){
   $e.Cancel=$true
   $f.Hide()
 }
})
$v.add_CoreWebView2InitializationCompleted({
 param($sender,$e)
 if(!$e.IsSuccess){$script:exitNow=$true;$f.Close();return}
 $v.CoreWebView2.add_NewWindowRequested({param($s,$a) $a.Handled=$true})
 $v.CoreWebView2.IsMuted=$true
 if($env:ORBIT_SCAN -eq '1'){
   $script:init=$v.CoreWebView2.AddScriptToExecuteOnDocumentCreatedAsync("document.addEventListener('play',e=>{if(e.target instanceof HTMLMediaElement)e.target.pause()},true)")
 }else{$v.Source=[uri]$env:ORBIT_URL}
 [Console]::WriteLine('READY')
})
$t.Interval=350
$t.add_Tick({
 if(!(Test-Path -LiteralPath $env:ORBIT_CMD) -or !(Get-Process -Id ([int]$env:ORBIT_PID) -ErrorAction SilentlyContinue)){
   $script:exitNow=$true;$f.Close();return
 }
 if(!$v.CoreWebView2){return}
 if($script:init){
   if(!$script:init.IsCompleted){return}
   $script:init=$null
   $v.Source=[uri]$env:ORBIT_URL
 }
 try{$cmd=[IO.File]::ReadAllText($env:ORBIT_CMD)|ConvertFrom-Json}catch{return}
 if($cmd.view -ne $script:view){
   $script:view=$cmd.view
   if($cmd.view -gt 0){
     $f.Opacity=1;$f.Left=70;$f.Top=60;$f.ShowInTaskbar=$true;$f.Show();$f.WindowState='Normal';$f.Activate()
   }else{$f.ShowInTaskbar=$false;$f.Hide()}
 }
 if($script:pending){
   if(!$script:pending.IsCompleted){return}
   if($script:pending.Status -eq 'RanToCompletion'){
     $line=$script:pending.Result
     if($line -and $line -ne 'null' -and $line -ne $script:last){
       if($script:view -eq 0 -and $line.Contains(',"playing",') -and $f.Visible){$f.Hide()}
       [Console]::WriteLine($line)
       $script:last=$line
       if($env:ORBIT_SCAN -eq '0'){$v.CoreWebView2.IsMuted=$false}
     }
   }
 }
 if($env:ORBIT_SCAN -eq '0' -and [datetime]::UtcNow.Ticks -gt $script:nextIds){
   $script:nextIds=[datetime]::UtcNow.Ticks+20000000
   try{
     $ids=($v.CoreWebView2.Environment.GetProcessInfos() | ForEach-Object {$_.ProcessId}) -join ','
     if($ids -and $ids -ne $script:previousIds){[Console]::WriteLine('PIDS '+$ids);$script:previousIds=$ids}
   }catch{}
 }
 $cmd | Add-Member -NotePropertyName audible -NotePropertyValue ([bool]$v.CoreWebView2.IsDocumentPlayingAudio) -Force
 $js=$env:ORBIT_JS.Replace('COMMAND_OBJECT',($cmd|ConvertTo-Json -Compress))
 $script:pending=$v.CoreWebView2.ExecuteScriptAsync($js)
})
$f.add_Shown({$t.Start()})
$null=$v.EnsureCoreWebView2Async($null)

[Windows.Forms.Application]::Run($f)
$t.Dispose()
$v.Dispose()
"""

LOGIN_SCRIPT = SCRIPT.split("$f.ShowInTaskbar")[0] + r"""
$f.Text='Orbit  /  Bilibili Login'
$v.Source=[uri]'https://passport.bilibili.com/login'
$stopLogin=Join-Path (Split-Path $env:ORBIT_PROFILE) ("close-login-"+$env:ORBIT_PID)
$t.Interval=200
$t.add_Tick({
 if([IO.File]::Exists($stopLogin)){$f.Close();return}
 if(!(Get-Process -Id ([int]$env:ORBIT_PID) -ErrorAction SilentlyContinue)){$f.Close()}
})
$t.Start()
[Windows.Forms.Application]::Run($f)
$t.Dispose()
$v.Dispose()
"""

def login_window(profile):
    return subprocess.Popen([os.environ["SystemRoot"]+r"\System32\WindowsPowerShell\v1.0\powershell.exe",
        "-NoProfile","-STA","-Command",LOGIN_SCRIPT],creationflags=subprocess.CREATE_NO_WINDOW,
        env=dict(os.environ,ORBIT_PROFILE=str(profile),ORBIT_PID=str(os.getpid())))


PROBE = r"""
(()=>{
 if(location.hostname!=='www.bilibili.com'||location.pathname.split('/')[2]!==CODE ||
    Number(new URLSearchParams(location.search).get('p')||1)!==PART)return null;
 const q=s=>document.querySelector(s);
 const cmd=COMMAND_OBJECT;
 const visible=el=>el.getClientRects().length && getComputedStyle(el).visibility!=='hidden';
 const login=!cmd.scan && (
   [...document.querySelectorAll('.bili-mini-login,.bili-mini-mask-wp,.login-scan-box,iframe[src*="passport.bilibili.com"]')].some(el=>visible(el)&&el.offsetWidth>150&&el.offsetHeight>100) ||
   [...document.querySelectorAll('h1,h2,h3,h4,[class*=login] span,[class*=login] div')].some(el=>el.childElementCount===0 &&
   /^(Scan QR Code to Login|扫码登录|扫描二维码登录|请扫码登录|哔哩哔哩扫码登录)$/i.test(el.textContent.trim())&&visible(el)));
 if(login)return ['login',0,'','login',0];
 const title=q('h1.video-title, .video-info-title h1, h1')?.textContent.trim() ||
 q('meta[property="og:title"]')?.content;
 if(!title||/安全验证|访问异常|出错啦|验证码/.test(title))return null;
 const candidates=[...document.querySelectorAll('video,bwp-video')];
 const video=candidates.filter(v=>typeof v.play==='function' && typeof v.pause==='function')
   .sort((a,b)=>Number(!b.paused && b.currentTime>0)-Number(!a.paused && a.currentTime>0)||Number(b.readyState>0)-Number(a.readyState>0)||b.clientWidth-a.clientWidth)[0];
 let seconds=Number.isFinite(video?.duration)?Math.floor(video.duration):0;
 const clock=q('.bpx-player-ctrl-time-duration')?.textContent.trim();
 if(clock && /^\d+(:\d+)+$/.test(clock))seconds=clock.split(':').reduce((a,b)=>a*60+Number(b),0);
 const src=q('meta[property="og:image"],meta[itemprop="image"]')?.content||q('video')?.poster;
 if(src && !window.__orbitThumb){
   window.__orbitThumb='wait';
   const img=new Image();
   img.crossOrigin='anonymous';
   img.onload=()=>{
     const c=document.createElement('canvas');c.width=96;c.height=60;
     c.getContext('2d').drawImage(img,0,0,96,60);
     window.__orbitThumb=c.toDataURL().split(',')[1];
   };
   img.src=src;
 }
 let state='missing', pos=0;
 const readTime=sel=>(q(sel)?.textContent||'').trim().split(':').reduce((a,b)=>a*60+Number(b),0);
 if(cmd.scan){
   for(const el of candidates)el.pause?.();
 }else if(video){
   state='buffer';
   if(video.orbitVolume!==cmd.volume){
     video.volume=cmd.volume/100;video.orbitVolume=cmd.volume;
   }
   if(video.orbitAction!==cmd.action || (cmd.play && video.paused && !video.orbitBlocked && video.readyState>=2 && video.orbitEarly)){
     video.orbitEarly=video.readyState<2;
     video.orbitAction=cmd.action;
     video.orbitBlocked=false;
     if(cmd.play){
       video.muted=false;
       try{Promise.resolve(video.play()).catch(()=>{video.orbitBlocked=true})}
       catch(e){video.orbitBlocked=true}
     }else video.pause();
   }
   if(cmd.seek>=0 && cmd.seek<seconds && video.readyState!==0 && video.orbitSeek!==cmd.action){
     try{video.currentTime=cmd.seek;video.orbitSeek=cmd.action}catch(e){}
   }
   pos=Math.floor(video.currentTime||0);
   if(video.error)state='error';
   else if(video.ended)state='ended';
   else if(video.paused && video.orbitBlocked)state='blocked';
   else if(video.paused && (!cmd.play || video.readyState>=2))state='paused';
   else if(!video.paused && (pos>0 || video.readyState>=3))state='playing';
 }else{
   const btn=q('.bpx-player-ctrl-play');
   pos=readTime('.bpx-player-ctrl-time-current')||0;
   if(btn && seconds>0){
     const label=[btn.title,btn.getAttribute('aria-label'),btn.getAttribute('data-title'),btn.getAttribute('data-state')].join(' ');
     const playing=/暂停|pause/i.test(label);
     const known=playing || /播放|play/i.test(label);
     if(known && window.orbitClick!==cmd.action){
       window.orbitClick=cmd.action;
       if(playing!==cmd.play)btn.click();
     }
     if(pos>0 && known)state=playing?'playing':'paused';
   }
 }
 if(!cmd.scan && cmd.play && state!=='ended'){
   const elapsed=readTime('.bpx-player-ctrl-time-current');
   const moving=elapsed>0 && elapsed>window.__orbitPreviousTime;
   if(moving)window.__orbitMovingUntil=Date.now()+2200;
   window.__orbitPreviousTime=elapsed;
   if(cmd.audible || Date.now()<window.__orbitMovingUntil){
     if(!pos && Number.isFinite(elapsed))pos=elapsed;
     state='playing';
   }
 }
 if(!window.orbitSent)window.orbitSent='';
 const thumb=window.__orbitThumb||'';
 const image=window.orbitSent===thumb?'':thumb;
 window.orbitSent=thumb;
 return [title,seconds,image,state,pos];

})()
"""


def browser(url, profile, path, scan):
    code,part=parse(url)
    if url!=f"https://www.bilibili.com/video/{code}/?p={part}":
        raise ValueError("无效地址")
    env=dict(os.environ, ORBIT_URL=url, ORBIT_PID=str(os.getpid()), ORBIT_SCAN=str(int(scan)), ORBIT_CMD=str(path), ORBIT_PROFILE=str(profile),
             ORBIT_JS=PROBE.replace("CODE",json.dumps(code)).replace("PART",str(part)))
    return subprocess.Popen([os.environ["SystemRoot"]+r"\System32\WindowsPowerShell\v1.0\powershell.exe",
            "-NoProfile","-STA","-Command",SCRIPT],stdout=subprocess.PIPE,
            encoding="utf8",errors="replace",env=env,creationflags=subprocess.CREATE_NO_WINDOW)


def unpack(line):
    title,sec,data=json.loads(line)
    if not isinstance(title,str) or not title.strip():
        raise ValueError()
    sec=int(sec or 0)
    duration=f"{sec//3600}:{sec//60%60:02}:{sec%60:02}" if sec>0 else ""
    blob=base64.b64decode(data) if data and data.startswith("iVBOR") and len(data)<60000 else None
    return title[:250],duration,blob


def open_player(url):
    for folder in ("ProgramFiles(x86)", "ProgramFiles", "LOCALAPPDATA"):
        exe = Path(os.environ.get(folder, "C:/")) / "Microsoft/Edge/Application/msedge.exe"
        if exe.is_file():
            subprocess.Popen([str(exe), "--app=" + url, "--window-size=900,680"])
            return
    raise OSError("未找到 Microsoft Edge")


import tempfile
import time


class Session:
    def __init__(self, url, profile, updates, scan, resume, volume):
        self.url, self.scan = url, scan
        self.started = time.monotonic()
        self.path = Path(tempfile.mkdtemp(prefix="orbit-")) / "control.json"
        self.command = dict(action=1, view=0, play=not scan, scan=scan, seek=resume, volume=volume)
        self.send()
        self.proc = browser(url, profile, self.path, scan)
        self.login=False
        self.ready=False
        self.problem='未收到视频页信息'
        self.last = None
        self.playing = not scan
        self.deadline = self.started+35
        self.audio_pids=set()
        def read():
            for line in self.proc.stdout:
                try:
                    if line.startswith("PIDS "):
                        self.audio_pids={int(p) for p in line[5:].strip().split(",") if p.isdecimal()}
                        continue
                    value=json.loads(line)
                    if isinstance(value,list) and len(value)==5:
                        updates.put((self,value))
                except ValueError:
                    continue
            self.proc.wait()
            updates.put((self,None))
        threading.Thread(target=read,daemon=True).start()

    def send(self, **changes):
        self.command.update(changes)
        tmp=self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.command),encoding="ascii")
        tmp.replace(self.path)

    def stop(self):
        self.path.unlink(missing_ok=True)
        def cleanup():
            try:
                self.proc.wait(timeout=3)
            except subprocess.TimeoutExpired:
                self.proc.terminate()
            try:
                self.path.parent.rmdir()
            except OSError:
                pass
        threading.Thread(target=cleanup,daemon=True).start()


def clock(n):
    n=int(n)
    return f"{n//3600}:{n//60%60:02}:{n%60:02}"


class Orbit:
    def __init__(self, root, directory):
        self.root = root
        directory.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(directory / "orbit.sqlite3")
        self.db.execute("CREATE TABLE IF NOT EXISTS tracks(url TEXT PRIMARY KEY,title TEXT,duration TEXT,cover BLOB,pos INTEGER)")
        self.events = queue.Queue()
        self.updates = queue.Queue()
        self.player = None
        self.profile = directory / "WebView"
        root.title("Orbit  ·  0.7.7")
        root.geometry("460x630")
        root.minsize(438, 450)
        root.configure(bg=BG)
        root.option_add("*Font", "{Microsoft YaHei UI} 10")
        head = tk.Frame(root, bg=BG)
        head.pack(fill="x", padx=18, pady=16)
        icon = tk.Canvas(head, width=44, height=44, bg=BG, highlightthickness=0)
        icon.pack(side="left")
        icon.create_polygon(3,4,43,2,35,30,15,48,3,22,smooth=True,fill=MINT)
        for x in (9, 23):
            icon.create_oval(x,16,x+6,28,fill="#3233dc",outline="")
        tk.Label(head,text="Orbit",font=("Segoe UI",20,"bold"),bg=BG,fg=INK).pack(side="left",padx=7)
        self.auth=None
        tk.Button(head,text="登录",command=self.login_window,fg=BG,bg=MINT,relief="flat",padx=12).pack(side="right",padx=(12,0))
        self.count = tk.Label(head,bg=BG,fg=MINT)
        self.count.pack(side="right")
        bar = tk.Frame(root,bg=PANEL)
        bar.pack(fill="x",padx=18)
        self.entry = tk.Entry(bar,bg=PANEL,fg=INK,insertbackground=MINT,relief="flat")
        self.entry.pack(side="left",expand=True,fill="x",padx=10)
        self.entry.bind("<Return>",self.add)
        self.button = tk.Button(bar,text="＋ 添加",bg=MINT,fg=BG,relief="flat",command=self.add)
        self.button.pack(side="right",ipady=3)
        self.note = tk.Label(root,text="粘贴链接，或留空点添加读取剪贴板",bg=BG,fg="#afbfdf")
        self.note.pack(anchor="w",padx=18,pady=10)
        tk.Label(root,text="单击播放或暂停   ·   拖动排序   ·   右键管理",bg=BG,fg="#afbfdf").pack(side="bottom",pady=12)
        self.controls()
        self.canvas = tk.Canvas(root,bg=BG,highlightthickness=0)
        self.canvas.pack(fill="both",expand=True,padx=18)
        c = self.canvas
        c.bind("<Configure>",self.draw)
        c.bind("<Button-1>",self.press)
        c.bind("<ButtonRelease-1>",self.release)
        c.bind("<B1-Motion>",self.motion)
        c.bind("<Button-3>",self.menu)
        c.bind("<MouseWheel>",lambda e:c.yview_scroll(-int(e.delta/120),"units"))
        self.start = None
        self.reload()
        self.poll()

    def controls(self):
        self.db.execute("CREATE TABLE IF NOT EXISTS progress(url TEXT PRIMARY KEY, seconds INTEGER)")
        self.player=self.scanner=None
        self.waiting=[]
        self.dragging=False
        self.volume=tk.IntVar(value=70)
        panel=tk.Frame(self.root,bg=PANEL,padx=12,pady=10)
        panel.pack(side="bottom",fill="x",padx=18)
        self.now=tk.Label(panel,bg=PANEL,fg=INK,anchor="w",width=1,text="选择一条收藏开始播放")
        self.now.pack(fill="x")
        line=tk.Frame(panel,bg=PANEL)
        line.pack(fill="x")
        tk.Button(line,text="重试",command=self.retry,fg=MINT,bg=PANEL,relief="flat").pack(side="right")
        self.counter=tk.Label(line,bg=PANEL,fg=MINT,text="0:00:00  /  0:00:00")
        self.counter.pack(side="left")
        def scale(limit):
            return tk.Scale(panel,from_=0,to=limit,orient="horizontal",showvalue=False,
                highlightthickness=0,bg=PANEL,fg=INK,troughcolor=BG,activebackground=MINT,
                bd=0,sliderlength=14,width=10)
        self.slider=scale(1)
        self.slider.pack(fill="x",pady=6)
        self.slider.bind("<ButtonPress-1>",lambda e:setattr(self,"dragging",True))
        self.slider.bind("<ButtonRelease-1>",self.seek)
        def button(text,fn):
            b=tk.Button(panel,text=text,bg=PANEL,fg=MINT,relief="flat",command=fn)
            b.pack(side="left")
            return b
        button("◀◀",lambda:self.step(-1))
        self.toggle=button("播放",self.pause)
        button("▶▶",lambda:self.step(1))
        self.web_button=button("网页",self.show_page)
        button("隐藏",lambda:self.player and self.player.send(view=0))
        tk.Label(panel,text="音量",bg=PANEL,fg=INK).pack(side="left")
        volume=scale(100)
        volume.config(variable=self.volume,length=85,command=lambda x:self.player and self.player.send(volume=int(float(x))))
        volume.pack(side="left",fill="x",expand=True)
        self.root.protocol("WM_DELETE_WINDOW",self.close)
        self.sync()

    def login_window(self):
        if self.auth is not None and self.auth.poll() is None:
            self.note.config(text="登录窗口已打开，请在任务栏切换")
            return
        (self.profile.parent/f"close-login-{os.getpid()}").unlink(missing_ok=True)
        self.auth=login_window(self.profile)
        self.note.config(text="在登录窗口扫码，完成后关闭该窗口")

    def retry(self):
        if self.player and any(row[0]==self.player.url for row in self.rows):
            self.play(self.player.url,True)
        else:
            self.note.config(text="请先选择收藏")

    def close(self):
        for job in (self.player,self.scanner):
            if job: job.stop()
        self.db.close()
        self.root.destroy()

    def scan(self,url):
        if self.player and self.player.url==url:
            self.note.config(text="播放中会自动同步信息")
        elif url not in self.waiting:
            self.waiting.append(url)

    def show_page(self):
        if self.player:
            self.player.send(view=time.time_ns()//1000000)
        else:
            self.note.config(text="请先点击一条收藏")

    def pause(self):
        if self.player and not self.player.ready and not self.player.login and time.monotonic()-self.player.started>15:
            return self.retry()
        if self.player and self.player.login:
            return self.show_page()
        job=self.player
        if not job:
            if self.rows:self.play(self.rows[0][0])
            return
        job.playing=not job.playing
        job.send(action=job.command["action"]+1,play=job.playing,seek=-1)
        self.toggle.config(text="暂停" if job.playing else "播放")

    def seek(self,event):
        self.dragging=False
        job=self.player
        if job:
            job.send(action=job.command["action"]+1,play=job.playing,seek=self.slider.get())

    def step(self,direction):
        urls=[r[0] for r in self.rows]
        if not urls:return
        if self.player and self.player.url in urls:
            self.play(urls[(urls.index(self.player.url)+direction)%len(urls)],True)
        else:self.play(urls[0])

    def play(self,url,force=False):
        if self.player:
            if self.player.url==url and not force:
                self.pause()
                return
            self.player.stop()
            self.player=None
        if self.scanner and self.scanner.url==url:
            self.scanner.stop()
            self.scanner=None
        self.waiting=[u for u in self.waiting if u!=url]
        row=self.db.execute("SELECT seconds FROM progress WHERE url=?",(url,)).fetchone()
        self.web_button.config(text="网页")
        self.player=Session(url,self.profile,self.updates,False,row[0] if row else -1,self.volume.get())
        self.note.config(text="正在加载，若未播放请点「网页」")
        self.now.config(text=next(r[1] for r in self.rows if r[0]==url))
        self.toggle.config(text="暂停")
        self.slider.set(0)
        self.counter.config(text="加载中…")

    def sync(self):
        self.root.after(200,self.sync)
        if self.auth is not None and self.auth.poll() is not None:
            self.note.config(text="登录窗口已关闭，若已登录请点「重试」" if not self.auth.returncode else "登录组件启动失败")
            self.auth=None
        current=self.player
        if current and current.login:
            self.note.config(text="B 站显示登录框，点「登录」扫码后再播放")
        elif current and not current.ready and time.monotonic()-current.started>15:
            self.note.config(text="加载超时 · 可先登录，再点「重试」")
            self.counter.config(text="超时 · "+current.problem)
            self.toggle.config(text="重试")
        elif current and not current.ready and time.monotonic()-current.started>7:
            self.note.config(text="仍在等待播放，按需点击「网页」查看")
            self.counter.config(text=current.problem)
        if self.scanner and time.monotonic()>self.scanner.deadline:
            if not self.scanner.last:self.note.config(text="已收藏，信息未取得，右键可重试")
            self.scanner.stop()
            self.scanner=None
        if self.waiting and not self.scanner:
            url=self.waiting.pop(0)
            if any(row[0]==url for row in self.rows):
                self.scanner=Session(url,self.profile,self.updates,True,-1,0)
        while not self.updates.empty():
            job,value=self.updates.get_nowait()
            if job not in (self.player,self.scanner):continue
            if value is None:
                job.stop()
                if job.scan:self.scanner=None
                else:
                    self.player=None
                    self.toggle.config(text="播放")
                self.note.config(text="播放组件已退出，右键可用 Edge 打开")
                continue
            try:
                title,duration,cover=unpack(json.dumps(value[:3]))
                state,pos=value[3],int(value[4])
                total=int(value[1] or 0)
            except (ValueError,TypeError,AttributeError):continue
            if not job.scan and state=="login":
                job.login=True
                job.playing=False
                self.toggle.config(text="播放")
                self.web_button.config(text="网页")
                self.counter.config(text="等待 B 站登录 · 已保留进度")
                continue
            if job.login:
                job.login=False
                self.web_button.config(text="网页")
                self.note.config(text="登录框已关闭，若仍暂停请点播放")
            if job.last!=(title,duration) or cover:
                with self.db:
                    self.db.execute("""UPDATE tracks SET title=?,duration=coalesce(nullif(?,''),duration),
                        cover=coalesce(?,cover) WHERE url=?""",(title,duration,cover,job.url))
                self.reload()
                job.last=(title,duration)
                if job.scan:
                    self.note.config(text="已收藏并同步可用信息")
                    if cover and duration:job.deadline=0
                    else:job.deadline=min(job.deadline,time.monotonic()+9)
            if job.scan:continue
            self.now.config(text=title)
            if state in ("missing","buffer","error","blocked"):
                job.problem={"missing":"未找到可控视频","buffer":"等待视频缓冲","error":"视频加载失败","blocked":"需要手动点播放"}[state]
                self.counter.config(text=job.problem)
                continue
            if state=="playing" or not job.command["play"]:
                job.ready=True
            elif not job.ready:
                job.problem="播放器已暂停"
                if time.monotonic()-job.started>7:continue
            job.playing=state=="playing"
            self.toggle.config(text="暂停" if job.playing else "播放")
            self.note.config(text="播放中" if job.playing else "已暂停 · 如需登录或确认播放请点「网页」")
            if not self.dragging:
                self.slider.config(to=max(1,total))
                self.slider.set(pos)
                self.counter.config(text=clock(pos)+"  /  "+clock(total))
            if total>0 and (pos>0 or state=="ended"):
                with self.db:
                    self.db.execute("INSERT OR REPLACE INTO progress VALUES(?,?)",
                                    (job.url,0 if state=="ended" or pos>=total-2 else pos))


    def reload(self):
        self.rows = list(self.db.execute("SELECT url,title,duration,cover FROM tracks ORDER BY pos"))
        self.images = {}
        for url, _, _, blob in self.rows:
            if blob:
                try:
                    self.images[url] = tk.PhotoImage(data=blob,format="png")
                except tk.TclError:
                    pass
        self.draw()

    def draw(self,event=None):
        c = self.canvas
        c.delete("all")
        w = max(300,c.winfo_width())
        self.count.config(text=f"{len(self.rows):02}   /   收藏")
        c.configure(scrollregion=(0,0,w,80*len(self.rows)))
        if not self.rows:
            c.create_text(w/2,90,text="还没有收藏，添加第一段长视频吧",fill=INK)
        for i,(url,title,duration,_) in enumerate(self.rows):
            y = i*80
            c.create_rectangle(0,y,w,y+74,fill=PANEL,outline="")
            if url in self.images:
                c.create_image(56,y+37,image=self.images[url])
            else:
                c.create_text(56,y+37,text="▶",fill=MINT,font=("Segoe UI",17))
            label = c.create_text(116,y+17,text=title,anchor="w",fill=INK)
            while len(title)>1 and c.bbox(label)[2]>w-24:
                title = title[:-1]
                c.itemconfigure(label,text=title+"…")
            c.create_text(116,y+50,text=duration or "点击同步信息",fill=MINT,anchor="w")
            c.create_text(w-14,y+37,text="≡",fill="#93a7cd")

    def add(self,event=None,source=None):
        if self.button["state"] == "disabled":
            return
        try:
            text = source or self.entry.get().strip() or self.root.clipboard_get()
        except tk.TclError:
            self.note.config(text="剪贴板里没有链接")
            return
        self.button.config(state="disabled")
        self.note.config(text="正在保存链接…")
        def worker():
            try:
                code,part = parse(text)
                url = f"https://www.bilibili.com/video/{code}/?p={part}"
                shared = re.search(r"【(.{1,250}?)】", text)
                info = (shared[1] if shared else code + f" · P{part}", "", None)
                self.status = "已收藏，正在静音读取信息"
                self.events.put((url,info,text))
            except Exception as err:
                self.events.put((None,str(err) if isinstance(err,ValueError) else "短链解析失败，请用完整链接",text))
        threading.Thread(target=worker,daemon=True).start()

    def poll(self):
        self.root.after(120,self.poll)
        try:
            url,info,text = self.events.get_nowait()
        except queue.Empty:
            return
        self.button.config(state="normal")
        if not url:
            self.note.config(text=info)
            return
        with self.db:
            self.db.execute("""INSERT INTO tracks VALUES(?,?,?,?,(SELECT coalesce(max(pos),-1)+1 FROM tracks))
                ON CONFLICT(url) DO UPDATE SET title=excluded.title,duration=coalesce(nullif(excluded.duration,''),tracks.duration),
                cover=coalesce(excluded.cover,tracks.cover) WHERE excluded.title != ?""",
                (url,*info,parse(url)[0] + f" · P{parse(url)[1]}"))
        if self.entry.get().strip()==text:
            self.entry.delete(0,"end")
        self.scan(url)
        self.note.config(text=getattr(self,"status","已保存"))
        self.reload()

    def index(self,e):
        return int(self.canvas.canvasy(e.y)//80)

    def press(self,e):
        i = self.index(e)
        if 0<=i<len(self.rows):
            self.start = (self.rows[i][0],e.y)

    def motion(self,e):
        c = self.canvas
        c.delete("line")
        if not self.start:
            return
        if e.y<12 or e.y>c.winfo_height()-12:
            c.yview_scroll(-1 if e.y<12 else 1,"units")
        y = self.index(e)*80
        c.create_line(0,y,c.winfo_width(),y,fill=MINT,width=2,tags="line")

    def release(self,e):
        self.canvas.delete("line")
        if not self.start:
            return
        url,y = self.start
        self.start = None
        if abs(e.y-y)<6:
            try:
                self.play(url)
            except OSError as err:
                self.note.config(text=str(err))
            return
        urls = [r[0] for r in self.rows]
        urls.remove(url)
        urls.insert(max(0,self.index(e)),url)
        with self.db:
            self.db.executemany("UPDATE tracks SET pos=? WHERE url=?",enumerate(urls))
        self.reload()

    def menu(self,e):
        i = self.index(e)
        if not 0<=i<len(self.rows):
            return
        self.row_menu(self.rows[i][0],e.x_root,e.y_root)

    def row_menu(self,url,x,y):
        i=next(j for j,r in enumerate(self.rows) if r[0]==url)
        def rename():
            title = simpledialog.askstring("编辑标题","输入视频名或粘贴分享文字",initialvalue=self.rows[i][1],parent=self.root if self.root.winfo_viewable() else None)
            if title and title.strip():
                shared = re.search(r"【(.{1,250}?)】", title)
                with self.db:
                    self.db.execute("UPDATE tracks SET title=? WHERE url=?",((shared[1] if shared else title.strip())[:250],url))
                self.reload()
                self.note.config(text="标题已保存，刷新成功后会使用视频原名")
        def remove():
            if messagebox.askyesno("移除收藏","从列表移除这个视频？"):
                with self.db:
                    self.db.execute("DELETE FROM progress WHERE url=?",(url,))
                    self.db.execute("DELETE FROM tracks WHERE url=?",(url,))
                self.reload()
        menu = tk.Menu(self.root,tearoff=False)
        menu.add_command(label="编辑标题",command=rename)
        menu.add_command(label="刷新信息",command=lambda:self.scan(url))
        menu.add_command(label="用 Edge 打开",command=lambda:open_player(url))
        menu.add_command(label="移除收藏",command=remove)
        menu.tk_popup(x,y)


import ctypes as ct
import uuid
import mmap
import struct
from contextlib import ExitStack

# Core Audio exposes the current peak without recording or storing any samples.
def guid(text):
    return (ct.c_byte*16).from_buffer_copy(uuid.UUID(text).bytes_le)


def com(obj, slot, *types):
    table=ct.cast(obj,ct.POINTER(ct.POINTER(ct.c_void_p))).contents
    return ct.WINFUNCTYPE(ct.c_long,ct.c_void_p,*types)(table[slot])


def peak_interfaces(stack, pids):
    ptr=ct.c_void_p
    def own(result, obj, scope):
        if result<0 or not obj.value:
            raise OSError(result)
        scope.callback(com(obj,2),obj)
        return obj
    def get(obj,slot,scope,*args):
        dest=ptr()
        hr=com(obj,slot,*(type(a) for a in args),ptr)(obj,*args,ct.byref(dest))
        return own(hr,dest,scope)
    enum=ptr()
    create=ct.windll.ole32.CoCreateInstance
    own(create(guid('BCDE0395-E52F-467C-8E3D-C4579291692E'),None,1,
               guid('A95664D2-9614-4F35-A746-DE8DB63617E6'),ct.byref(enum)),enum,stack)
    device=get(enum,4,stack,ct.c_int(0),ct.c_int(1))
    if pids is None:
        meter=get(device,3,stack,ct.cast(guid('C02216F6-8C67-4B5B-9D00-D008E73E0064'),ptr),ct.c_int(23),ptr())
        return [(meter,com(meter,3,ptr))]
    manager=get(device,3,stack,ct.cast(guid('77AA99A0-1BD6-484F-8BC7-2C654C9A9B6F'),ptr),ct.c_int(23),ptr())
    sessions=get(manager,5,stack)
    count=ct.c_int()
    com(sessions,3,ptr)(sessions,ct.byref(count))
    meters=[]
    for i in range(count.value):
        with ExitStack() as local:
            try:
                session=get(sessions,4,local,ct.c_int(i))
                control=get(session,0,local,ct.cast(guid('BFB7FF88-7239-4FC9-8FA2-07C950BE9C6D'),ptr))
                pid=ct.c_uint()
                com(control,14,ptr)(control,ct.byref(pid))
                if pid.value in pids:
                    meter=get(session,0,stack,ct.cast(guid('C02216F6-8C67-4B5B-9D00-D008E73E0064'),ptr))
                    meters.append((meter,com(meter,3,ptr)))
            except OSError:
                continue
    return meters


import math


class Attack:
    """Adapt to the recent level. No timer-driven beat when audio is steady."""
    def __init__(self):
        self.avg = self.prev = self.tail = self.hold = self.body = 0.
        self.crest = .025
        self.motion = 0.

    def sample(self, peak, dt):
        dt = min(.1, max(.001, dt))
        x = max(0., min(1., peak) - .0005)
        self.crest = max(x, .012, self.crest * math.exp(-dt/2.4))
        ref = max(.006, self.avg, .24*self.crest)
        # A soft knee preserves differences between typical and very loud hits.
        edge = max(0., (x-self.prev)/ref - .025)
        accent = max(0., (x-self.avg)/ref - .055)
        self.prev = x
        self.avg += (x-self.avg)*(-math.expm1(-dt/.26))
        weight = min(1., x/.014)
        drive = 1.09*(.48*edge + .72*accent)*weight
        target = drive/(drive+.70)
        self.hold -= dt
        if target > self.tail:
            self.tail = target
            self.hold = .036
        elif self.hold <= 0:
            self.tail *= math.exp(-dt/.103)
        self.body += (target-self.body)*(-math.expm1(-dt/.08))
        goal = .86*self.tail + .14*self.body
        tau = .026 if goal > self.motion else .043
        self.motion += (goal-self.motion)*(-math.expm1(-dt/tau))
        return self.motion, self.tail, self.body


def monitor(app):
    initialized=ct.windll.ole32.CoInitializeEx(None,0)
    old=None
    try:
        while not app.shutdown.is_set():
            job=app.player
            if not job or not job.playing or not job.ready or job.login:
                old=None
                app.level[:]=bytes(16)
                app.shutdown.wait(.08)
                continue
            mode=app.system_peak
            if old!=(job,mode):
                old=(job,mode)
                beat=Attack()
                last=time.monotonic()
                heard=0
            try:
                with ExitStack() as stack:
                    meters=peak_interfaces(stack,None if mode else job.audio_pids|{job.proc.pid})
                    until=time.monotonic()+(4 if meters else .6)
                    while app.player is job and job.playing and mode==app.system_peak and time.monotonic()<until:
                        peak=0.
                        valid=False
                        for obj,fn in meters:
                            value=ct.c_float()
                            if fn(obj,ct.byref(value))>=0:
                                valid=True
                                peak=max(peak,value.value)
                        now=time.monotonic()
                        if peak>.0004:heard=now
                        status=3 if valid and now-heard<1.5 else 2 if valid else 1
                        app.level[:]=struct.pack('<fffi',*beat.sample(peak,now-last),status)
                        last=now
                        if app.shutdown.wait(.012 if valid else .08):return
            except (OSError,ValueError,ct.ArgumentError):
                app.level[:]=struct.pack('<fffi',0,0,0,-1)
                app.shutdown.wait(1)
    finally:
        if initialized>=0:ct.windll.ole32.CoUninitialize()


WIDGET=r'''
$ErrorActionPreference='Stop'
Add-Type -AssemblyName PresentationFramework
[Console]::OutputEncoding=New-Object Text.UTF8Encoding($false)
function emit($msg){[Console]::WriteLine([string]$msg)}
function xaml($body){
[Windows.Markup.XamlReader]::Parse($body.Replace('NSHERE','xmlns="http://schemas.microsoft.com/winfx/2006/xaml/presentation"'))
}
function overlay {
$w=New-Object Windows.Window
$w.WindowStyle='None';$w.AllowsTransparency=$true;$w.Background=$null
$w.ShowInTaskbar=$false;$w.Topmost=$true;$w.ResizeMode='NoResize'
$w.SizeToContent='WidthAndHeight'
$w
}
function bitmap($bytes){
$b=New-Object Windows.Media.Imaging.BitmapImage
$b.BeginInit();$b.CacheOption='OnLoad';$b.StreamSource=[IO.MemoryStream]::new($bytes);$b.EndInit();$b.Freeze()
$b
}
$head=overlay
$panel=overlay
$bounds=[Windows.SystemParameters]::WorkArea
$head.Left=$bounds.Right-145;$head.Top=$bounds.Top+96
$art=xaml @"
<Grid NSHERE Width="110" Height="110" Background="Transparent">
<Grid Name="Breathing" RenderTransformOrigin=".5,.53">
<Viewbox Margin="6"><Canvas Width="104" Height="104">
<Path Data="M45,100 C30,104 15,68 13,47 C10,22 24,8 46,8 C68,8 90,28 83,51 Q78,72 45,100Z" Stroke="#9efff7" StrokeThickness="1.4">
<Path.Fill><RadialGradientBrush GradientOrigin=".33,.31" RadiusX=".64" RadiusY=".67"><GradientStop Color="#abff20" Offset="0"/><GradientStop Color="#38f643" Offset=".59"/><GradientStop Color="#19f8df" Offset=".84"/><GradientStop Color="#01838c" Offset="1"/></RadialGradientBrush></Path.Fill></Path>
<Path StrokeThickness="2.3" Data="M45,100 C30,104 15,68 13,47 C10,22 24,8 46,8 C68,8 90,28 83,51 Q78,72 45,100Z">
<Path.Stroke><LinearGradientBrush StartPoint=".2,0" EndPoint=".9,.8"><GradientStop Color="#31b313" Offset="0"/><GradientStop Color="#f1ff91" Offset=".28"/><GradientStop Color="#1e9707" Offset=".54"/><GradientStop Color="#12eec3" Offset=".77"/><GradientStop Color="#deffff" Offset="1"/></LinearGradientBrush></Path.Stroke>
</Path>
<Path Stroke="#afffffff" StrokeThickness="1.6" Data="M78,33 Q91,54 57,87 M18,55 Q23,76 34,89"/>
<Path Fill="#abffffff" Data="M20,34 Q28,9 51,14 Q33,17 20,34"/>
<Path Stroke="#09aee4" Data="M20,42 C26,34 33,52 29,67 C24,73 15,51 20,42 M44,69 C37,63 51,34 58,41 C65,48 53,71 44,69"><Path.Fill><RadialGradientBrush><GradientStop Color="#100077" Offset="0"/><GradientStop Color="#1006c8" Offset=".76"/><GradientStop Color="#194cff" Offset="1"/></RadialGradientBrush></Path.Fill></Path>
<Path Stroke="White" StrokeThickness="2.6" StrokeStartLineCap="Round" StrokeEndLineCap="Round" Data="M22,45 L22,49 M55,45 L50,53"/>
</Canvas></Viewbox>
<Image Name="Image" RenderOptions.BitmapScalingMode="HighQuality"/>
<Canvas Name="Lids" Opacity="0" Width="110" Height="110" IsHitTestVisible="False">
<Path Data="M31,39 C38,39 39,64 35,64 C27,64 23,40 31,39Z">
<Path.Fill><LinearGradientBrush StartPoint="0,.5" EndPoint="1,.5"><GradientStop Color="#8ADC00"/><GradientStop Color="#56F119" Offset=".5"/><GradientStop Color="#65FA26" Offset="1"/></LinearGradientBrush></Path.Fill>
<Path.Effect><BlurEffect Radius="1.25"/></Path.Effect>
</Path>
<Ellipse Canvas.Left="47.3" Canvas.Top="38" Width="15" Height="29" RenderTransformOrigin=".5,.5">
<Ellipse.RenderTransform><RotateTransform Angle="19"/></Ellipse.RenderTransform>
<Ellipse.Fill><LinearGradientBrush StartPoint="0,1" EndPoint="1,0"><GradientStop Color="#90FF2E"/><GradientStop Color="#64F732" Offset=".55"/><GradientStop Color="#46EA37" Offset="1"/></LinearGradientBrush></Ellipse.Fill>
<Ellipse.Effect><BlurEffect Radius="1.4"/></Ellipse.Effect>
</Ellipse>
<Image Name="Eyes" Width="110" Height="110" RenderOptions.BitmapScalingMode="HighQuality" Clip="M31,39.6 C37,39 39,63.8 35,63.8 C27.6,63.8 24,40 31,39.6Z M59,39 C68,39 58,67 50,66 C42,65 51,39 59,39Z"/>
</Canvas>
<Canvas Width="110" Height="110" IsHitTestVisible="False">
<Canvas Name="Halo" Width="110" Height="110">
<Polyline Name="Beat" Stroke="#D0FF9FDB" StrokeThickness="1.55" StrokeLineJoin="Miter" StrokeMiterLimit="1.7" StrokeStartLineCap="Round" StrokeEndLineCap="Round">
<Polyline.Effect><DropShadowEffect Color="#FF59BE" ShadowDepth="0" Opacity=".52" BlurRadius="2.6"/></Polyline.Effect>
</Polyline>
<Path Name="LeftStar" Fill="#DE8CFAFF" Data="M25,5 Q25,10 29,10 Q25,10 25,15 Q25,10 21,10 Q25,10 25,5"><Path.RenderTransform><TranslateTransform/></Path.RenderTransform></Path>
<Path Name="RightStar" Fill="#F6FFCAE8" Data="M92,42 Q92,46 96,46 Q92,46 92,50 Q92,46 88,46 Q92,46 92,42"><Path.RenderTransform><TranslateTransform/></Path.RenderTransform></Path>
</Canvas>
</Canvas>
</Grid>
<Canvas Width="110" Height="110" IsHitTestVisible="False">
<Grid Canvas.Left="105" Canvas.Top="22" Width="8" Height="70" Name="Tube" Opacity="0">
<Border Background="#4283FF98" CornerRadius="4"/>
<Border Name="Juice" Height="0" VerticalAlignment="Bottom" Background="#BC66FF86" CornerRadius="4"/>
</Grid>
</Canvas>
</Grid>
"@
$holder=New-Object Windows.Controls.Grid
$art.Margin='5,14,16,7'
[void]$holder.Children.Add($art)
$head.Content=$holder
$stack=New-Object Windows.Controls.StackPanel
$stack.Width=368
$stack.Margin="0,4,0,4"
$panel.Content=$stack
$script:focusUrl="";$script:centerY=31;$script:direction=0
function place {
$right=$head.Left+499 -lt $bounds.Right
foreach($slot in $stack.Children){
[Windows.Controls.Canvas]::SetLeft($slot.Children[0],-30.0)
[Windows.Controls.Canvas]::SetTop($slot.Children[0],(($slot.Height-68)/2))
$slot.Children[0].RenderTransformOrigin=[Windows.Point]::new(.5,.5)
}
$panel.Left=if($head.Left+499 -lt $bounds.Right){$head.Left+130}else{$head.Left-347}
$height=8.0
foreach($slot in $stack.Children){$height+=$slot.Height}
$panel.Top=[Math]::Max($bounds.Top,[Math]::Min($head.Top+65-$script:centerY,$bounds.Bottom-$height))
}
$settle=New-Object Windows.Threading.DispatcherTimer
$settle.Interval=[TimeSpan]::FromMilliseconds(240)
$settle.add_Tick({
$settle.Stop()
if($script:pendingUrl -and $script:pendingUrl -eq $script:focusUrl){
emit ("choose "+$script:pendingUrl)
}
$script:pendingUrl=''
})
function orderClick($sender,$e){
$settle.Stop()
$script:from=$sender.Tag
$script:down=$e.GetPosition($stack).Y
}
function releaseCard($sender,$e){
if(!$script:from){return}
if($script:from -eq $sender.Tag -and [math]::Abs($e.GetPosition($stack).Y-$script:down) -lt 6){$script:focusUrl=$sender.Tag;emit ("play "+$sender.Tag);redraw;progress}
elseif($script:from -ne $sender.Tag){emit ("move "+$script:from+" "+$sender.Tag)}
$script:from=$null
}
function zoomCard($element,[bool]$hovered) {
$base=[double]$element.Resources['baseScale']
$target=if($hovered){$base+.032}else{$base}
$ms=if($hovered){155}else{205}
$ease=[Windows.Media.Animation.CubicEase]::new()
$ease.EasingMode='EaseOut'
$scale=$element.RenderTransform
foreach($dp in @([Windows.Media.ScaleTransform]::ScaleXProperty,[Windows.Media.ScaleTransform]::ScaleYProperty)){
$anim=[Windows.Media.Animation.DoubleAnimation]::new()
$anim.From=$scale.GetValue($dp)
$anim.To=$target
$anim.Duration=[Windows.Duration]::new([TimeSpan]::FromMilliseconds($ms))
$anim.EasingFunction=$ease
$scale.BeginAnimation($dp,$anim)
}
$element.Opacity=if($hovered){1.0}else{$element.Resources['baseAlpha']}
}
function redraw {
$all=@($script:data.rows)
$count=$all.Count
$script:bar=$null
if(!$count){$stack.Children.Clear();$script:focusUrl='';return}
$ids=@($all | ForEach-Object {$_.url})
if(!$settle.IsEnabled -and $script:lastActive -ne $script:data.active -and $script:data.active){
$script:focusUrl=$script:data.active
}
$script:lastActive=$script:data.active
$index=[math]::Max(0,[array]::IndexOf($ids,$script:focusUrl))
$script:focusUrl=$ids[$index]
$old=@{}
foreach($slot in $stack.Children){
$child=$slot.Children[0]
$old[$child.Tag]=@(($slot.TranslatePoint([Windows.Point]::new(0,0),$stack).Y+$slot.Height/2),$child.RenderTransform.ScaleX)
}
$stack.Children.Clear()
$first=-[int][Math]::Floor(([math]::Min(5,$count)-1)/2)
$last=$first+[math]::Min(5,$count)-1
$script:centerY=31
foreach($rank in ($first..$last)){
$item=$all[($index+$rank+$count)%$count]
$distance=[math]::Abs($rank)
$card=xaml @"
<Border NSHERE Width="428" Height="68" Margin="0" VerticalAlignment="Center" HorizontalAlignment="Center" CornerRadius="22" BorderThickness="1" Cursor="Hand">
<Border.BorderBrush><LinearGradientBrush StartPoint="0,0" EndPoint=".75,1"><GradientStop Color="#BAEBFAFF" Offset="0"/><GradientStop Color="#3FAAB7FF" Offset=".5"/><GradientStop Color="#77CFBFFF" Offset="1"/></LinearGradientBrush></Border.BorderBrush>
<Border.Background><LinearGradientBrush StartPoint=".15,0" EndPoint=".9,1"><GradientStop Color="#C848477B" Offset="0"/><GradientStop Color="#C3171E47" Offset=".55"/><GradientStop Color="#B034225B" Offset="1"/></LinearGradientBrush></Border.Background>
<Grid>
<Border Margin="1" CornerRadius="21"><Border.Background><LinearGradientBrush StartPoint="0,0" EndPoint="0,1"><GradientStop Color="#30FFFFFF" Offset="0"/><GradientStop Color="#01FFFFFF" Offset=".46"/><GradientStop Color="#12A2CFFF" Offset="1"/></LinearGradientBrush></Border.Background></Border>
<Border Name="Pic" HorizontalAlignment="Left" Margin="10,0" Width="81" Height="50" CornerRadius="14" Background="#404BB5E8"/>
<TextBlock Name="Title" Margin="104,8,48,0" FontSize="16" FontWeight="SemiBold" FontFamily="Microsoft YaHei UI" TextTrimming="CharacterEllipsis" Foreground="White" VerticalAlignment="Top"/>
<TextBlock Name="Time" Margin="105,33,43,0" FontSize="14" Foreground="#D5E3FF" VerticalAlignment="Top"/>
<TextBlock Name="Play" Text="&#xE768;" FontFamily="Segoe MDL2 Assets" HorizontalAlignment="Right" Margin="0,0,18,0" VerticalAlignment="Center" Foreground="White" FontSize="16"/>
<Border Name="Track" Margin="104,0,25,1" VerticalAlignment="Bottom" Height="12" Background="Transparent"><Border Name="Fill" HorizontalAlignment="Left" Height="3" CornerRadius="2" Width="0" Background="#84FFE1"/></Border>
</Grid>
</Border>
"@
$card.Tag=$item.url;$card.ToolTip=$item.title;[Windows.Controls.ToolTipService]::SetInitialShowDelay($card,1200)
$card.FindName('Title').Text=$item.title
$card.FindName('Time').Text=$item.duration
if($item.pic){
try{$card.FindName('Pic').Background=[Windows.Media.ImageBrush]::new((bitmap ([Convert]::FromBase64String($item.pic))))}catch{}
}
if($item.url -eq $script:data.active){
$card.BorderBrush='#A1FBE9'
$script:bar=$card
$track=$card.FindName('Track')
$track.add_MouseLeftButtonDown({param($sender,$e) $e.Handled=$true;emit ("seek "+[int](10000*$e.GetPosition($sender).X/$sender.ActualWidth))})
}
$card.add_MouseLeftButtonDown({param($sender,$e) orderClick $sender $e})
$card.add_MouseLeftButtonUp({param($sender,$e) releaseCard $sender $e})
$card.add_MouseRightButtonUp({param($sender,$e) emit ("menu "+$sender.Tag)})
$size=@(.80,.63,.51)[$distance]
$card.Resources['baseScale']=$size
$card.Resources['baseAlpha']=@(1.0,.93,.80)[$distance]
$card.Opacity=$card.Resources['baseAlpha']
$card.RenderTransform=[Windows.Media.ScaleTransform]::new($size,$size)
$card.add_MouseEnter({param($sender,$e) zoomCard $sender $true})
$card.add_MouseLeave({param($sender,$e) zoomCard $sender $false})
$slot=New-Object Windows.Controls.Canvas
$slot.Height=@(62,49,41)[$distance]
$slot.Width=368
$slot.ClipToBounds=$false
[void]$slot.Children.Add($card)
[void]$stack.Children.Add($slot)
if($rank -eq $first){$top=0.0}
if(!$rank){$script:centerY=$top+31}
$y=$top+$slot.Height/2
$top+=$slot.Height
if($panel.IsVisible -and $script:direction){
$dy=$script:direction*42
if($old.ContainsKey($card.Tag)){
$prior=$old[$card.Tag]
if([math]::Abs($prior[0]-$y) -lt 95){
$dy=$prior[0]-$y
$card.RenderTransform.ScaleX=$prior[1];$card.RenderTransform.ScaleY=$prior[1]
}else{$dy=$script:direction*13}
}
$slot.RenderTransform=[Windows.Media.TranslateTransform]::new(0,$dy)
glide $slot.RenderTransform ([Windows.Media.TranslateTransform]::YProperty) 0 170
glide $card.RenderTransform ([Windows.Media.ScaleTransform]::ScaleXProperty) $size 170
glide $card.RenderTransform ([Windows.Media.ScaleTransform]::ScaleYProperty) $size 170
}
}
$script:direction=0
place
}
function turnList($delta){
$ids=@($script:data.rows | ForEach-Object {$_.url})
if($ids.Count -lt 2){return}
$settle.Stop()
$settle.Start()
$script:direction=[int]$delta
$index=[math]::Max(0,[array]::IndexOf($ids,$script:focusUrl))
$script:focusUrl=$ids[($index+$delta+$ids.Count)%$ids.Count]
$script:pendingUrl=$script:focusUrl
redraw
progress
}
function progress {
if($script:bar){
$script:bar.FindName('Time').Text=$script:data.time
$script:bar.FindName('Fill').Width=[Math]::Min(297.0,297.0*$script:data.fraction)
$script:bar.FindName('Play').Text=if($script:data.playing){[char]0xE769}else{[char]0xE768}
}
}
$panel.add_MouseWheel({param($sender,$e) $e.Handled=$true;turnList (-[math]::Sign($e.Delta))})
$single=New-Object Windows.Threading.DispatcherTimer
$single.Interval=[TimeSpan]::FromMilliseconds(270)
$single.add_Tick({
$single.Stop()
if($panel.IsVisible){$panel.Hide();foreach($slot in $stack.Children){zoomCard $slot.Children[0] $false}}
elseif($stack.Children.Count){place;$panel.Show()}
else{emit 'add'}
})
$holder.Background=$null
$art.RenderTransformOrigin=[Windows.Point]::new(.5,.49)
$squish=[Windows.Media.ScaleTransform]::new(1.0,1.0)
$art.RenderTransform=$squish
function grabHead {
glide $squish ([Windows.Media.ScaleTransform]::ScaleXProperty) .925 92
glide $squish ([Windows.Media.ScaleTransform]::ScaleYProperty) .855 92
}
function dropHead {
foreach($axis in @([Windows.Media.ScaleTransform]::ScaleXProperty,[Windows.Media.ScaleTransform]::ScaleYProperty)){
$vertical=$axis -eq [Windows.Media.ScaleTransform]::ScaleYProperty
$frames=[Windows.Media.Animation.DoubleAnimationUsingKeyFrames]::new()
$start=$squish.GetValue($axis)
$values=if($vertical){@($start,1.067,.979,1.007,1.0)}else{@($start,1.024,.988,1.004,1.0)}
$times=@(0,119,214,295,370)
for($k=0;$k -lt 5;$k++){
$frame=[Windows.Media.Animation.SplineDoubleKeyFrame]::new()
$frame.Value=$values[$k]
$frame.KeyTime=[Windows.Media.Animation.KeyTime]::FromTimeSpan([TimeSpan]::FromMilliseconds($times[$k]))
$frame.KeySpline=[Windows.Media.Animation.KeySpline]::new(.23,.03,.28,1.0)
[void]$frames.KeyFrames.Add($frame)
}
$squish.BeginAnimation($axis,$frames)
}
}
$head.add_MouseLeftButtonDown({
param($sender,$e)
if($e.ClickCount -eq 2){$single.Stop();emit 'pause';return}
$x=$head.Left;$y=$head.Top
$script:grabbing=$true
grabHead
try{$head.DragMove()}catch{return}finally{$script:grabbing=$false;dropHead}
if([math]::Abs($head.Left-$x)+[math]::Abs($head.Top-$y) -lt 4){$single.Start()}
place
})
$head.add_LocationChanged({place})
$juice=$art.FindName('Juice')
$tube=$art.FindName('Tube')
$beat=$art.FindName('Beat')
$script:attack=0.0;$script:body=0.0
$leftStar=$art.FindName('LeftStar').RenderTransform
$rightStar=$art.FindName('RightStar').RenderTransform
$rim=foreach($i in 0..96){
$t=4.01-4.99*$i/96
$x=58+41*[math]::Cos($t)
$y=27.1+12.9*[math]::Cos($t)+9.6*[math]::Sin($t)
[Windows.Point]::new($x,$y)
}
function waveFrame([double]$level){
$x=[math]::Max(0.0,($level-.055)/.735)
$x=[math]::Min(1.0,$x)
$w=[math]::Max(0.0,[math]::Min(1.0,($x-.245)/.39))
$w=$w*$w*(3-2*$w)
$a=$script:mix*$x
$b=$a*(.94+.06*$w)
$c=$a*(.85+.15*$w)
$tips=@{35=-14.0;45=-19.0;92=-12.0}
$knots=@(0,5,8,11,14,17,21,24,27,30,32,35,37,39,41,45,47,49,52,55,58,61,64,67,70,74,77,81,84,87,89,92,94,96)
$h=@((-.7*$b),(-1.7*$a),(.65*$b),(-1.25*$c),(.4*$a),0,
(-.72*$a),(.8*$c),(-2.4*$b),(-6*$c),(1.8*$a),(-15*$a),(7*$c),(-4*$b),
(10*$a),(-19*$b),(1.5*$a),(-4.5*$c),(.9*$b),(-3*$a),(.65*$c),
(-1.8*$b),(.78*$a),(-1.2*$c),(.53*$b),(-.41*$a),0,
(-.65*$c),(.78*$a),(-5*$b),(1*$c),(-13*$c),(1.5*$b),(-6*$a))
$pts=[Windows.Media.PointCollection]::new(97)
$j=0
for($i=0;$i -le 96;$i++){
if($i -gt $knots[$j+1]){$j++}
$l=$knots[$j];$r=$knots[$j+1]
$t=($i-$l)/($r-$l)
$p=$rim[$i]
$wide=$h[$j]*(1-$t)+$h[$j+1]*$t
$tip=[double]$tips[$i]
if($i -eq 44 -or $i -eq 46){$tip=-6.0}
$v=$w*$wide+(1-$w)*$tip*$a
if($i -eq 17 -or $i -eq 77){$v=0}
$pts.Add([Windows.Point]::new($p.X,($p.Y+$v)))
}
$beat.Points=$pts
$leftStar.X=$pts[5].X-25
$leftStar.Y=$pts[5].Y-10
$rightStar.X=$pts[64].X-92
$rightStar.Y=$pts[64].Y-46
}
$script:volume=70
$script:wheelAt=0
function glide($el,$dp,$value,$ms){
$anim=[Windows.Media.Animation.DoubleAnimation]::new()
$anim.From=$el.GetValue($dp)
$anim.To=$value
$anim.Duration=[Windows.Duration]::new([TimeSpan]::FromMilliseconds($ms))
$ease=[Windows.Media.Animation.QuadraticEase]::new()
$ease.EasingMode='EaseOut'
$anim.EasingFunction=$ease
$el.BeginAnimation($dp,$anim)
}
$breathScale=[Windows.Media.ScaleTransform]::new(1,1)
$lift=[Windows.Media.TranslateTransform]::new(0,0)
$motion=[Windows.Media.TransformGroup]::new()
[void]$motion.Children.Add($breathScale)
[void]$motion.Children.Add($lift)
$art.FindName('Breathing').RenderTransform=$motion
$script:breathing=$false
function breatheAxis($el,$dp,$restValue,$peak,$enabled){
if(!$enabled){glide $el $dp $restValue 390;return}
$frames=[Windows.Media.Animation.DoubleAnimationUsingKeyFrames]::new()
$values=@($restValue,$peak,$restValue)
$times=@(0,1840,4200)
for($i=0;$i -lt 3;$i++){
$key=[Windows.Media.Animation.SplineDoubleKeyFrame]::new()
$key.Value=$values[$i]
$key.KeyTime=[Windows.Media.Animation.KeyTime]::FromTimeSpan([TimeSpan]::FromMilliseconds($times[$i]))
$key.KeySpline=[Windows.Media.Animation.KeySpline]::new(.42,0,.58,1)
[void]$frames.KeyFrames.Add($key)
}
$frames.RepeatBehavior=[Windows.Media.Animation.RepeatBehavior]::Forever
$el.BeginAnimation($dp,$frames)
}
function setBreathing([bool]$enabled){
if($script:breathing -eq $enabled){return}
$script:breathing=$enabled
breatheAxis $breathScale ([Windows.Media.ScaleTransform]::ScaleXProperty) 1 1.026 $enabled
breatheAxis $breathScale ([Windows.Media.ScaleTransform]::ScaleYProperty) 1 1.019 $enabled
breatheAxis $lift ([Windows.Media.TranslateTransform]::YProperty) 0 -2.4 $enabled
}
$fade=New-Object Windows.Threading.DispatcherTimer
$fade.Interval=[TimeSpan]::FromMilliseconds(930)
$fade.add_Tick({
$fade.Stop()
glide $tube ([Windows.UIElement]::OpacityProperty) 0 420
})
function levelChange($v){
$script:volume=[Math]::Max(0,[Math]::Min(100,[int]$v))
glide $tube ([Windows.UIElement]::OpacityProperty) 1 145
glide $juice ([Windows.FrameworkElement]::HeightProperty) ($script:volume*.7) 180
$fade.Stop();$fade.Start()
}
$head.add_MouseWheel({param($sender,$e)
$dir=[math]::Sign($e.Delta)
$script:wheelAt=[datetime]::UtcNow.Ticks
levelChange ($script:volume+5*$dir)
emit ('setvolume '+$script:volume)
})
$map=[IO.MemoryMappedFiles.MemoryMappedFile]::OpenExisting($env:ORBIT_LEVEL)
$meter=$map.CreateViewAccessor()
$script:mix=0.0
waveFrame 0
$script:power=0.0
$script:ceiling=0.08
$pulse=New-Object Windows.Threading.DispatcherTimer
$pulse.Interval=[TimeSpan]::FromMilliseconds(22)
$pulse.add_Tick({
$script:power=[double]$meter.ReadSingle(0)
$script:attack=[double]$meter.ReadSingle(4)
$script:body=[double]$meter.ReadSingle(8)
if($script:data.playing){$script:mix=[math]::Min(1.0,$script:mix+.16)}
else{$script:mix=[math]::Max(0.0,$script:mix-.13)}
waveFrame $script:power
if(!$script:data.playing -and $script:mix -le 0){$pulse.Stop();$script:power=0.0}
})
$head.add_Closed({$pulse.Stop();$fade.Stop();$meter.Dispose();$map.Dispose()})
$ring=$art.FindName('Halo')
$pose=New-Object Windows.Media.TransformGroup
$turn=[Windows.Media.RotateTransform]::new(0,58,27.1)
$shift=[Windows.Media.TranslateTransform]::new()
[void]$pose.Children.Add($turn)
[void]$pose.Children.Add($shift)
$ring.RenderTransform=$pose
$shift.Y=.5
$shift.X=0
$turn.Angle=-3
$ctx=New-Object Windows.Controls.ContextMenu
$petOption=New-Object Windows.Controls.MenuItem
$petOption.Header='桌宠互动'
$petOption.IsCheckable=$true
$petOption.IsChecked=$true
[void]$ctx.Items.Add($petOption)
$breathOption=New-Object Windows.Controls.MenuItem
$breathOption.Header='播放时轻轻呼吸'
$breathOption.IsCheckable=$true
$breathOption.IsChecked=$true
$breathOption.add_Click({setBreathing ($script:data.playing -and $breathOption.IsChecked)})
[void]$ctx.Items.Add($breathOption)
foreach($pair in @('login|登录 B 站','add|＋  添加视频','paste|从剪贴板收藏','allhide|隐藏所有','quit|退出 Orbit')){
$parts=$pair.Split('|')
$opt=New-Object Windows.Controls.MenuItem
$opt.Header=$parts[1];$opt.Tag=$parts[0]
$opt.add_Click({param($sender,$e)
if($sender.Tag -eq 'allhide'){hideOrbit}
else{emit $sender.Tag}
})
[void]$ctx.Items.Add($opt)
}
$signal=New-Object Windows.Controls.MenuItem
$signal.IsEnabled=$false
$source=New-Object Windows.Controls.MenuItem
$source.IsCheckable=$true
$source.Header='跟随系统总音量（含其他应用）'
$source.add_Click({param($sender,$e) emit ('source '+[int]$sender.IsChecked)})
$ctx.Items.Insert(0,$signal)
$ctx.Items.Insert(1,$source)
$ctx.add_Opened({
$label=if($source.IsChecked){'系统'}else{'Orbit'}
$msg=switch($meter.ReadInt32(12)){
-1 {'无法读取音量'}
0 {'等待播放'}
1 {'未匹配到音频会话'}
2 {'暂未检测到声音'}
3 {'已检测到声音'}
}
$signal.Header="光环 · $label · $msg"
})
$head.ContextMenu=$ctx
Add-Type -AssemblyName System.Windows.Forms
$tray=New-Object Windows.Forms.NotifyIcon
$tray.Text='Orbit'
$tray.Icon=[Drawing.SystemIcons]::Application
try{
$bmp=[Drawing.Bitmap]::new($env:ORBIT_ICON)
$ico=[Drawing.Bitmap]::new($bmp,32,32)
$tray.Icon=[Drawing.Icon]::FromHandle($ico.GetHicon())
$bmp.Dispose();$ico.Dispose()
}catch{}
function hideOrbit {
$single.Stop()
$panel.Hide()

$head.Hide()
emit 'allhide'
}
function showOrbit {
$head.Show()
$head.Activate()|Out-Null
}
$tray.add_MouseClick({param($s,$e) if($e.Button -eq 'Left'){showOrbit}})
$tm=New-Object Windows.Forms.ContextMenuStrip
foreach($pair in @('show|显示 Orbit','allhide|隐藏所有','full|控制面板','quit|退出 Orbit')){
$p=$pair.Split('|')
$entry=$tm.Items.Add($p[1])
$entry.Tag=$p[0]
$entry.add_Click({param($s,$e)
switch($s.Tag){
'show'{showOrbit}
'allhide'{hideOrbit}
default{emit $s.Tag}
}
})
}
$tray.ContextMenuStrip=$tm
$tray.Visible=$true
$head.add_Closed({$tray.Visible=$false;$tray.Dispose();$tm.Dispose();$head.Dispatcher.InvokeShutdown()})
$lids=$art.FindName('Lids')
$eyes=$art.FindName('Eyes')
$press=[Windows.Media.ScaleTransform]::new(1,1,43,52)
$eyes.RenderTransform=$press
$tilt=[Windows.Media.RotateTransform]::new()
$hop=[Windows.Media.TranslateTransform]::new()
[void]$motion.Children.Add($tilt)
[void]$motion.Children.Add($hop)
$clockPet=[Diagnostics.Stopwatch]::StartNew()
$script:idle=0
$script:nextBlink=8300
$script:asleep=$false
$script:grabbing=$false
$script:previousSong=''
function eyelid([bool]$down,$ms){
$height=if(!$down){1.0}elseif($script:asleep){.26}else{.025}
$width=if($down){1.035}else{1.0}
glide $press ([Windows.Media.ScaleTransform]::ScaleYProperty) $height $ms
glide $press ([Windows.Media.ScaleTransform]::ScaleXProperty) $width $ms
if($down){glide $lids ([Windows.UIElement]::OpacityProperty) 1 28}
else{
$fadeOut=[Windows.Media.Animation.DoubleAnimation]::new(1,0,[Windows.Duration]::new([TimeSpan]::FromMilliseconds(40)))
$fadeOut.BeginTime=[TimeSpan]::FromMilliseconds($ms-40)
$lids.Opacity=1; $lids.BeginAnimation([Windows.UIElement]::OpacityProperty,$fadeOut)
}
}
$blink=New-Object Windows.Threading.DispatcherTimer
$blink.Interval=[TimeSpan]::FromMilliseconds(119)
$blink.add_Tick({$blink.Stop();if(!$script:asleep){eyelid $false 108}})
function popSong {
$kf=[Windows.Media.Animation.DoubleAnimationUsingKeyFrames]::new()
foreach($pair in @('0,0','70,1.4','211,-5.2','355,0.9','472,0')){
$v=$pair.Split(',')
$key=[Windows.Media.Animation.SplineDoubleKeyFrame]::new()
$key.Value=[double]$v[1]
$key.KeyTime=[Windows.Media.Animation.KeyTime]::FromTimeSpan([TimeSpan]::FromMilliseconds([int]$v[0]))
$key.KeySpline=[Windows.Media.Animation.KeySpline]::new(.24,.1,.3,1)
[void]$kf.KeyFrames.Add($key)
}
$hop.BeginAnimation([Windows.Media.TranslateTransform]::YProperty,$kf)
}
function petStep {
$now=$clockPet.ElapsedMilliseconds
$enabled=$petOption.IsChecked -and !$script:grabbing
$pt=[Windows.Input.Mouse]::GetPosition($head)
$dx=$pt.X-71
$dy=$pt.Y-73
$d=[Math]::Sqrt($dx*$dx+$dy*$dy)
$lean=0.0
if($enabled -and $d -lt 174){$lean=3.5*[math]::Tanh($dx/38)*(1-[math]::Max(0.0,$d-70)/104)}
if([Math]::Abs($lean-$script:lean) -gt .18 -or ($lean -eq 0 -and $script:lean -ne 0)){
$script:lean=$lean
glide $tilt ([Windows.Media.RotateTransform]::AngleProperty) $lean 220
}
if($script:data.playing){
if($enabled -and $script:previousSong -and $script:previousSong -ne $script:data.active){popSong}
$script:previousSong=$script:data.active
}
if($script:data.playing -or !$enabled -or $d -lt 110 -or $panel.IsVisible){$script:idle=$now}
$sleep=$enabled -and $script:data.original -and ($now-$script:idle -ge 120000)
if($sleep -ne $script:asleep){
$script:asleep=$sleep
$blink.Stop()
if($sleep){eyelid $true 560}else{eyelid $false 158}
$script:nextBlink=$now+7200
}
if($enabled -and !$sleep -and $script:data.original -and $now -ge $script:nextBlink){
$script:nextBlink=$now+(Get-Random -Minimum 6800 -Maximum 14600)
eyelid $true 85
$blink.Start()
}
}
$petTimer=New-Object Windows.Threading.DispatcherTimer
$petTimer.Interval=[TimeSpan]::FromMilliseconds(95)
$petTimer.add_Tick({petStep})
$petTimer.Start()
$timer=New-Object Windows.Threading.DispatcherTimer
$timer.Interval=[TimeSpan]::FromMilliseconds(220)
$timer.add_Tick({
if(![IO.File]::Exists($env:ORBIT_STATE) -or !(Get-Process -Id ([int]$env:ORBIT_PID) -ErrorAction SilentlyContinue)){$timer.Stop();$panel.Close();$head.Close();return}
$stamp=[IO.File]::GetLastWriteTimeUtc($env:ORBIT_STATE)
if($stamp -eq $script:stamp){return}
try{$script:data=[IO.File]::ReadAllText($env:ORBIT_STATE)|ConvertFrom-Json}catch{return}
$script:stamp=$stamp
setBreathing ($script:data.playing -and $breathOption.IsChecked)
if($script:data.playing -or $script:mix -gt 0){$pulse.Start()}
if([datetime]::UtcNow.Ticks-$script:wheelAt -gt 4000000 -and $script:volume -ne $script:data.vol){levelChange $script:data.vol}
if($script:data.art -and $script:data.artrev -ne $script:artPath){
try{
$art.FindName('Image').Source=bitmap ([IO.File]::ReadAllBytes($script:data.art))
$eyes.Source=$art.FindName('Image').Source
$art.FindName('Breathing').Children[0].Visibility='Collapsed';$script:artPath=$script:data.artrev
}catch{}
}
if($script:data.rev -ne $script:rev){
redraw
$script:rev=$script:data.rev
if(!$stack.Children.Count){$panel.Hide()}
}
progress
})
$timer.Start()
$head.Show()
try{[Windows.Threading.Dispatcher]::Run()}finally{$tray.Dispose()}
'''
from tkinter import filedialog
import shutil


ALIEN = (Path(__file__).resolve().parent / "assets" / "alien.png").read_bytes()

class FloatOrbit(Orbit):
    def __init__(self,root,directory):
        self.revision=0
        super().__init__(root,directory)
        root.withdraw()
        root.protocol("WM_DELETE_WINDOW",root.withdraw)
        self.art=directory/"orbit-jelly.png"
        if not self.art.exists():
            self.art.write_bytes(ALIEN)
        self.original=self.art.read_bytes()==ALIEN
        self.laststate=None
        self.inbox=queue.Queue()
        self.temp=tempfile.TemporaryDirectory(prefix="orbit-glass-",ignore_cleanup_errors=True)
        self.shutdown=threading.Event()
        self.levelname="OrbitLevel"+uuid.uuid4().hex
        self.system_peak=False
        self.level=mmap.mmap(-1,16,tagname=self.levelname)
        threading.Thread(target=monitor,args=(self,),daemon=True).start()
        self.statefile=Path(self.temp.name)/"view.json"
        self.publish()
        self.widget=subprocess.Popen([os.environ["SystemRoot"]+r"\System32\WindowsPowerShell\v1.0\powershell.exe",
            "-NoProfile","-STA","-Command",WIDGET],stdout=subprocess.PIPE,
            encoding="utf8",errors="replace",creationflags=subprocess.CREATE_NO_WINDOW,
            env=dict(os.environ,ORBIT_ICON=str(self.art),ORBIT_LEVEL=self.levelname,ORBIT_STATE=str(self.statefile),ORBIT_PID=str(os.getpid())))
        def watch():
            for line in self.widget.stdout:self.inbox.put(line.strip())
            self.inbox.put("full")
        threading.Thread(target=watch,daemon=True).start()
        self.tick()

    def close(self):
        if self.auth is not None and self.auth.poll() is None:
            (self.profile.parent/f"close-login-{os.getpid()}").touch()
        self.shutdown.set()
        self.statefile.unlink(missing_ok=True)
        super().close()

    def reload(self):
        super().reload()
        self.revision+=1
        self.cards=[dict(url=url,title=title,duration=duration or "待同步",
                         pic=base64.b64encode(blob).decode() if blob else "")
                    for url,title,duration,blob in self.rows]

    def publish(self):
        job=self.player
        active=job.url if job else ""
        path=str(self.art) if self.art.exists() else ""
        state=dict(original=self.original,vol=self.volume.get(),rev=str(self.revision)+active,active=active,art=path,artrev=str(self.art.stat().st_mtime_ns) if path else "",
                   playing=bool(job and job.ready and job.playing and not job.login),time=self.counter["text"],
                   fraction=self.slider.get()/max(1,float(self.slider["to"])))
        if state!=self.laststate:
            tmp=self.statefile.with_suffix(".tmp")
            tmp.write_text(json.dumps(dict(state,rows=self.cards)),encoding="utf8")
            try:tmp.replace(self.statefile)
            except PermissionError:return
            self.laststate=state

    def tick(self):
        self.root.after(45,self.tick)
        if not self.inbox.empty():
            cmd,*args=self.inbox.get().split()
            if cmd=="quit":
                self.close()
                return
            self.handle(cmd,args)
        self.publish()

    def handle(self,cmd,args):
        urls=[r[0] for r in self.rows]
        if cmd=="full":
            self.root.deiconify()
            self.root.lift()
            self.root.attributes("-topmost",True)
            self.root.after(350,lambda:self.root.attributes("-topmost",False))
            if self.widget.poll() is not None:self.root.protocol("WM_DELETE_WINDOW",self.close)
        elif cmd=="art":
            name=filedialog.askopenfilename(title="选择透明背景的外星人",filetypes=[("PNG","*.png")])
            if name:
                if Path(name).resolve()!=self.art.resolve():shutil.copyfile(name,self.art)
                self.original=self.art.read_bytes()==ALIEN
                self.revision+=1
        elif cmd=="choose" and args[0] in urls:
            if not self.player or self.player.url!=args[0]:
                self.play(args[0])
            elif not self.player.playing and not self.player.login:
                self.pause()
        elif cmd=="play" and args[0] in urls:self.play(args[0])
        elif cmd=="menu" and args[0] in urls:
            self.row_menu(args[0],*self.root.winfo_pointerxy())
        elif cmd=="move" and all(u in urls for u in args):
            source,dest=args
            target=urls.index(dest)
            urls.remove(source)
            urls.insert(target,source)
            with self.db:self.db.executemany("UPDATE tracks SET pos=? WHERE url=?",enumerate(urls))
            self.reload()
        elif cmd=="seek" and self.player:
            self.slider.set(int(args[0])*float(self.slider["to"])/10000)
            self.seek(None)
        elif cmd=="source":self.system_peak=args[0]=="1"
        elif cmd=="setvolume":
            self.volume.set(max(0,min(100,int(args[0]))))
            if self.player:self.player.send(volume=self.volume.get())
        elif cmd=="volume":
            self.volume.set(max(0,min(100,self.volume.get()+int(args[0])*5)))
            if self.player:self.player.send(volume=self.volume.get())
        elif cmd=="add":
            url=simpledialog.askstring("Orbit","粘贴 B 站链接或 BV 号")
            if url:self.add(source=url)
        elif cmd=="paste":self.add()
        elif cmd=="pause":self.pause()
        elif cmd=="prev":self.step(-1)
        elif cmd=="next":self.step(1)
        elif cmd=="login":self.login_window()
        elif cmd=="page":self.show_page()
        elif cmd=="allhide":
            self.root.withdraw()
            if self.player:self.player.send(view=0)
            if self.auth is not None and self.auth.poll() is None:
                (self.profile.parent/f"close-login-{os.getpid()}").touch()
        elif cmd=="hide" and self.player:self.player.send(view=0)


if __name__=="__main__":
    window=tk.Tk()
    app=FloatOrbit(window,Path(os.environ["LOCALAPPDATA"])/"OrbitPlaylist")
    window.mainloop()


