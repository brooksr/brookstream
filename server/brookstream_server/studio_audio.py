"""Optional local Studio mixer. A speech provider supplies mono 24 kHz float samples."""
import re
import subprocess
import numpy as np

from .studio import StudioError


def sentences(turn):
    """Split a turn into sentences, keeping initials (T. S. Eliot) and pieces under four words with a
    neighbour: some voices garble a very short sentence spoken on its own."""
    out=[]
    for piece in (p for p in re.split(r'(?<=[.!?])\s+',turn) if p):
        if out and (len(out[-1].split())<4 or re.search(r'\b[A-Z]\.$',out[-1])):
            out[-1]+=' '+piece
        else:
            out.append(piece)
    if len(out)>1 and len(out[-1].split())<4:
        out[-2:]=[out[-2]+' '+out[-1]]
    return out


def render(provider,show,turns,path):
    rate=24000
    calm=show['profile'] in ('Sleep','Meditation')
    sleep=show['profile']=='Sleep'
    lines=[]
    for i,turn in turns:
        if i<0:
            lines.append((i,turn))
            continue
        for sentence in sentences(turn):
            words=sentence.split()
            for j in range(0,len(words),45):
                lines.append((i,' '.join(words[j:j+45])))
    if sum(i>=0 for i,_ in lines)>800:
        raise StudioError('Split this long script into shorter episodes.')
    voices=[provider.voices[show['voice']],provider.voices[show['second']]]
    process=subprocess.Popen(['ffmpeg','-v','error','-f','f32le','-ar','24000','-ac','1','-i','-',
        '-af','highpass=f=60,alimiter=limit=0.9:level=false','-b:a','96k','-y',str(path)],stdin=subprocess.PIPE)
    offset=0
    chapters=[]
    def emit(samples,fade=1.0):
        nonlocal offset
        if show['bed']!='Off':
            t=(offset+np.arange(len(samples)))/rate
            freq=(146.83,220,293.66) if show['bed']=='Dusk' else (110,164.81,246.94)
            bed=sum(np.sin(2*np.pi*f*t)*(.6+.4*np.sin(t*(.24+i*.07))) for i,f in enumerate(freq))
            samples=samples+bed*.004*fade*np.minimum(1,t/3)
        offset+=len(samples)
        process.stdin.write(np.asarray(samples,dtype='<f4').tobytes())
    try:
        emit(np.zeros(rate if calm else rate//4))
        for n,(i,line) in enumerate(lines):
            if i<0:
                chapters.append(dict(start=0 if not chapters and offset<3*rate else round(offset/rate),title=line))
                continue
            fraction=n/max(1,len(lines)-1)
            speed=round(.94-(.12 if sleep else .06)*fraction,2) if calm else 1.0
            audio=provider.speak(voices[i],line,speed)
            gain=.095/max(.04,float(np.sqrt(np.mean(audio**2))))
            emit(audio*min(2,gain)*(1-.2*fraction if sleep else 1))
            pause=(2.4+5*fraction if sleep else 1.6+1.8*fraction) if calm else .38
            emit(np.zeros(int(rate*pause)))
        if calm or show['bed']!='Off':
            for n in range(80):
                # Fade the bed over the final eight seconds.
                emit(np.zeros(rate//10),1-n/80)
    finally:
        process.stdin.close()
        code=process.wait()
    if code:
        raise StudioError('Audio export failed.')
    return round(offset/rate), chapters
