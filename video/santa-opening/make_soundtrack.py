"""Synthesize the 30 s soundtrack for the Santa opening (original music, no samples).

Timeline (seconds) — must match Composition.tsx:
  0.0  pad + twinkles          2.2  shooting-star shimmer
  4.5  sleigh bells + melody start (120 BPM, beat = 0.5 s)
  10.2 cathedral bell          11.6 sleigh swoop whoosh   14.4 camera pan whoosh
  16.0 sleigh lands (thump + snow)   16.0-17.5 lights wave arpeggio
  17.5 MERRY CHRISTMAS hit     22.0-28.0 footsteps every 0.5 s + rising roll
  28.0 hard cut: music stops, one deep bell/boom decays into silence
"""
import sys
import wave
import numpy as np

SR = 44100
DUR = 30.0
N = int(SR * DUR)
rng = np.random.default_rng(7)
L = np.zeros(N)
R = np.zeros(N)


def midi(n):
    return 440.0 * 2 ** ((n - 69) / 12)


NOTE = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}


def nn(name):  # "E5" -> midi
    return 12 * (int(name[-1]) + 1) + NOTE[name[0]]


def add(sig, t0, gain=1.0, pan=0.0):
    i0 = int(t0 * SR)
    if i0 >= N:
        return
    sig = sig[: N - i0]
    lg = gain * np.sqrt((1 - pan) / 2)
    rg = gain * np.sqrt((1 + pan) / 2)
    L[i0 : i0 + len(sig)] += sig * lg
    R[i0 : i0 + len(sig)] += sig * rg


def tvec(d):
    return np.arange(int(d * SR)) / SR


def bandpass_noise(d, lo, hi):
    n = int(d * SR)
    x = rng.standard_normal(n)
    X = np.fft.rfft(x)
    f = np.fft.rfftfreq(n, 1 / SR)
    X[(f < lo) | (f > hi)] = 0
    y = np.fft.irfft(X, n)
    return y / (np.abs(y).max() + 1e-9)


def glock(freq, d=1.6):
    t = tvec(d)
    s = (np.sin(2 * np.pi * freq * t) + 0.35 * np.sin(2 * np.pi * freq * 2.76 * t) * np.exp(-t * 9)
         + 0.2 * np.sin(2 * np.pi * freq * 5.4 * t) * np.exp(-t * 16))
    return s * np.exp(-t * 3.2) * np.minimum(1, t * 400)


def bell(freq, d=4.0):  # church-bell-like inharmonic partials
    t = tvec(d)
    parts = [(0.5, 1.0, 1.2), (1.0, 0.8, 1.6), (1.19, 0.5, 2.0), (1.5, 0.4, 2.4), (2.0, 0.35, 2.8), (2.51, 0.25, 3.5), (3.0, 0.2, 4.0)]
    s = sum(a * np.sin(2 * np.pi * freq * m * t) * np.exp(-t * k) for m, a, k in parts)
    return s * np.minimum(1, t * 300) / 2.5


def pluck_bass(freq, d=0.48):
    t = tvec(d)
    s = np.sin(2 * np.pi * freq * t) + 0.3 * np.sin(2 * np.pi * 2 * freq * t)
    return s * np.exp(-t * 5) * np.minimum(1, t * 200)


def pad(freqs, d):
    t = tvec(d)
    s = sum(np.sin(2 * np.pi * f * t + i) + 0.3 * np.sin(2 * np.pi * f * 1.003 * t) for i, f in enumerate(freqs))
    env = np.minimum(1, t / 1.2) * np.minimum(1, (d - t) / 1.0)
    return s * env / len(freqs)


def jingle(d=0.12):  # one sleigh-bell shake
    t = tvec(d)
    s = np.zeros_like(t)
    for f in (5200, 6300, 7400, 8600):
        s += np.sin(2 * np.pi * f * (1 + 0.002 * rng.standard_normal()) * t)
    s = s * 0.25 + bandpass_noise(d, 6000, 12000) * 0.5
    return s * np.exp(-t * 35)


def whoosh(d, lo=300, hi=3000, peak=0.5):
    n = bandpass_noise(d, lo, hi)
    t = tvec(d)
    env = np.where(t < d * peak, t / (d * peak), (d - t) / (d * (1 - peak))) ** 2
    return n * env


def thump(d=0.6, f0=110):
    t = tvec(d)
    f = f0 * np.exp(-t * 6) + 40
    ph = 2 * np.pi * np.cumsum(f) / SR
    return np.sin(ph) * np.exp(-t * 7)


def crunch(d=0.16):
    t = tvec(d)
    n = bandpass_noise(d, 800, 5000)
    grit = (rng.random(len(t)) < 0.08) * rng.standard_normal(len(t))
    return (n * 0.6 + grit * 0.8) * np.exp(-t * 28)


# ---- 0–4.5 intro pad + twinkles -------------------------------------------
add(pad([midi(nn("C4")), midi(nn("G4")), midi(nn("E5"))], 5.0), 0.0, 0.18)
for i, (tt, n) in enumerate([(0.6, "G6"), (1.3, "E6"), (1.9, "C7"), (3.0, "D6"), (3.6, "G6")]):
    add(glock(midi(nn(n)), 1.5), tt, 0.07, pan=(-0.6 if i % 2 else 0.6))
# shooting star shimmer
sh = tvec(1.0)
add(np.sin(2 * np.pi * (3000 - 1800 * sh) * sh) * np.exp(-sh * 3) * np.minimum(1, sh * 20), 2.2, 0.05, pan=0.3)
add(whoosh(0.9, 2000, 9000, 0.3), 2.2, 0.06, pan=0.4)

# ---- 4.5–22 music ----------------------------------------------------------
T0, B = 4.5, 0.5
melody = [
    ("E5", 1), ("G5", 1), ("C6", 1), ("B5", 1), ("A5", 1), ("G5", 1), ("E5", 2),
    ("F5", 1), ("A5", 1), ("D6", 1), ("C6", 1), ("B5", 1), ("G5", 1), (None, 2),
    ("E5", 1), ("G5", 1), ("C6", 1), ("E6", 1), ("D6", 1), ("C6", 1), ("A5", 2),
    ("F5", 1), ("E5", 1), ("D5", 1), ("G5", 1), ("C6", 4),
]
t = T0
for n, beats in melody:
    if n:
        add(glock(midi(nn(n)), 1.8), t, 0.16, pan=0.15)
        add(glock(midi(nn(n)) * 2, 1.0), t + 0.01, 0.03, pan=-0.2)
    t += beats * B
chords = [["C3", "E4", "G4"], ["A2", "C4", "E4"], ["F2", "A3", "C4"], ["G2", "B3", "D4"],
          ["C3", "E4", "G4"], ["A2", "C4", "E4"], ["D3", "F4", "A4"], ["C3", "E4", "G4"],
          ["C3", "E4", "G4"]]
for bar, ch in enumerate(chords):
    bt = T0 + bar * 4 * B
    if bt >= 22:
        break
    root = midi(nn(ch[0]))
    for b in (0, 2):
        add(pluck_bass(root, 0.9), bt + b * B, 0.22)
    add(pluck_bass(root * 1.5, 0.5), bt + 3 * B, 0.1)
    add(pad([midi(nn(x)) for x in ch[1:]], 4 * B + 0.4), bt, 0.07)
# sleigh bells on 8ths, accent on beats
k = 0
while T0 + k * B / 2 < 21.5:
    tt = T0 + k * B / 2
    add(jingle(), tt, 0.12 if k % 2 == 0 else 0.06, pan=-0.35)
    k += 1
# soft kick on 1 and 3, snare-ish on 2 and 4 from bar 2
for bar in range(1, 9):
    bt = T0 + bar * 4 * B
    if bt >= 21.5:
        break
    for b in (0, 2):
        add(thump(0.3, 90), bt + b * B, 0.22)
    for b in (1, 3):
        add(bandpass_noise(0.18, 1500, 7000) * np.exp(-tvec(0.18) * 22), bt + b * B, 0.06)

# ---- event SFX --------------------------------------------------------------
add(bell(midi(nn("G3")), 4.5), 10.2, 0.32, pan=-0.2)          # Myeongdong cathedral bell
add(bell(midi(nn("D4")), 3.5), 11.0, 0.16, pan=0.2)
add(whoosh(1.6, 250, 2500, 0.55), 10.9, 0.22, pan=0.5)        # swoop
add(whoosh(1.0, 200, 1800, 0.6), 14.2, 0.16)                  # pan down
add(whoosh(1.0, 400, 3500, 0.7), 15.1, 0.18, pan=-0.3)        # descent into street
add(thump(0.7, 120), 16.0, 0.4)                               # landing
add(whoosh(0.7, 3000, 11000, 0.1), 16.0, 0.12)                # snow puff
for i, n in enumerate(["C5", "E5", "G5", "C6", "E6", "G6", "C7"]):  # lights wave
    add(glock(midi(nn(n)), 1.2), 16.05 + i * 0.2, 0.1, pan=(-0.5 + i / 6))
add(bandpass_noise(2.2, 4000, 14000) * np.exp(-tvec(2.2) * 2.2), 17.5, 0.09)   # shimmer
add(bell(midi(nn("C5")), 3.0), 17.5, 0.14)
add(glock(midi(nn("C6")), 2.0), 17.5, 0.12)

# ---- 21.5–28 walk: footsteps, jingles, rising roll -------------------------
add(pad([midi(nn("G3")), midi(nn("D4")), midi(nn("G4"))], 6.8), 21.5, 0.09)
k = 1
while 22 + k * 0.5 < 28:
    tt = 22 + k * 0.5
    g = 0.08 + 0.32 * ((tt - 22) / 6) ** 1.5
    add(crunch(), tt, g, pan=(-0.15 if k % 2 else 0.15))
    add(thump(0.25, 70), tt, g * 0.5)
    add(jingle(0.18), tt + 0.02, 0.04 + g * 0.2)
    k += 1
# rising roll + riser
rt = tvec(5.5)
roll = bandpass_noise(5.5, 80, 900) * (rt / 5.5) ** 2.2
roll *= 0.6 + 0.4 * (np.sin(2 * np.pi * (6 + 10 * rt / 5.5) * rt) > 0)
add(roll, 22.5, 0.35)
riser_f = 200 * 2 ** (rt / 5.5 * 2)
add(np.sin(2 * np.pi * np.cumsum(riser_f) / SR) * (rt / 5.5) ** 2, 22.5, 0.08)

# ---- 28.0 hard cut ----------------------------------------------------------
cut = int(28.0 * SR)
L[cut:] = 0
R[cut:] = 0
add(bell(midi(nn("C3")), 2.0) * np.exp(-tvec(2.0) * 0.8), 28.0, 0.38)
add(thump(1.6, 70), 28.0, 0.45)
tail = int(29.6 * SR)
L[tail:] = 0
R[tail:] = 0
fade = np.linspace(1, 0, int(0.25 * SR))
L[tail - len(fade):tail] *= fade
R[tail - len(fade):tail] *= fade

# ---- master -----------------------------------------------------------------
mix = np.stack([L, R], 1)
mix = np.tanh(mix * 1.4) / np.tanh(1.4)
mix *= 0.89 / np.abs(mix).max()
out = sys.argv[1] if len(sys.argv) > 1 else "public/soundtrack.wav"
with wave.open(out, "wb") as w:
    w.setnchannels(2)
    w.setsampwidth(2)
    w.setframerate(SR)
    w.writeframes((mix * 32767).astype(np.int16).tobytes())
print("wrote", out)
