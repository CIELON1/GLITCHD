import sys, os, math, time, json, threading, queue, ctypes, traceback, logging
from collections import deque
from pathlib import Path
import numpy as np
from PySide6.QtCore import Qt, QTimer, QRectF, QPointF
from PySide6.QtGui import QColor, QPainter, QImage, QLinearGradient, QFont, QIcon
from PySide6.QtWidgets import (QApplication,QWidget,QVBoxLayout,QHBoxLayout,QLabel,QPushButton,QColorDialog,QCheckBox,QMessageBox)
from dsp import Analyzer

ROOT=Path(os.environ.get('LOCALAPPDATA', str(Path.home()))) / 'GLITCHD' / 'data'
ROOT.mkdir(parents=True, exist_ok=True)
logging.basicConfig(filename=ROOT/'glitchd.log',level=logging.INFO,format='%(asctime)s %(levelname)s %(message)s',encoding='utf-8')
def log_exception(kind, value, tb):
    logging.error('Unhandled exception', exc_info=(kind,value,tb))
sys.excepthook=log_exception
DEFAULT=['#E88E6B','#177194']
MAX_GLITCHES = 32
MAX_RAIN = 32
GLITCH_ATTACK = .14
# Retain the original geometry and long tails at ordinary tempos.
# Shorten tails in very dense music to leave headroom for new notes.
GLITCH_TARGET_ACTIVE = 24
GLITCH_MIN_LIFE = .85
GLITCH_MAX_LIFE = 5.0
RAIN_ALPHABET = '01ABCDEF789|:+'
RAIN_TAILS = {n: tuple((1-j/n)**1.5 for j in range(n)) for n in range(5,13)}


def note_geometry(pitch, amp, serial):
    x = .12+(.6180339*serial) % .76
    y = .86-.72*pitch+((serial%5)-2)*.009
    width = .055+.16*amp
    height = .007+.018*amp
    parts = tuple((x-width/2+(j-2)*width*.12,
                   j-2, width*(.62+((j*7+serial)%5)*.09),
                   (1 if (j+serial)%2 else -1)*(18+70*amp))
                  for j in range(3+serial%3))
    return y,height,parts


def note_level(note, now):
    age=now-note[0]; life=note[4]
    return note[2]*(smooth(age/GLITCH_ATTACK) if age<GLITCH_ATTACK
                    else smooth((life-age)/(life-GLITCH_ATTACK)))
CONFIG=ROOT/'settings.json'

def load():
    try:
        s=json.loads(CONFIG.read_text()); colors=s['colors']
        if len(colors)==2 and all(QColor(c).isValid() for c in colors): return colors,bool(s.get('capture',False))
    except Exception: pass
    return DEFAULT.copy(),False

def tint(color,alpha):
    c=QColor(color); c.setAlphaF(max(0.,min(1.,alpha))); return c

def smooth(x):
    x=max(0.,min(1.,x)); return x*x*(3-2*x)

class Audio:
    def __init__(self):
        self.events=queue.Queue(maxsize=256); self.level=(0.,0.,0.); self.error=''; self.device=''; self.stop=threading.Event()
        threading.Thread(target=self.run,daemon=True).start()
    def run(self):
        p=None; stream=None
        try:
            import pyaudiowpatch as pa
            p=pa.PyAudio(); dev=p.get_default_wasapi_loopback(); self.device=dev['name']; rate=int(dev['defaultSampleRate']); channels=int(dev['maxInputChannels']); a=Analyzer(rate)
            rawq=queue.Queue(maxsize=32)
            def callback(data,count,info,status):
                if self.stop.is_set(): return (None,pa.paComplete)
                try: rawq.put_nowait(data)
                except queue.Full: pass
                return (None,pa.paContinue)
            stream=p.open(format=pa.paFloat32,channels=channels,rate=rate,input=True,input_device_index=dev['index'],frames_per_buffer=a.hop,stream_callback=callback)
            pending=np.empty(0,dtype=np.float32)
            while not self.stop.is_set():
                try: data=rawq.get(timeout=.15)
                except queue.Empty: continue
                samples=np.frombuffer(data,dtype=np.float32).reshape(-1,channels).mean(axis=1)
                pending=np.concatenate((pending,samples))
                while len(pending)>=a.hop:
                    (f,k),ev=a.feed(pending[:a.hop]); pending=pending[a.hop:]; now=time.monotonic(); self.level=(f,k,now)
                    for e in ev:
                        try: self.events.put_nowait((now,e))
                        except queue.Full: pass
        except Exception as e:
            self.error=str(e); logging.exception('WASAPI')
        finally:
            if stream is not None:
                try: stream.stop_stream(); stream.close()
                except Exception: pass
            if p is not None: p.terminate()

class Capture:
    def __init__(self):
        self.stop=threading.Event(); self.frame=None; self.error=''
        threading.Thread(target=self.run,daemon=True).start()
    def run(self):
        cam=None
        try:
            import dxcam
            # Preview: first DXGI output; verify its size before using it.
            cam=dxcam.create(output_idx=0,output_color='RGB')
            cam.start(target_fps=30,video_mode=True)
            while not self.stop.is_set():
                arr=cam.get_latest_frame()
                if arr is not None:
                    arr=np.ascontiguousarray(arr); h,w=arr.shape[:2]
                    self.frame=(time.monotonic(),QImage(arr.data,w,h,arr.strides[0],QImage.Format.Format_RGB888).copy())
        except Exception as e:
            self.error=str(e); logging.exception('DXGI')
        finally:
            if cam is not None:
                try: cam.stop(); cam.release()
                except Exception: pass

class Overlay(QWidget):
    def __init__(self, audio, colors):
        super().__init__(None,Qt.WindowType.FramelessWindowHint|Qt.WindowType.WindowStaysOnTopHint|Qt.WindowType.Tool|Qt.WindowType.WindowTransparentForInput|Qt.WindowType.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground); self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating); self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.screen=QApplication.primaryScreen(); self.setGeometry(self.screen.geometry()); self.audio=audio; self.colors=colors.copy(); self.notes=[]; self.rain=[]; self.serial=0; self.rserial=0; self.capture=None; self.capture_error=''; self.f=0.; self.k=0.
        self.note_times=deque(); self.rain_times=deque()
        self.last_note_time=None; self.note_interval=.30
        self.geometry_cache={}
        self.rain_cache={}
        self.was_visible=False
        self.palette_key=None; self.palette=None
        self.timer=QTimer(self); self.timer.timeout.connect(self.tick); self.timer.start(16)
    def start_capture(self):
        # Exclude our own overlay before starting screen capture, to limit recursion.
        if sys.getwindowsversion().build<19041: self.capture_error='Windows 10 2004+ required'; return
        if len(QApplication.screens())!=1: self.capture_error='Image displacement preview requires one monitor'; return
        u=ctypes.WinDLL('user32',use_last_error=True); fn=u.SetWindowDisplayAffinity; fn.argtypes=[ctypes.c_void_p,ctypes.c_uint]; fn.restype=ctypes.c_int
        if not fn(int(self.winId()),0x11): self.capture_error=f'Capture exclusion failed ({ctypes.get_last_error()})'; return
        self.capture=Capture()
    def stop_capture(self):
        if self.capture: self.capture.stop.set(); self.capture=None
    def shutdown(self):
        self.timer.stop(); self.stop_capture(); self.hide(); self.deleteLater()
    def tick(self):
        now=time.monotonic(); f,k,stamp=self.audio.level
        if now-stamp>.15: f=k=0.
        self.f+=(f-self.f)*.15; self.k+=(k-self.k)*.24
        self.notes=[n for n in self.notes if now-n[0]<n[4]]
        self.rain=[r for r in self.rain if now-r[0]<2.0*(1+(5+int(r[2]*7))*18/max(self.height(),1))]
        for times in (self.note_times,self.rain_times):
            while times and now-times[0]>1.0: times.popleft()
        while True:
            try: t,e=self.audio.events.get_nowait()
            except queue.Empty: break
            if now-t>.3: continue
            if e[0]=='note':
                _,hz,strength,amp=e
                pitch=max(0,min(1,math.log(max(180,hz)/180)/math.log(3500/180)))
                self.serial+=1; self.note_times.append(t)
                if self.last_note_time is not None:
                    gap=t-self.last_note_time
                    if gap>1.0: self.note_interval=.30
                    else:
                        gap=max(.035,min(.60,gap))
                        weight=.40 if gap<self.note_interval else .20
                        self.note_interval+=(gap-self.note_interval)*weight
                self.last_note_time=t
                duration=max(GLITCH_MIN_LIFE,min(4.4+.6*strength,GLITCH_MAX_LIFE,GLITCH_TARGET_ACTIVE*self.note_interval))
                if len(self.notes)>=MAX_GLITCHES:
                    # Do not discard notes still in their attack phase when
                    # a fading fragment can be replaced instead.
                    fading=[i for i,n in enumerate(self.notes) if now-n[0]>=GLITCH_ATTACK]
                    candidates=fading or range(len(self.notes))
                    j=min(candidates,key=lambda i:(note_level(self.notes[i],now),self.notes[i][0]))
                    self.notes.pop(j)
                self.notes.append((t,pitch,strength,self.serial,duration))
                self.geometry_cache[self.serial]=note_geometry(pitch,strength,self.serial)
            elif e[0]=='rain':
                self.rain_times.append(t)
                if len(self.rain)>=MAX_RAIN: continue
                self.rserial+=1; self.rain.append((t,(.5+self.rserial*.61803398875)%1,e[1],self.rserial))
                count=5+int(e[1]*7)
                self.rain_cache[self.rserial]=tuple(RAIN_ALPHABET[(self.rserial*3+j*5)%len(RAIN_ALPHABET)] for j in range(count))
        # Bound cache sizes even when old effects are replaced before expiry.
        self.geometry_cache={n[3]:self.geometry_cache[n[3]] for n in self.notes}
        self.rain_cache={r[3]:self.rain_cache[r[3]] for r in self.rain}
        # Clear the last visible frame once, then stop repainting in silence.
        visible=bool(self.notes or self.rain or max(self.f,self.k)>.001)
        if visible or self.was_visible: self.update()
        self.was_visible=visible
    def paintEvent(self,event):
        p=QPainter(self); p.setCompositionMode(QPainter.CompositionMode.CompositionMode_Source); p.fillRect(self.rect(),Qt.GlobalColor.transparent); p.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceOver)
        w,h=self.width(),self.height(); now=time.monotonic()
        if self.palette_key!=tuple(self.colors):
            self.palette_key=tuple(self.colors); self.palette=tuple(map(QColor,self.colors))
        a,b=self.palette
        bounds=QRectF(0,0,w,h)
        frame=None
        if self.capture and self.capture.frame:
            ts,img=self.capture.frame
            if now-ts<.25 and abs(img.width()/img.height()-w/max(h,1))<.025: frame=img
        # Horizontal fragments tied to melodic frequency; optional real screen displacement.
        sx=frame.width()/max(w,1) if frame is not None else 0.
        sy=frame.height()/max(h,1) if frame is not None else 0.
        for note in self.notes:
            start,pitch,amp,serial,duration=note
            level=note_level(note,now)
            if level<.015: continue
            y,height,parts=self.geometry_cache[serial]
            y*=h; height*=h*(.5+.5*level)
            color=a if serial%2 else b
            fill=tint(color,level*(.10 if frame is not None else .27))
            line=tint(color,level*.46)
            opacity=min(1.,level*1.8)
            for xx,j,ww,shift in parts:
                rect=QRectF(xx*w,y+j*height*.7,ww*w,height*.55).intersected(bounds)
                if rect.isEmpty(): continue
                if frame is not None:
                    src=QRectF(max(0,min(w-rect.width(),rect.x()+shift*level))*sx,rect.y()*sy,rect.width()*sx,rect.height()*sy)
                    p.setOpacity(opacity); p.drawImage(rect,frame,src); p.setOpacity(1.)
                p.fillRect(rect,fill)
                p.fillRect(QRectF(rect.x(),rect.y(),rect.width()*.5,1.5),line)
        # Smooth bass gradient after image displacement.
        depth=24+75*self.f+110*self.k; alpha=min(.45,.24*self.f+.435*self.k)
        if alpha>.0001:
            for x1,y1,x2,y2,rect,c in [(0,0,depth,0,QRectF(0,0,depth,h),a),(w,0,w-depth,0,QRectF(w-depth,0,depth,h),a),(0,0,0,depth,QRectF(0,0,w,depth),b),(0,h,0,h-depth,QRectF(0,h-depth,w,depth),b)]:
                g=QLinearGradient(x1,y1,x2,y2); g.setColorAt(0,tint(c,alpha)); g.setColorAt(1,tint(c,0)); p.fillRect(rect,g)
        p.setFont(QFont('Consolas',11))
        for t,pos,amp,serial in self.rain:
            age=now-t; head=age*h/2.; col=a if serial%2 else b
            chars=self.rain_cache[serial]; count=len(chars)
            opacity=.60*amp*min(1,.3+age/.075)
            x=pos*w
            for j,weight in enumerate(RAIN_TAILS[count]):
                yy=head-j*18
                if 0<=yy<=h+18:
                    p.setPen(tint(col,opacity*weight)); p.drawText(QPointF(x,yy),chars[j])
        p.end()

class Panel(QWidget):
    def __init__(self):
        super().__init__(); self.setWindowTitle('GLITCHD Desktop 1.2 Preview'); self.resize(490,300); self.colors,enabled=load(); self.audio=None; self.overlay=None
        self.setStyleSheet('QWidget{background:#171312;color:#ead6c2;font-size:14px} QPushButton{background:#302620;border:1px solid #594036;border-radius:6px;padding:12px} QPushButton:hover{background:#49352c} QLabel#title{font-size:30px;font-weight:bold;color:#e88e6b}')
        layout=QVBoxLayout(self); layout.setContentsMargins(22,20,22,20); title=QLabel('GLITCHD'); title.setObjectName('title'); layout.addWidget(title); layout.addWidget(QLabel('WINDOWS / AUDIO REACTIVE DESKTOP'))
        row=QHBoxLayout(); self.picks=[]
        for i in range(2):
            btn=QPushButton(); btn.clicked.connect(lambda checked=False,i=i:self.pick(i)); row.addWidget(btn); self.picks.append(btn)
        layout.addLayout(row); self.capture_box=QCheckBox('Experimental desktop image displacement (single monitor, SDR)'); self.capture_box.setChecked(enabled); self.capture_box.toggled.connect(self.capture_changed); layout.addWidget(self.capture_box)
        self.label=QLabel('Stopped. Choose colors and press Start.'); self.label.setWordWrap(True); layout.addWidget(self.label); row=QHBoxLayout()
        for name,fn in [('START',self.start),('STOP',self.stop),('RESET COLORS',self.reset)]:
            btn=QPushButton(name); btn.clicked.connect(fn); row.addWidget(btn)
        layout.addLayout(row); layout.addStretch(); self.update_colors(); self.status_timer=QTimer(self); self.status_timer.timeout.connect(self.status); self.status_timer.start(500)
    def save(self):
        temp=CONFIG.with_suffix('.tmp'); temp.write_text(json.dumps({'colors':self.colors,'capture':self.capture_box.isChecked()},indent=2)); temp.replace(CONFIG)
    def update_colors(self):
        for i,btn in enumerate(self.picks):
            c=QColor(self.colors[i]); text='#111111' if c.lightness()>145 else '#ffffff'; btn.setText(('PRIMARY' if i==0 else 'SECONDARY')+'\n'+c.name().upper()); btn.setStyleSheet(f'background:{c.name()};color:{text};font-weight:bold;min-height:44px')
        if self.overlay: self.overlay.colors=self.colors.copy()
    def pick(self,i):
        c=QColorDialog.getColor(QColor(self.colors[i]),self,'Choose color')
        if c.isValid(): self.colors[i]=c.name(); self.update_colors(); self.save()
    def reset(self): self.colors=DEFAULT.copy(); self.update_colors(); self.save()
    def capture_changed(self,enabled):
        self.save()
        if self.overlay:
            if enabled and not self.overlay.capture: self.overlay.start_capture()
            elif not enabled: self.overlay.stop_capture(); self.overlay.capture_error=''
    def start(self):
        if self.overlay: return
        self.audio=Audio(); self.overlay=Overlay(self.audio,self.colors); self.overlay.show()
        if self.capture_box.isChecked(): self.overlay.start_capture()
    def stop(self):
        if self.overlay: self.overlay.shutdown(); self.overlay=None
        if self.audio: self.audio.stop.set(); self.audio=None
        self.label.setText('Stopped.')
    def status(self):
        if not self.overlay: return
        if self.audio.error: self.label.setText('Audio error: '+self.audio.error); return
        cap=self.overlay.capture
        detail=self.overlay.capture_error or (cap.error if cap else '')
        mode='Desktop capture' if cap and not detail else 'Overlay only'
        self.label.setText(f'{mode} | {len(self.overlay.notes)}/{MAX_GLITCHES} glitches | {len(self.overlay.rain)}/{MAX_RAIN} rain\nNotes/s: {len(self.overlay.note_times)} | Percussion/s: {len(self.overlay.rain_times)}\n'+(detail or self.audio.device or 'Opening audio...'))
    def closeEvent(self,event): self.stop(); event.accept()

def smoke_test(report):
    # Validate imports, bundled Qt platform plugin and rendering; no audio or capture.
    try:
        import pyaudiowpatch
        import importlib.util
        assert importlib.util.find_spec("dxcam") is not None, "Missing DXGI package"
        os.environ['QT_QPA_PLATFORM']='offscreen'
        app=QApplication(['GLITCHD-smoke'])
        panel=Panel()
        panel.show()
        app.processEvents()
        assert not panel.grab().isNull()
        analyzer=Analyzer(48000)
        for _ in range(20):
            levels, events=analyzer.feed(np.zeros(analyzer.hop))
            assert not events and max(levels)==0
        # Exercise 32 notes plus rain through the actual Qt paint path.
        from types import SimpleNamespace
        fake=SimpleNamespace(events=queue.Queue(),level=(.4,.2,time.monotonic()))
        overlay=Overlay(fake,DEFAULT)
        overlay.timer.stop()
        t=time.monotonic()-.2
        for i in range(MAX_GLITCHES):
            fake.events.put((t,('note',180*2**(i/8),.7,.01)))
        for i in range(MAX_RAIN):
            fake.events.put((t,('rain',.8)))
        overlay.tick()
        assert len(overlay.notes)==MAX_GLITCHES and len(overlay.rain)==MAX_RAIN
        assert not overlay.grab().isNull()
        overlay.shutdown()
        panel.close()
        Path(report).write_text('OK',encoding='utf-8')
        return 0
    except Exception:
        Path(report).write_text(traceback.format_exc(),encoding='utf-8')
        return 1

if __name__=='__main__':
    if len(sys.argv)==3 and sys.argv[1]=='--smoke-test':
        sys.exit(smoke_test(sys.argv[2]))
    if sys.platform!='win32': raise SystemExit('Windows only')
    app=QApplication(sys.argv); app.setApplicationName('GLITCHD'); app.setWindowIcon(QIcon(str(Path(__file__).resolve().parent / 'glitchd.ico'))); panel=Panel(); panel.show(); sys.exit(app.exec())
