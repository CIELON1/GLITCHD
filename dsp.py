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
        self.noise_base=.001
    def smooth(self, x, target, attack, release):
        return x+(target-x)*(1-math.exp(-self.hop/self.rate/(attack if target>x else release)))
    def feed(self, pcm):
        self.time += self.hop/self.rate
        self.buf[:-self.hop]=self.buf[self.hop:]; self.buf[-self.hop:]=pcm
        bp=abs(np.fft.rfft(self.buf*self.bwin,n=self.bfft))**2
        norm=2/(self.bfft*np.sum(self.bwin**2))
        low=math.sqrt(float(np.sum(bp*self.bw))*norm)
        total=math.sqrt(float(np.sum(bp[1:]))*norm)
        gate=np.clip((low/max(total,1e-8)-.13)/.24,0,1)
        a=max(0.,low-.0018); target=float(gate)*a/(a+.017)
        self.flow=self.smooth(self.flow,target,.14,.42)
        self.fast=self.smooth(self.fast,target,.025,.10)
        self.floor=self.smooth(self.floor,self.fast,.30,.15)
        self.punch=self.smooth(self.punch,min(1,max(0,self.fast-self.floor-.025)*2.8),.075,.30)
        m=abs(np.fft.rfft(self.buf[-self.n:]*self.win,n=self.fft))*math.sqrt(2/(self.fft*np.sum(self.win**2)))
        broad=float(np.linalg.norm(m)); events=[]
        local=np.median(np.lib.stride_tricks.sliding_window_view(np.pad(m,8,mode='edge'),17),axis=-1)
        tonal=np.maximum(m-2*local,0)[self.band]
        self.hist.append(tonal); self.hist=self.hist[-5:]
        if len(self.hist)==5:
            cur=np.minimum(self.hist[-1],self.hist[-2]); ref=np.maximum(self.hist[0],self.hist[1]); ref=np.maximum.reduce([ref,np.r_[ref[0],ref[:-1]],np.r_[ref[1:],ref[-1]]])
            rise=np.maximum(cur-ref*1.08,0); relative=rise/np.maximum(cur,.00055)
            peaks=(cur>=np.r_[cur[0],cur[:-1]])&(cur>np.r_[cur[1:],cur[-1]])
            weights=np.where(peaks&(cur>max(.00065,broad*.012))&(relative>.18),rise*np.sqrt(relative),0)
            k=int(np.argmax(weights)); score=float(weights[k]); hz=float(self.f[self.band][k]); amp=float(cur[k]); harmonic=float(np.linalg.norm(cur))/max(float(np.linalg.norm(m[self.band])),1e-8)
            ok=harmonic>.32 and broad>.003 and score>max(.00055,broad*.008)
            strength=.35+.65*(.72*amp/(amp+.006)+.28*min(1,score/max(broad*.18,.002)))
            if self.mprev:
                ps,good,ph,pamp,pa,ts=self.mprev
                if good and ps>=self.mbefore and ps>score and ts-self.last_m>=.035:
                    events.append(('note',ph,pamp,pa)); self.last_m=ts
                self.mbefore=ps
            self.mprev=(score,ok,hz,strength,amp,self.time)
        # Broadband high frequency transients, not an instrument classifier.
        hi=m[self.hf]; self.noise_hist.append(hi); self.noise_hist=self.noise_hist[-4:]
        if len(self.noise_hist)==4 and hi.size:
            old=self.noise_hist[0]; diff=np.maximum(hi-old,0); flux=float(np.linalg.norm(diff)); energy=float(np.linalg.norm(hi)); old_e=float(np.linalg.norm(old)); spread=float(diff.sum()**2)/max(len(diff)*np.dot(diff,diff),1e-12)
            flat=float(np.exp(np.mean(np.log(hi**2+1e-14))))/max(float(np.mean(hi**2)),1e-14)
            threshold=max(.0014,broad*.015,self.noise_base*2.7)
            score=flux/threshold; self.noise_base=self.smooth(self.noise_base,flux,.45,.6)
            ok=score>1 and spread>.22 and flat>.07 and energy>old_e*1.025 and broad>.004
            strength=.30+.70*flux/(flux+.015)
            if self.rprev:
                ps,good,amp,ts=self.rprev
                if good and ps>=self.rbefore and ps>score and ts-self.last_r>=.025:
                    events.append(('rain',amp)); self.last_r=ts
                self.rbefore=ps
            self.rprev=(score,ok,strength,self.time)
        return (self.flow,self.punch),events
