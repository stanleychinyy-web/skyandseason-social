"""Usage: python3 sfx.py out.wav <opening> <seconds>
Sound-design openings for reels (Stanley approved 6 Dec 2026, from the 16 Dec reels): the hook plays with no music,
only a short ambient cue, and the music bed starts on card 1 (on the bar, so cuts still land on the beat).
All cues are synthesised here (no sample packs), quiet and short.

Openings: breeze-bell (rooftop breeze, one warm bell), garden (watering-can trickle, one leaf rustle),
cups (cup-and-saucer clinks, distant street), match (match strike, flame catching, then a beat of silence),
chime (one soft bell only)."""
import numpy as np, subprocess, sys

SR = 44100
OPENINGS = ('breeze-bell', 'garden', 'cups', 'match', 'chime')
rng = np.random.default_rng(7)


def lowpass(x, a):   # one-pole low-pass, a in (0, 1): smaller = darker
    y = np.empty_like(x); acc = 0.0
    for i, v in enumerate(x): acc += a * (v - acc); y[i] = acc
    return y


def noise(sec): return rng.standard_normal(int(sec * SR)).astype(np.float32)


def env(n, attack, release):
    e = np.ones(n, np.float32); a = int(attack * SR); r = int(release * SR)
    if a: e[:a] = np.linspace(0, 1, a)
    if r: e[-r:] *= np.linspace(1, 0, r)
    return e


def bell(f=660.0, sec=2.6):
    t = np.arange(int(sec * SR)) / SR
    x = sum(g * np.sin(2 * np.pi * f * k * t) * np.exp(-t * d) for k, g, d in ((1, 1.0, 1.6), (2.76, 0.45, 3.2), (5.4, 0.2, 6.0), (0.5, 0.25, 1.2)))
    return (x * env(len(t), 0.004, 0.3)).astype(np.float32)


def clink(f):
    t = np.arange(int(0.5 * SR)) / SR
    return sum(g * np.sin(2 * np.pi * f * k * t) * np.exp(-t * 18) for k, g in ((1, 1), (2.3, .5), (3.9, .25))).astype(np.float32)


def drop(f0=900):
    t = np.arange(int(0.12 * SR)) / SR
    return (np.sin(2 * np.pi * (f0 * t + 2600 * t * t)) * np.exp(-t * 45)).astype(np.float32)


def breeze(sec):
    x = lowpass(noise(sec), 0.02); n = len(x); t = np.arange(n) / SR
    return x * (0.6 + 0.4 * np.sin(2 * np.pi * 0.35 * t)) * env(n, 0.8, 0.8)


def rustle(sec=0.6):
    x = noise(sec); x = x - lowpass(x, 0.3); n = len(x)
    grain = (rng.random(n) < 0.004).astype(np.float32); grain = np.convolve(grain, np.exp(-np.arange(400) / 60), 'same')
    return x * np.clip(grain, 0, 1) * env(n, 0.05, 0.2)


def cue(kind, sec):
    out = np.zeros(int(sec * SR), np.float32)
    def put(x, at, g):
        i = int(at * SR); out[i:i + len(x)] += g * x[:max(0, len(out) - i)]
    if kind == 'breeze-bell':
        put(breeze(sec), 0, 0.5); put(bell(660), 0.7, 0.35)
    elif kind == 'garden':
        for k in range(int(sec * 9)): put(drop(rng.uniform(700, 1300)), 0.15 + k / 9 + rng.uniform(0, 0.05), 0.12)
        put(lowpass(noise(sec), 0.25) * env(int(sec * SR), 0.2, 0.6), 0, 0.05); put(rustle(), sec * 0.6, 0.5)
    elif kind == 'cups':
        put(lowpass(noise(sec), 0.05) * env(int(sec * SR), 0.5, 0.6), 0, 0.25)
        for at, f in ((0.5, 2100), (0.62, 2650), (1.6, 1900)): put(clink(f), at, 0.18)
    elif kind == 'match':
        n = int(0.25 * SR); s = noise(0.25); s = s - lowpass(s, 0.15); put(s * np.exp(-np.arange(n) / SR * 14), 0.3, 0.5)
        f = lowpass(noise(1.2), 0.03) * env(int(1.2 * SR), 0.05, 0.6); put(f, 0.45, 0.9)   # flame catching; silence after
    elif kind == 'chime':
        put(bell(660), 0.4, 0.35)
    return out


if __name__ == '__main__':
    dst, kind, sec = sys.argv[1], sys.argv[2], float(sys.argv[3])
    if kind not in OPENINGS: raise SystemExit(f'opening must be one of {OPENINGS}')
    x = cue(kind, sec); peak = np.max(np.abs(x)) or 1; x = x / peak * 0.5   # quieter than the music bed (0.89)
    subprocess.run(['ffmpeg', '-y', '-loglevel', 'error', '-f', 'f32le', '-ar', str(SR), '-ac', '1', '-i', '-', dst], input=x.astype(np.float32).tobytes(), check=True)
    print('sfx', kind, dst, sec, 's')
