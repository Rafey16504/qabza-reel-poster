"""Voice + score -> out/audio/<id>.wav (48 kHz stereo, -14 LUFS). Music sits well under the voice and dips a little while someone talks.
Extra sounds only where the picture itself makes one: neon hum, phone buzz, radar contact, the wind that is named, the corridor lamps."""
import json, os, re, subprocess, sys
import numpy as np, soundfile as sf
from scipy.signal import resample_poly, butter, sosfilt, fftconvolve
ROOT = os.getcwd(); SR = 48000
rng = np.random.default_rng(4); T = lambda n: np.arange(n) / SR
def filt(x, f, k="low", o=2): return sosfilt(butter(o, np.array(f) / (SR / 2), k, output="sos"), x)
rms = lambda x: float(np.sqrt(np.mean(x[np.abs(x) > .004] ** 2) + 1e-12))
UNDER = 15.5
def sfx(k, tm, n):
    y = np.zeros(n); t = T(n); c = lambda i: tm["lines"][i]["t0"]; w = lambda i, s: next(q["t0"] for q in tm["lines"][i]["words"] if re.sub(r"\W", "", q["w"].lower()) == s)
    def at(x, t0, g):
        o = int(t0 * SR); x = x[:max(0, n - o)]; y[o:o + len(x)] += x * g
    if k == "16-neon": e = np.clip((t - c(6)) / .15, 0, 1) * np.clip((tm["dur"] - .35 - t) / .2, 0, 1); y += e * (np.sin(2 * np.pi * 100 * t) * .4 + filt(np.sign(np.sin(2 * np.pi * 100 * t)), (900, 3200), "band") * .5) * .010
    if k == "19-blueprint": m = int(.3 * SR); b = filt(np.sign(np.sin(2 * np.pi * 165 * T(m))), 700) * np.minimum(1, np.minimum(T(m), .3 - T(m)) / .02); at(b, w(4, "buzzes") - .02, .035); at(b, w(4, "buzzes") + .42, .035)
    if k == "23-radar": m = int(1.4 * SR); at(np.sin(2 * np.pi * 1180 * T(m)) * np.exp(-T(m) / .28) * np.minimum(1, T(m) / .004), c(5), .035)
    if k == "26-outside": m = int(3 * SR); g = filt(rng.normal(0, 1, m), (250, 1100), "band") * np.sin(np.pi * T(m) / 3) ** 2; at(g, w(4, "wind") - .6, .045)
    if k == "27-corridor": e = np.clip((c(6) - t) / .25, 0, 1) + np.clip((t - c(7) - .5) / .3, 0, 1); y += e * (np.sin(2 * np.pi * 120 * t) * .7 + np.sin(2 * np.pi * 240 * t) * .4 + filt(np.sign(np.sin(2 * np.pi * 120 * t)), (1500, 4000), "band") * .2) * .007
    return y
def main(k):
    tm = json.load(open(f"{ROOT}/voice/timing/{k}.json")); assert not tm.get("fake"), k + " has no real voice yet"; n = int(round(tm["dur"] * SR)); v, sr = sf.read(f"{ROOT}/out/voice/{k}.wav"); v = resample_poly(v, SR // sr, 1)[:n]; v = np.pad(v, (0, n - len(v)))
    v = filt(v, 75, "high"); v = v + .28 * filt(v, 4200, "high", 1); env = np.sqrt(np.maximum(0, filt(v ** 2, 9))) + 1e-5; v = v * np.minimum(1, (.085 / env)) ** .38; v *= .1 / rms(v)
    if k == "23-radar": e = np.clip((tm["lines"][6]["t0"] - .05 - T(n)) / .05, 0, 1); v = v * (1 - e * .75) + e * filt(v, (380, 3600), "band") * 1.05
    if k == "27-corridor": e = np.clip((tm["lines"][6]["t0"] - .05 - T(n)) / .05, 0, 1) + np.clip((T(n) - tm["lines"][7]["t0"] - .5) / .1, 0, 1); v = v * (1 - e * .45) + e * filt(v, (180, 4800), "band") * .5
    m = int(.32 * SR); ir = np.stack([filt(rng.normal(0, 1, m), 5200) * np.exp(-T(m) / .055) for _ in (0, 1)], 1); ir[:int(.008 * SR)] = 0; ir /= np.sqrt((ir ** 2).sum(0)); wet = np.stack([fftconvolve(v, ir[:, c])[:n] for c in (0, 1)], 1); V = v[:, None] + wet * {"08-satellites": .14, "05-moon": .16, "27-corridor": .2}.get(k, .075)
    mu, s2 = sf.read(f"{ROOT}/out/music/{k}.wav"); assert s2 == SR and abs(len(mu) - n) < 4, (k, len(mu), n); mu = np.pad(mu, ((0, max(0, n - len(mu))), (0, 0)))[:n]
    talk = np.clip(filt(np.abs(v), 3.5) / .035, 0, 1); duck = 10 ** (-3.2 * talk / 20); mid = np.stack([mu[:, c] - .3 * filt(mu[:, c], (900, 3400), "band") for c in (0, 1)], 1); mid -= .42 * np.stack([filt(mid[:, c], 85) for c in (0, 1)], 1); mid *= rms(V) / rms(mid) * 10 ** (-(UNDER - 3) / 20); x = V + mid * duck[:, None] + sfx(k, tm, n)[:, None]
    f = int(.004 * SR); x[:f] *= np.linspace(0, 1, f)[:, None]; x[-f:] *= np.linspace(1, 0, f)[:, None]; x = x / np.abs(x).max() * .5; os.makedirs(ROOT + "/out/audio", exist_ok=True); tmp, out = f"{ROOT}/out/audio/{k}.tmp.wav", f"{ROOT}/out/audio/{k}.wav"; sf.write(tmp, x, SR, subtype="FLOAT")
    def loud(p): q = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", p, "-af", "ebur128=peak=true", "-f", "null", "-"], capture_output=True, text=True).stderr; return float(re.findall(r"I:\s+(-?[\d.]+) LUFS", q)[-1]), float(re.findall(r"Peak:\s+(-?[\d.]+) dBFS", q)[-1])
    g = -14 - loud(tmp)[0]
    for _ in range(3):
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", tmp, "-af", f"volume={g:.2f}dB,aresample=192000,alimiter=limit=0.79:attack=4:release=60:level=false,aresample=48000", "-c:a", "pcm_s16le", out], check=True); I, P = loud(out)
        if abs(I + 14) < .3: break
        g += -14 - I
    os.remove(tmp); tl = np.concatenate([np.arange(int(l["t0"] * SR), int(l["t1"] * SR)) for l in tm["lines"]]); tl = tl[tl < n]; print(f"{k:16} {n / SR:.1f}s {I:.1f} LUFS peak {P:.1f} dB, music {20 * np.log10(rms(V[tl]) / rms((mid * duck[:, None])[tl])):.0f} dB under the voice", flush=True)
