"""Optional local Studio mixer. A speech provider supplies mono 24 kHz float samples.

Speech is recorded in passages, not sentence by sentence, so the voice carries its tune across them. The pauses the
voice left between sentences are then found and set to the length the show wants. Every take is cleaned and set to one
loudness, and a quiet room tone (and the music) runs unbroken under all of it, so nothing switches on and off.
"""
from dataclasses import dataclass
import re
import subprocess
import numpy as np

from .studio import StudioError, reading
from .studio_sound import CALM, RATE, Scape, band, jingle, loudness, noise

SPEECH=.085   # loudness of every voice
LEVELS={'Low':-24,'Medium':-18,'High':-13}  # the music's, in dB relative to the speech
FRAME=RATE//100


@dataclass
class Piece:
    """A sentence to speak. pause is the silence wanted after it, None to leave the voice's own.
    firm: it must be that long. apart: the next piece starts a new take. cue: a direction the voice performs itself."""
    voice: int
    text: str
    speed: float = 1.0
    gain: float = 0.0
    note: str = ''
    cue: str = ''
    pause: float = None
    firm: bool = False
    apart: bool = False


TITLES={'Mr':'Mister','Mrs':'Missus','Ms':'Ms','Dr':'Doctor','St':'Saint','Prof':'Professor','Sen':'Senator',
    'Rep':'Representative','Gov':'Governor','Gen':'General','Lt':'Lieutenant','Sgt':'Sergeant'}
# Words that begin a sentence far more often than they follow an abbreviation inside one ("in the U.S. The vote").
STARTERS=(r"(?:The|A|An|It|Its|He|She|They|We|You|I|This|That|These|Those|There|But|And|Or|So|In|On|At|By|For|From|To|With|"
    r"As|If|When|While|After|Before|Since|Now|Then|Meanwhile|However|Officials|His|Her|Their|Our|My|What|Who|How|Why|Next)\b")


def spoken(text):
    """Spell abbreviations for the ear: a voice stops at every period, so U.S. becomes US and Mr. becomes Mister.
    The period stays where it also ends the sentence. Only what is spoken changes, not the script."""
    ends=r'(?=\s*$|\s+'+STARTERS+')'
    def undotted(m):
        letters=m[0].replace('.','')
        if letters.lower() in ('am','pm'):
            letters=letters.upper()
        return letters+('.' if re.match(ends,text[m.end():]) else '')
    text=re.sub(r'\b(?:(?:[A-Z]\.){2,}|Ph\.D\.)|(?<![A-Za-z.])[ap]\.m\.',undotted,text)
    text=re.sub(r'\b(%s)\.\s+(?!%s)(?=[A-Z])'%('|'.join(TITLES),STARTERS),lambda m:TITLES[m[1]]+' ',text)
    # Initials in a name: T. S. Eliot, George W. Bush.
    return re.sub(r'(?:(?<=^)|(?<=[A-Z][a-z] )|(?<=[a-z] )|(?<=[A-Z]\. )|(?<=[A-Z] ))([A-Z])\.\s+(?!%s)(?=[A-Z])'%STARTERS,r'\1 ',text)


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


def pieces(turns,profile,limit,directed=()):
    """The script as Pieces, with chapter titles as plain strings between them. directed lists the voices that perform
    a reading note themselves: theirs stays in the passage as a cue, for the rest it sets pace and loudness."""
    calm=profile in CALM
    sleep=profile=='Sleep'
    out=[]
    total=max(1,len(turns)-1)
    for n,(voice,turn) in enumerate(turns):
        if voice<0:
            out.append(turn)
            continue
        along=n/total
        base=.94-(.12 if sleep else .06)*along if calm else 1.0
        inner=(1.0+.8*along if sleep else .8+.5*along) if calm else None
        outer=(2.4+5*along if sleep else 1.6+1.8*along) if calm else .45
        said=False
        for part in reading(turn,calm):
            if part.rest:
                last=next((p for p in reversed(out) if isinstance(p,Piece)),None)
                if last:
                    last.pause=(last.pause if last.apart else 0)+part.rest
                    last.firm=last.apart=True
                continue
            cue=part.note if voice in directed else ''
            if voice in directed:
                part.speed,part.gain,part.note=1.0,0.0,''
            for sentence in sentences(spoken(part.text)):
                words=sentence.split()
                chunks=[]
                for word in words:
                    if chunks and len(chunks[-1])+len(word)<limit:
                        chunks[-1]+=' '+word
                    else:
                        chunks.append(word)
                for chunk in chunks:
                    out.append(Piece(voice,chunk,round(base*part.speed,2),part.gain,part.note,cue,inner))
                    cue=''
                    said=True
        if said:
            last=out[-1]
            if last.apart:
                last.pause=max(last.pause,outer)
            else:
                last.pause,last.firm=outer,calm
    return out


def takes(parts,limit):
    """Group pieces the voice can say in one go: same speaker and reading, no asked-for rest between them."""
    out=[]
    for part in parts:
        last=out[-1] if out else None
        if (isinstance(part,Piece) and isinstance(last,list) and not last[-1].apart
                and (part.voice,part.note,part.gain)==(last[0].voice,last[0].note,last[0].gain)
                and sum(len(p.text)+len(p.cue)+4 for p in last)+len(part.text)+len(part.cue)<=limit):
            last.append(part)
        else:
            out.append([part] if isinstance(part,Piece) else part)
    return out


def envelope(audio):
    n=len(audio)//FRAME
    return np.sqrt(np.mean(audio[:n*FRAME].reshape(n,FRAME)**2,axis=1))


def ffmpeg(audio,filters):
    done=subprocess.run(['ffmpeg','-v','error','-f','f32le','-ar',str(RATE),'-ac','1','-i','-','-af',filters,
        '-f','f32le','-'],input=np.asarray(audio,dtype='<f4').tobytes(),stdout=subprocess.PIPE)
    if done.returncode:
        raise StudioError('Voice cleanup failed.')
    return np.frombuffer(done.stdout,dtype='<f4')


def clean(audio):
    """Take out rumble and the recording's own hiss, trim the ends, and set one loudness."""
    audio=np.asarray(audio,dtype='<f4')
    level=envelope(audio)
    if not len(level) or not level.max()>0:
        raise StudioError('Voice produced a silent take.')
    talking=np.repeat(level>level.max()*.1,FRAME)
    gain=min(10,SPEECH/max(1e-6,loudness(audio[:len(talking)][talking])))
    floor=20*np.log10(max(1e-7,np.percentile(level,5)*gain))
    audio=ffmpeg(audio*gain,'highpass=f=70,afftdn=nr=20:nf=%.1f'%np.clip(floor+7,-75,-30))
    level=envelope(audio)
    on=np.flatnonzero(level>level.max()*.02)
    return faded(audio[max(0,on[0]-4)*FRAME:(on[-1]+10)*FRAME])


def faded(audio):
    audio=np.array(audio)
    n=min(FRAME*2,len(audio)//2)
    ramp=np.linspace(0,1,n)
    audio[:n]*=ramp
    audio[len(audio)-n:]*=ramp[::-1]
    return audio


def gaps(audio):
    """The quiet stretches of 0.12 seconds or more inside a take, as (first, last) samples."""
    level=envelope(audio)
    quiet=np.concatenate([[False],level<level.max()*.035,[False]])
    edges=np.flatnonzero(quiet[1:]!=quiet[:-1]).reshape(-1,2)
    return [(a*FRAME,b*FRAME) for a,b in edges if b-a>=12 and a>0 and b<len(level)]


def breaks(audio,texts):
    """Which gap follows each text but the last: the longest near where its share of the letters puts it, in order.
    None where the voice ran two sentences together."""
    found=gaps(audio)
    silent=0
    places=[]
    for a,b in found:
        places.append(a-silent)
        silent+=b-a
    speech=len(audio)-silent
    letters=np.cumsum([len(t) for t in texts])
    # Cheapest in-order match; skipping a sentence costs as much as the farthest gap worth taking.
    reach=max(.7*RATE,.09*speech)
    best={0:(0.,[])}
    for end in letters[:-1]:
        want=speech*end/letters[-1]
        step={}
        for used,(cost,chosen) in best.items():
            options=[(used,cost+reach,None)]
            for g in range(used,len(found)):
                away=abs(places[g]-want)
                if away<reach:
                    options.append((g+1,cost+away-1.2*min(.6*RATE,found[g][1]-found[g][0]),found[g]))
            for state,price,gap in options:
                if state not in step or price<step[state][0]:
                    step[state]=(price,chosen+[gap])
        best=step
    return min(best.values(),key=lambda x:x[0])[1]


def record(provider,voice,group):
    """[(samples, pause after)] for a take. If the voice ran together two lines that need a rest between them, the
    take is recorded again in two halves."""
    text=' '.join(('[%s] '%p.cue if p.cue else '')+p.text for p in group)
    audio=clean(provider.speak(voice,text,group[0].speed))*10**(group[0].gain/20)
    found=breaks(audio,[p.text for p in group]) if len(group)>1 else []
    # A fragment of under four words stays with its neighbour, rested or not: spoken alone it can come out garbled.
    size=lambda some: sum(len(p.text.split()) for p in some)
    missed=[i for i,(p,gap) in enumerate(zip(group,found))
            if p.firm and gap is None and min(size(group[:i+1]),size(group[i+1:]))>3]
    if missed:
        cut=min(missed,key=lambda i:abs(i+1-len(group)/2))+1
        return record(provider,voice,group[:cut])+record(provider,voice,group[cut:])
    out=[]
    start=0
    for part,gap in zip(group,found):
        if gap is None or part.pause is None:
            continue
        # Keep the voice's own breath-length edges and replace the middle.
        a,b=gap
        keep=min(int(.06*RATE),(b-a)//2)
        out.append((faded(audio[start:a+keep]),max(0,part.pause-2*keep/RATE)))
        start=b-keep
    out.append((faded(audio[start:]),group[-1].pause or 0))
    return out


def seconds(show):
    choice=str(show.get('jingle','5 seconds')).split()[0]
    return int(choice) if choice.isdigit() else 0


def encode(path,blocks):
    process=subprocess.Popen(['ffmpeg','-v','error','-f','f32le','-ar',str(RATE),'-ac','2','-i','-',
        '-af','alimiter=limit=0.9:level=false','-b:a','128k','-y',str(path)],stdin=subprocess.PIPE)
    try:
        for block in blocks:
            process.stdin.write(np.asarray(block.T,dtype='<f4').tobytes())
    finally:
        process.stdin.close()
        code=process.wait()
    if code:
        raise StudioError('Audio export failed.')


def mix(show,speech,total,tunes):
    """Stereo blocks: speech [(start, samples)] in the middle, the music around it, and tunes [(start, stereo)]."""
    calm=show['profile'] in CALM
    scape=Scape(show['bed']) if show.get('bed','Off')!='Off' else None
    level=SPEECH*10**(LEVELS[show.get('level','Medium')]/20)
    room=noise(np.random.default_rng(7),19,band(120,2500))
    room*=SPEECH*10**(-46/20)/loudness(room)
    # The music steps back 3 dB under speech, over about a second, rather than pumping with each word.
    talking=np.zeros(total//FRAME+2)
    for start,samples in speech:
        talking[start//FRAME:(start+len(samples))//FRAME+1]=1
    soft=np.hanning(151)
    under=np.convolve(np.pad(talking,75,mode='edge'),soft/soft.sum(),'valid')
    rise,fall=(4,12) if calm else (2,5)
    size=RATE*20
    for start in range(0,total,size):
        count=min(size,total-start)
        at=start+np.arange(count)
        edge=np.minimum(1,at/(RATE*rise))*np.minimum(1,(total-at)/(RATE*fall))
        block=room[:,at%room.shape[1]]*np.minimum(1,np.minimum(at,total-at)/(RATE*.5))
        if scape:
            duck=np.interp(at/FRAME,np.arange(len(under)),under)
            block=block+scape.read(start,count)*level*edge*10**(-3*duck/20)
        for begin,sound in [(s,np.broadcast_to(x,(2,len(x)))) for s,x in speech]+tunes:
            a,b=max(start,begin),min(start+count,begin+sound.shape[1])
            if a<b:
                block[:,a-start:b-start]+=sound[:,a-begin:b-begin]
        yield block


def tune(show,outro=False):
    """The jingle at the show's level: well under the voice for sleep, so an outro never wakes anyone."""
    drop={'Sleep':-13 if outro else -8,'Meditation':-7}.get(show['profile'],-2)
    return jingle(show,seconds(show),outro)*SPEECH*10**(drop/20)


def render(provider,show,turns,path):
    limit=getattr(provider,'passage',320)
    calm=show['profile'] in CALM
    names=[show['voice'],show['second']]
    directed=[i for i,name in enumerate(names) if name in getattr(provider,'directed',())]
    parts=pieces(turns,show['profile'],limit,directed)
    if sum(isinstance(p,Piece) for p in parts)>800:
        raise StudioError('Split this long script into shorter episodes.')
    lead=seconds(show)
    speech,chapters,tunes=[],[],[]
    if lead:
        tunes.append((0,tune(show)))
    # The voice comes in as the tune's last note rings out.
    offset=int(RATE*(max(1,lead-.4) if lead else 1 if calm else .25))
    opening=offset
    for group in takes(parts,limit):
        if isinstance(group,str):
            chapters.append(dict(start=0 if not chapters and offset==opening else round(offset/RATE),title=group))
            continue
        fade=1-.2*offset/(RATE*60*max(1,show.get('minutes',10))) if show['profile']=='Sleep' else 1
        for samples,pause in record(provider,provider.voices[names[group[0].voice]],group):
            speech.append((offset,samples*max(.8,fade)))
            offset+=len(samples)+int(RATE*pause)
    if lead:
        tunes.append((offset,tune(show,True)))
        offset+=lead*RATE
    if calm:
        offset+=6*RATE
    elif show.get('bed','Off')!='Off' and not lead:
        offset+=3*RATE
    encode(path,mix(show,speech,offset,tunes))
    return round(offset/RATE), chapters


def sample(show,path):
    """The show's intro, a stretch of its music and its outro, without speech, to choose them by."""
    lead=seconds(show)
    middle=12 if show.get('bed','Off')!='Off' else 1 if lead else 0
    if not middle:
        raise StudioError('Choose music or a jingle to hear.')
    total=(2*lead+middle)*RATE
    encode(path,mix(show,[],total,[(0,tune(show)),((lead+middle)*RATE,tune(show,True))] if lead else []))
    return total//RATE
