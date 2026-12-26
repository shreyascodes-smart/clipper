"""Dialogue-aware soundtrack for source-only cinematic edits."""
import subprocess
import wave

import numpy as np

BEAT = .625


def score(folder, dest, duration, beats, ffmpeg):
    rate = 24000
    track = np.zeros(round(rate*duration),np.float32)
    def add(offset, samples):
        pos = max(0,round(offset*rate))
        n = min(len(samples),len(track)-pos)
        if n>0:
            track[pos:pos+n] += samples[:n]
    # D minor, suspended fourth, open fifth. Keep the center speech band clear.
    for i,t in enumerate(np.arange(0,duration,BEAT)):
        f = (73.42,58.27,87.31,65.41)[(i//4)%4]
        x = np.arange(round(rate*1.7))/rate
        env = np.exp(-3*x)*(1-np.exp(-42*x))
        add(t,.028*env*(np.sin(2*np.pi*f*x)+.47*np.sin(2*np.pi*1.5*f*x)))
        if i%2==0:
            add(t,.018*env*np.sin(2*np.pi*f*4*x))
    for name,level,offset in [("air.mp3",.068,-.38),("impact.wav",.10,0)]:
        if not (folder/name).is_file():
            continue
        raw = subprocess.run([ffmpeg,"-v","error","-i",str(folder/name),"-t","1.6","-ar",str(rate),
                              "-ac","1","-f","f32le","-"],capture_output=True,timeout=10)
        audio = np.frombuffer(raw.stdout,dtype="<f4")
        if audio.size:
            peak = np.argmax(abs(audio)) if offset else 0
            audio = audio[max(0,peak-int(rate*.38)):]
            audio = audio*level/max(.001,float(np.max(abs(audio))))
            audio *= np.minimum(1,np.arange(len(audio))[::-1]/(rate*.18))
            for beat in beats:
                add(beat+offset,audio)
    track *= np.minimum(1,np.arange(len(track))[::-1]/rate)
    with wave.open(str(dest),"wb") as wav:
        wav.setparams((1,2,rate,0,"NONE",""))
        wav.writeframes((np.clip(track,-1,1)*32767).astype("<i2").tobytes())


def compose_graph(folder, tmp, dur, vf, ffmpeg):
    music = tmp/"score.wav"
    score(folder,music,dur,[BEAT*2],ffmpeg)
    filters = ["[0:a:0]asetpts=PTS-STARTPTS,asplit=2[voice][key]",
               "[1:a][key]sidechaincompress=threshold=0.045:ratio=3:attack=12:release=250[bed]",
               f"[voice][bed]amix=inputs=2:duration=first:normalize=0,alimiter=limit=0.95:level=false:latency=1,afade=out:st={max(0,dur-.005)}:d=0.005[mix]"]
    return ["-i",str(music),"-vf",vf,"-filter_complex",";".join(filters),"-map","0:v:0","-map","[mix]"]
