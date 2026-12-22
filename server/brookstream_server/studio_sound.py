"""Synthesized soundscapes and jingles for the Studio mixer: nothing sampled, so nothing to license or download.

A soundscape is a few layers, each a seamless stereo loop of a different length, so the whole does not audibly repeat.
Loudness here is A-weighted RMS, so a rumble and a hiss set to the same level sound about equally loud.
"""
import hashlib
import numpy as np

RATE = 24000
CALM = ('Sleep','Meditation')


def hertz(note):
    return 440*2**((note-69)/12)


def loudness(audio):
    """A-weighted RMS of mono or stereo samples (stereo: the mean of its channels)."""
    x=np.atleast_2d(audio)
    n=x.shape[1]
    f=np.fft.rfftfreq(n,1/RATE)**2
    weight=1.2589*12194**2*f**2/((f+20.6**2)*np.sqrt((f+107.7**2)*(f+737.9**2))*(f+12194**2))
    power=np.abs(np.fft.rfft(x)*weight)**2
    return float(np.sqrt(2*power.sum(axis=1).mean()))/n


def place(track,start,sound,pan=0.):
    """Add a mono sound to a stereo loop, wrapping past its end. pan is -1 (left) to 1 (right)."""
    at=(int(start)+np.arange(len(sound)))%track.shape[1]
    np.add.at(track[0],at,sound*np.sqrt((1-pan)/2))
    np.add.at(track[1],at,sound*np.sqrt((1+pan)/2))


def noise(rng,seconds,curve):
    """Looping stereo noise whose spectrum follows curve(frequencies)."""
    n=int(seconds*RATE)
    f=np.fft.rfftfreq(n,1/RATE)
    shape=np.nan_to_num(curve(np.maximum(f,1)))*(f>25)
    spectrum=shape*(rng.normal(size=(2,len(f)))+1j*rng.normal(size=(2,len(f))))
    return np.fft.irfft(spectrum,n)


def drift(rng,n,depth,cycles):
    """A slow, looping level change around 1, from a few whole cycles per loop."""
    t=np.arange(n)/n
    waves=sum(np.sin(2*np.pi*(k*t+rng.random())) for k in cycles)/len(cycles)
    return 1+depth*waves


def band(low,high):
    return lambda f: 1/np.sqrt(f)/(1+(low/f)**4)/(1+(f/high)**4)


def reverb(track,rng,seconds,wet):
    """Add a soft room. Wraps round, so a loop stays a loop."""
    n=track.shape[1]
    m=min(n,int(seconds*RATE))
    t=np.arange(m)/RATE
    room=rng.normal(size=(2,m))*np.exp(-6.9*t/seconds)*np.minimum(1,t/.02)
    f=np.fft.rfftfreq(n,1/RATE)
    room=np.fft.rfft(room,n)/(1+(f/2200)**2)*(f>120)
    echo=np.fft.irfft(np.fft.rfft(track)*room,n)
    return track+echo*wet*np.sqrt(np.mean(track**2)/max(1e-12,np.mean(echo**2)))


def tone(note,seconds,kind='piano'):
    """One struck note. Upper partials are quieter and die sooner, as on a felted or wooden instrument."""
    t=np.arange(int(seconds*RATE))/RATE
    f=hertz(note)
    partials,decay,attack={
        'piano':([(1,1),(2.001,.35),(3.003,.12),(4.01,.05)],1.5,.012),
        'bell':([(1,1),(2,.25),(3,.08)],2.6,.03),
        'kalimba':([(1,1),(2,.12),(5.4,.05)],1.1,.006),
        'marimba':([(1,1),(4,.14),(9.2,.02)],.55,.004)}[kind]
    out=sum(a*np.sin(2*np.pi*f*r*t)*np.exp(-t*r**.7/decay) for r,a in partials if f*r<9000)
    return out*np.minimum(1,t/attack)*np.minimum(1,(seconds-t)/min(.3,seconds/3))


def swell(note,seconds,rng):
    """One sustained pad note: a few slightly detuned voices that fade in and out."""
    t=np.arange(int(seconds*RATE))/RATE
    f=hertz(note)
    out=sum(np.sin(2*np.pi*(f*h*(1+cents/1731)*t+rng.random()))/h**1.8 for cents in (-5,0,4) for h in (1,2,3))
    return out*np.sin(np.pi*t/seconds)**2


def pads(rng,chords,each):
    """A looping progression: each chord swells in as the one before it fades."""
    track=np.zeros((2,int(len(chords)*each*RATE)))
    for i,chord in enumerate(chords):
        for j,note in enumerate(chord):
            place(track,i*each*RATE,swell(note,2*each,rng),.7*(j/max(1,len(chord)-1)*2-1))
    return reverb(track,rng,3.5,.7)


def surf(rng,seconds,waves):
    """Waves that rise slowly, break and draw back, each a little different."""
    n=int(seconds*RATE)
    level=np.full(n,.16)
    hiss=np.zeros(n)
    for k in range(waves):
        length=int(seconds/waves*RATE*rng.uniform(1.15,1.4))
        t=np.linspace(0,1,length)
        shape=np.where(t<.42,np.abs(np.sin(np.pi/2*t/.42))**2.4,np.exp(-(t-.42)*4.5)*(1-t)/.58)
        at=(int((k+rng.uniform(-.12,.12))*n/waves)+np.arange(length))%n
        size=rng.uniform(.6,1)
        level[at]+=size*shape
        hiss[at]+=size*shape**2.2
    return noise(rng,seconds,band(90,650))*level*1.0+noise(rng,seconds,band(500,4200))*hiss*.55


def drops(rng,seconds,rate,low,high,length):
    """Small rounded blips scattered through a loop: rain on leaves, or water over stones."""
    track=np.zeros((2,int(seconds*RATE)))
    for _ in range(int(seconds*rate)):
        t=np.arange(int(rng.uniform(.5,1.5)*length*RATE))/RATE
        f=np.exp(rng.uniform(np.log(low),np.log(high)))
        blip=np.sin(2*np.pi*f*t*(1+t*2))*np.sin(np.pi*t/t[-1])**2
        place(track,rng.integers(track.shape[1]),blip*rng.lognormal(-1,.6),rng.uniform(-.8,.8))
    return track


def crackle(rng,seconds):
    track=np.zeros((2,int(seconds*RATE)))
    for _ in range(int(seconds*3)):
        n=int(rng.uniform(.004,.02)*RATE)
        pop=np.convolve(rng.normal(size=n)*np.exp(-np.arange(n)/n*5),np.ones(5)/5)
        place(track,rng.integers(track.shape[1]),pop*min(2.,rng.lognormal(-1,.7)),rng.uniform(-.5,.5))
    track=reverb(track,rng,.4,.5)
    most=8*track.std()   # a fire to fall asleep by: no sharp snaps
    return most*np.tanh(track/most)


def crickets(rng,seconds):
    track=np.zeros((2,int(seconds*RATE)))
    for pitch,pan,gap in ((3900,-.6,1.3),(4350,.7,1.7),(3600,.2,2.9)):
        t=np.arange(int(.42*RATE))/RATE
        chirp=np.sin(2*np.pi*pitch*t)*np.sin(np.pi*t*16.67)**4*np.sin(np.pi*t/.42)
        for k in range(int(seconds/gap)):
            place(track,(k+rng.uniform(-.15,.15))*gap*RATE,chirp*rng.uniform(.3,1),pan)
    return reverb(track,rng,1.2,.5)


def plucks(rng,seconds,notes,gap):
    """Sparse, unhurried notes from one scale, stepping rather than leaping, with rests."""
    track=np.zeros((2,int(seconds*RATE)))
    k=len(notes)//2
    for i in range(int(seconds/gap)):
        k=int(np.clip(k+rng.integers(-2,3),0,len(notes)-1))
        if rng.random()<.78:
            at=(i+rng.uniform(-.08,.08))*gap*RATE
            place(track,at,tone(notes[k],6)*rng.uniform(.5,1),rng.uniform(-.4,.4))
            if rng.random()<.3:
                place(track,at,tone(notes[0]-12,6)*.6)
    return reverb(track,rng,3,.8)


# name: layers as (share of the loudness, how to make it). Loop lengths differ so layers never line up the same way twice.
SCAPES={
    'Dusk':lambda r:[(1,pads(r,[(50,57,62,66,69),(47,54,62,66,73),(43,55,59,62,66),(45,52,59,62,64)],12)),
                     (.3,noise(r,31,band(150,600))*drift(r,31*RATE,.5,(2,3)))],
    'Tide':lambda r:[(.7,pads(r,[(45,52,57,59,64),(41,53,57,60,64),(48,55,59,62,64),(43,50,57,59,62)],13)),
                     (.7,surf(r,67,6))],
    'Felt piano':lambda r:[(1,plucks(r,83,(60,62,64,67,69,72,74,76),2.1)),
                           (.35,pads(r,[(48,55,60,64),(45,52,60,64),(41,53,57,60),(43,50,59,62)],11))],
    'Rain':lambda r:[(1,noise(r,41,band(350,3800))*drift(r,41*RATE,.12,(3,5,8))),
                     (.5,drops(r,29,38,900,3200,.012)),(.12,noise(r,23,band(60,220)))],
    'Ocean':lambda r:[(1,surf(r,71,6)),(.6,surf(r,53,4))],
    'Stream':lambda r:[(.8,noise(r,37,band(300,2600))*drift(r,37*RATE,.18,(5,9,14))),(.7,drops(r,43,30,320,1300,.05))],
    'Night':lambda r:[(.45,crickets(r,47)),(.8,noise(r,59,band(120,700))*drift(r,59*RATE,.45,(3,4,7)))],
    'Fireside':lambda r:[(.8,noise(r,31,band(70,420))*drift(r,31*RATE,.3,(5,8,13))),(.35,crackle(r,61))],
    'Brown noise':lambda r:[(1,noise(r,47,lambda f:1/f/(1+(f/2500)**2)))],
}


class Scape:
    """An endless soundscape, at a loudness of 1 (before the mixer's level)."""
    def __init__(self,name):
        rng=np.random.default_rng(int(hashlib.sha256(name.encode()).hexdigest()[:8],16))
        self.layers=[(share*layer/loudness(layer)).astype('f') for share,layer in SCAPES[name](rng)]
        scale=np.sqrt(sum(loudness(layer)**2 for layer in self.layers))
        for layer in self.layers:
            layer/=scale

    def read(self,start,count):
        at=start+np.arange(count)
        return sum(layer[:,at%layer.shape[1]] for layer in self.layers)


def jingle(show,seconds,outro=False):
    """The show's own short tune: the same notes every episode, from its chosen tune number (or its id). The intro ends open, on
    the fifth; the outro plays the same opening and comes home. Stereo, at a loudness of 1 while it sounds."""
    seed=hashlib.sha256(str(show.get('tune') or show.get('id','')).encode()).hexdigest()
    rng=np.random.default_rng(int(seed[:12],16))
    calm=show['profile'] in CALM
    kind='bell' if calm else {'News':'marimba','Book Club':'piano'}.get(show['profile'],'kalimba')
    beat=rng.uniform(.62,.78) if calm else rng.uniform(.2,.24) if show['profile']=='News' else rng.uniform(.3,.4)
    root=int(rng.integers(55,61))+(5 if calm else 0)
    scale=[0,2,4,7,9,12,14,16]
    # The tune fills about the first half; the rest is its last note and chord ringing out.
    count=int(np.clip(seconds*.5/beat,3,12))
    k=int(rng.integers(1,5))
    steps=[]
    for _ in range(12):
        steps.append(scale[k])
        k=int(np.clip(k+rng.choice([-2,-1,1,1,2]),0,len(scale)-1))
    rhythm=[1]+[float(rng.choice([1,1,.5,1.5])) for _ in range(11)]
    tune=steps[:count-1]+[12 if outro else 7]
    times=np.concatenate([[0],np.cumsum(rhythm[:count-1])])
    times*=min(beat,seconds*.55/times[-1])
    track=np.zeros((2,int(seconds*RATE)))
    def put(at,sound,pan=0.):
        start=int(at*RATE)
        place(track,start,sound[:track.shape[1]-start],pan)
    for i,(at,step) in enumerate(zip(times,tune)):
        put(at,tone(root+step,seconds-at,kind)*(1 if i%2==0 or i==count-1 else .75),.35*(-1)**i)
    first,last=((7,11,14),(0,4,7)) if outro else ((5,9,12),(0,4,7))
    for chord,at,until in ((first,0,times[-1]+.4),(last,times[-1]*.92,seconds)):
        for j,step in enumerate(chord):
            put(at,swell(root-12+step,until-at,rng)*.12,.5*(j-1))
        put(at,tone(root-24+chord[0],until-at,'piano')*.5)
    dry=track.shape[1]
    track=reverb(np.pad(track,((0,0),(0,2*RATE))),rng,2.5 if calm else 1.2,.45 if calm else .25)[:,:dry]
    track*=np.minimum(1,(dry-np.arange(dry))/(RATE*min(1.5,seconds*.3)))
    return track/loudness(track)
