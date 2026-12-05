"""Local-only audio analysis. Independent bass, tonal onsets, noisy onsets."""
import math
import numpy as np

class Analyzer:
    def __init__(self, rate):
        self.rate = rate
        self.hop = max(1, round(rate*.01))
        self.n = round(rate*.05)
        self.bn = round(rate*.12)
        self.buf = np.zeros(self.bn)
        self.win = np.hanning(self.n)
        self.bwin = np.hanning(self.bn)
        self.fft = 1 << (self.n-1).bit_length()
        self.bfft = 1 << (self.bn-1).bit_length()
        self.f = np.fft.rfftfreq(self.fft, 1/rate)
        self.bf = np.fft.rfftfreq(self.bfft, 1/rate)
        self.band = (self.f>=180)&(self.f<=3500)
        self.hf = (self.f>=4000)&(self.f<=min(15000,rate*.45))
        self.bw = np.clip((self.bf-18)/10,0,1)*np.clip((85-self.bf)/15,0,1)
        self.hist=[]; self.noise_hist=[]; self.mprev=None; self.rprev=None
        self.mbefore=0.; self.rbefore=0.; self.last_m=-1.; self.last_r=-1.
        self.time=0.; self.flow=0.; self.punch=0.; self.floor=0.; self.fast=0.
        self.rn = round(rate*.020)
        self.rfft = 1 << (self.rn-1).bit_length()
        self.rwin = np.hanning(self.rn)
        self.rf = np.fft.rfftfreq(self.rfft, 1/rate)
        self.rbands = [(self.rf>=lo)&(self.rf<min(hi,rate*.47))
                       for lo,hi in [(180,850),(850,2400),(2400,6000),(6000,12000),(12000,18000)]]
        self.rbases = [[] for _ in self.rbands]
        self.rnoise = []
        self.rprev = None
        self.rbefore = 0.
        self.note_memory = {}
        self.note_rate = 0.
        self.bnorm = 2/(self.bfft*np.sum(self.bwin**2))
        self.mnorm = math.sqrt(2/(self.fft*np.sum(self.win**2)))
        self.rnorm = math.sqrt(2/(self.rfft*np.sum(self.rwin**2)))
        self.mbins = np.flatnonzero(self.band)
        self.mfreqs = self.f[self.band]
        self.rupper = self.rf>=2400
    def smooth(self, x, target, attack, release):
        return x+(target-x)*(1-math.exp(-self.hop/self.rate/(attack if target>x else release)))
    def feed(self, pcm):
        self.time += self.hop/self.rate
        self.buf[:-self.hop]=self.buf[self.hop:]; self.buf[-self.hop:]=pcm
        bp=abs(np.fft.rfft(self.buf*self.bwin,n=self.bfft))**2
        norm=self.bnorm
        low=math.sqrt(float(np.sum(bp*self.bw))*norm)
        total=math.sqrt(float(np.sum(bp[1:]))*norm)
        gate=np.clip((low/max(total,1e-8)-.13)/.24,0,1)
        a=max(0.,low-.0018); target=float(gate)*a/(a+.017)
        self.flow=self.smooth(self.flow,target,.14,.42)
        self.fast=self.smooth(self.fast,target,.025,.10)
        self.floor=self.smooth(self.floor,self.fast,.30,.15)
        self.punch=self.smooth(self.punch,min(1,max(0,self.fast-self.floor-.025)*2.8),.075,.30)
        m=abs(np.fft.rfft(self.buf[-self.n:]*self.win,n=self.fft))*self.mnorm
        broad=float(np.linalg.norm(m)); events=[]
        local=np.median(np.lib.stride_tricks.sliding_window_view(np.pad(m,8,mode='edge'),17),axis=-1)
        tonal=np.maximum(m-2*local,0)[self.band]
        self.hist.append(tonal); self.hist=self.hist[-5:]
        if len(self.hist)==5:
            cur=np.minimum(self.hist[-1],self.hist[-2]); ref=np.maximum(self.hist[0],self.hist[1]); ref=np.maximum.reduce([ref,np.r_[ref[0],ref[:-1]],np.r_[ref[1:],ref[-1]]])
            rise=np.maximum(cur-ref*1.08,0); relative=rise/np.maximum(cur,.00055)
            peaks=(cur>=np.r_[cur[0],cur[:-1]])&(cur>np.r_[cur[1:],cur[-1]])
            weights=np.where(peaks&(cur>max(.00065,broad*.012))&(relative>.18),rise*np.sqrt(relative),0)
            k=int(np.argmax(weights)); score=float(weights[k]); hz=float(self.mfreqs[k]); amp=float(cur[k]); harmonic=float(np.linalg.norm(cur))/max(float(np.linalg.norm(m[self.band])),1e-8)
            # Reject isolated spectral spikes in broadband noise: a tonal peak
            # must be locally prominent in both consecutive raw frames.
            kfull=int(self.mbins[k])
            prominence=float(m[kfull])/max(float(local[kfull]),1e-8)
            ok=harmonic>.38 and prominence>3.0 and broad>.003 and score>max(.00065,broad*.009)
            strength=.35+.65*(.72*amp/(amp+.006)+.28*min(1,score/max(broad*.18,.002)))
            if self.mprev:
                ps,good,ph,pamp,pa,ts=self.mprev
                if good and ps>=self.mbefore and ps>score and ts-self.last_m>=.035:
                    # Similar harmonic peaks within a few bins often describe
                    # the same onset, not separate notes. Allow genuine repeats.
                    bucket=round(24*math.log2(max(180.,ph)/180.))
                    recent=[self.note_memory.get(b,(-10.,0.)) for b in range(bucket-1,bucket+2)]
                    old_ts,old_amp=max(recent,key=lambda item:item[0])
                    if ts-old_ts>=.085 or pa>old_amp*1.35:
                        events.append(('note',ph,pamp,pa)); self.last_m=ts
                        self.note_memory[bucket]=(ts,pa)
                self.mbefore=ps
            self.mprev=(score,ok,hz,strength,amp,self.time)
        # Short-window diffuse transients; independent of the tonal FFT and bass.
        rm=abs(np.fft.rfft(self.buf[-self.rn:]*self.rwin,n=self.rfft))*self.rnorm
        # Median across frequency removes narrow musical lines but retains
        # the broadband noise of hats, snares and cymbals.
        noise=np.median(np.lib.stride_tricks.sliding_window_view(np.pad(rm,4,mode='edge'),9),axis=-1)
        self.rnoise.append(noise); self.rnoise=self.rnoise[-3:]
        if len(self.rnoise)==3:
            ref=self.rnoise[0]
            # Suppress small pitch shifts between adjacent FFT bins.
            ref=np.maximum.reduce([ref,np.r_[ref[0],ref[:-1]],np.r_[ref[1:],ref[-1]]])
            diff=np.maximum(noise-ref,0.)
            scores=[]; strengths=[]
            for i,mask in enumerate(self.rbands):
                d=diff[mask]; x=noise[mask]; y=ref[mask]
                if len(d)<3:
                    scores.append(0.); strengths.append(0.); continue
                flux=float(np.linalg.norm(d)); energy=float(np.linalg.norm(x)); old=float(np.linalg.norm(y))
                spread=float(d.sum()**2)/max(len(d)*np.dot(d,d),1e-12)
                base=self.rbases[i]
                med=float(np.median(base)) if len(base)>=12 else 0.
                mad=float(np.median(np.abs(np.asarray(base)-med))) if len(base)>=12 else 0.
                # Absolute floor plus a band-local adaptive noise floor.
                # Loud bass/melody must not raise the percussion threshold.
                threshold=max(.00045,med*2.35,med+4.5*mad)
                base.append(flux)
                if len(base)>90: del base[0]
                growth=(energy-old)/max(energy,old,1e-8)
                good=flux>threshold and spread>.19 and growth>.16
                scores.append(flux/threshold if good else 0.)
                strengths.append(flux if good else 0.)
            # Hi-hats and cymbals can live in one high band; snares have
            # diffuse attacks spanning the mid and upper-mid frequencies.
            high=max(scores[3:]) if scores[2]>0 or min(scores[3:])>0 else 0.
            snare=min(scores[1],scores[2],scores[3])
            score=max(high,snare)
            if float(np.linalg.norm(noise[self.rupper])) < max(.00065, float(np.linalg.norm(rm))*0.013): score=0.
            impact=max(strengths[2:])
            if snare>high: impact=max(strengths)
            strength=.38+.62*impact/(impact+.006)
            if self.rprev:
                ps,amp,ts=self.rprev
                if ps>=1. and ps>=self.rbefore and ps>score and ts-self.last_r>=.025:
                    events.append(('rain',amp)); self.last_r=ts
                self.rbefore=ps
            self.rprev=(score,strength,self.time)
        return (self.flow,self.punch),events
"""Local-only audio analysis. Independent bass, tonal onsets, noisy onsets."""
import math
import numpy as np

class Analyzer:
    def __init__(self, rate):
        self.rate = rate
        self.hop = max(1, round(rate*.01))
        self.n = round(rate*.05)
        self.bn = round(rate*.12)
        self.buf = np.zeros(self.bn)
        self.win = np.hanning(self.n)
        self.bwin = np.hanning(self.bn)
        self.fft = 1 << (self.n-1).bit_length()
        self.bfft = 1 << (self.bn-1).bit_length()
        self.f = np.fft.rfftfreq(self.fft, 1/rate)
        self.bf = np.fft.rfftfreq(self.bfft, 1/rate)
        self.band = (self.f>=180)&(self.f<=3500)
        self.hf = (self.f>=4000)&(self.f<=min(15000,rate*.45))
        self.bw = np.clip((self.bf-18)/10,0,1)*np.clip((85-self.bf)/15,0,1)
        self.hist=[]; self.noise_hist=[]; self.mprev=None; self.rprev=None
        self.mbefore=0.; self.rbefore=0.; self.last_m=-1.; self.last_r=-1.
        self.time=0.; self.flow=0.; self.punch=0.; self.floor=0.; self.fast=0.
        self.rn = round(rate*.020)
        self.rfft = 1 << (self.rn-1).bit_length()
        self.rwin = np.hanning(self.rn)
        self.rf = np.fft.rfftfreq(self.rfft, 1/rate)
        self.rbands = [(self.rf>=lo)&(self.rf<min(hi,rate*.47))
                       for lo,hi in [(180,850),(850,2400),(2400,6000),(6000,12000),(12000,18000)]]
        self.rbases = [[] for _ in self.rbands]
        self.rnoise = []
        self.rprev = None
        self.rbefore = 0.
        self.note_memory = {}
        self.note_rate = 0.
        self.bnorm = 2/(self.bfft*np.sum(self.bwin**2))
        self.mnorm = math.sqrt(2/(self.fft*np.sum(self.win**2)))
        self.rnorm = math.sqrt(2/(self.rfft*np.sum(self.rwin**2)))
        self.mbins = np.flatnonzero(self.band)
        self.mfreqs = self.f[self.band]
        self.rupper = self.rf>=2400
    def smooth(self, x, target, attack, release):
        return x+(target-x)*(1-math.exp(-self.hop/self.rate/(attack if target>x else release)))
    def feed(self, pcm):
        self.time += self.hop/self.rate
        self.buf[:-self.hop]=self.buf[self.hop:]; self.buf[-self.hop:]=pcm
        bp=abs(np.fft.rfft(self.buf*self.bwin,n=self.bfft))**2
        norm=self.bnorm
        low=math.sqrt(float(np.sum(bp*self.bw))*norm)
        total=math.sqrt(float(np.sum(bp[1:]))*norm)
        gate=np.clip((low/max(total,1e-8)-.13)/.24,0,1)
        a=max(0.,low-.0018); target=float(gate)*a/(a+.017)
        self.flow=self.smooth(self.flow,target,.14,.42)
        self.fast=self.smooth(self.fast,target,.025,.10)
        self.floor=self.smooth(self.floor,self.fast,.30,.15)
        self.punch=self.smooth(self.punch,min(1,max(0,self.fast-self.floor-.025)*2.8),.075,.30)
        m=abs(np.fft.rfft(self.buf[-self.n:]*self.win,n=self.fft))*self.mnorm
        broad=float(np.linalg.norm(m)); events=[]
        local=np.median(np.lib.stride_tricks.sliding_window_view(np.pad(m,8,mode='edge'),17),axis=-1)
        tonal=np.maximum(m-2*local,0)[self.band]
        self.hist.append(tonal); self.hist=self.hist[-5:]
        if len(self.hist)==5:
            cur=np.minimum(self.hist[-1],self.hist[-2]); ref=np.maximum(self.hist[0],self.hist[1]); ref=np.maximum.reduce([ref,np.r_[ref[0],ref[:-1]],np.r_[ref[1:],ref[-1]]])
            rise=np.maximum(cur-ref*1.08,0); relative=rise/np.maximum(cur,.00055)
            peaks=(cur>=np.r_[cur[0],cur[:-1]])&(cur>np.r_[cur[1:],cur[-1]])
            weights=np.where(peaks&(cur>max(.00065,broad*.012))&(relative>.18),rise*np.sqrt(relative),0)
            k=int(np.argmax(weights)); score=float(weights[k]); hz=float(self.mfreqs[k]); amp=float(cur[k]); harmonic=float(np.linalg.norm(cur))/max(float(np.linalg.norm(m[self.band])),1e-8)
            # Reject isolated spectral spikes in broadband noise: a tonal peak
            # must be locally prominent in both consecutive raw frames.
            kfull=int(self.mbins[k])
            prominence=float(m[kfull])/max(float(local[kfull]),1e-8)
            ok=harmonic>.38 and prominence>3.0 and broad>.003 and score>max(.00065,broad*.009)
            strength=.35+.65*(.72*amp/(amp+.006)+.28*min(1,score/max(broad*.18,.002)))
            if self.mprev:
                ps,good,ph,pamp,pa,ts=self.mprev
                if good and ps>=self.mbefore and ps>score and ts-self.last_m>=.035:
                    # Similar harmonic peaks within a few bins often describe
                    # the same onset, not separate notes. Allow genuine repeats.
                    bucket=round(24*math.log2(max(180.,ph)/180.))
                    recent=[self.note_memory.get(b,(-10.,0.)) for b in range(bucket-1,bucket+2)]
                    old_ts,old_amp=max(recent,key=lambda item:item[0])
                    if ts-old_ts>=.085 or pa>old_amp*1.35:
                        events.append(('note',ph,pamp,pa)); self.last_m=ts
                        self.note_memory[bucket]=(ts,pa)
                self.mbefore=ps
            self.mprev=(score,ok,hz,strength,amp,self.time)
        # Short-window diffuse transients; independent of the tonal FFT and bass.
        rm=abs(np.fft.rfft(self.buf[-self.rn:]*self.rwin,n=self.rfft))*self.rnorm
        # Median across frequency removes narrow musical lines but retains
        # the broadband noise of hats, snares and cymbals.
        noise=np.median(np.lib.stride_tricks.sliding_window_view(np.pad(rm,4,mode='edge'),9),axis=-1)
        self.rnoise.append(noise); self.rnoise=self.rnoise[-3:]
        if len(self.rnoise)==3:
            ref=self.rnoise[0]
            # Suppress small pitch shifts between adjacent FFT bins.
            ref=np.maximum.reduce([ref,np.r_[ref[0],ref[:-1]],np.r_[ref[1:],ref[-1]]])
            diff=np.maximum(noise-ref,0.)
            scores=[]; strengths=[]
            for i,mask in enumerate(self.rbands):
                d=diff[mask]; x=noise[mask]; y=ref[mask]
                if len(d)<3:
                    scores.append(0.); strengths.append(0.); continue
                flux=float(np.linalg.norm(d)); energy=float(np.linalg.norm(x)); old=float(np.linalg.norm(y))
                spread=float(d.sum()**2)/max(len(d)*np.dot(d,d),1e-12)
                base=self.rbases[i]
                med=float(np.median(base)) if len(base)>=12 else 0.
                mad=float(np.median(np.abs(np.asarray(base)-med))) if len(base)>=12 else 0.
                # Absolute floor plus a band-local adaptive noise floor.
                # Loud bass/melody must not raise the percussion threshold.
                threshold=max(.00045,med*2.35,med+4.5*mad)
                base.append(flux)
                if len(base)>90: del base[0]
                growth=(energy-old)/max(energy,old,1e-8)
                good=flux>threshold and spread>.19 and growth>.16
                scores.append(flux/threshold if good else 0.)
                strengths.append(flux if good else 0.)
            # Hi-hats and cymbals can live in one high band; snares have
            # diffuse attacks spanning the mid and upper-mid frequencies.
            high=max(scores[3:]) if scores[2]>0 or min(scores[3:])>0 else 0.
            snare=min(scores[1],scores[2],scores[3])
            score=max(high,snare)
            if float(np.linalg.norm(noise[self.rupper])) < max(.00065, float(np.linalg.norm(rm))*0.013): score=0.
            impact=max(strengths[2:])
            if snare>high: impact=max(strengths)
            strength=.38+.62*impact/(impact+.006)
            if self.rprev:
                ps,amp,ts=self.rprev
                if ps>=1. and ps>=self.rbefore and ps>score and ts-self.last_r>=.025:
                    events.append(('rain',amp)); self.last_r=ts
                self.rbefore=ps
            self.rprev=(score,strength,self.time)
        return (self.flow,self.punch),events
