"""Cuts the 5 trial versions of a finished reel: new opening, new order, own framing and colours, fresh sound mix.
Runs on GitHub (workflow "Cut versions") in a folder with <reel>.mp4, voice.wav, music.wav and timing.json."""
import json, os, re, subprocess, sys
import numpy as np, soundfile as sf
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
for d in ("out/voice", "out/audio", "out/music", "voice/timing"): os.makedirs(d, exist_ok=True)
OUT = "."
SRC = "31-website"; tm = json.load(open("timing.json")); L = tm["lines"]
word = lambda i, s: next(w["t0"] for w in L[i]["words"] if re.sub(r"\W", "", w["w"].lower()) == s)
start = lambda i: 0 if i == 0 else L[i]["t0"] - .06
end = lambda i: tm["dur"] if i == len(L) - 1 else start(i + 1)
line = lambda i: (start(i), end(i))
# order of the pieces, zoom, horizontal shift (0-1), colours, music start in bars
V = {
 "31-website-a": ([(word(7, "go") - .06, word(7, "because") - .06), *map(line, (0, 1, 2, 3, 4, 5, 6)), (start(7), word(7, "go") - .06)], 1.08, .5, "eq=contrast=1.06:saturation=1.18,colorbalance=rm=.05:bm=-.05", 4),
 "31-website-b": ([*map(line, (2, 3, 4, 5, 0, 1, 6, 7))], 1.04, .5, "eq=contrast=1.04:saturation=.94,colorbalance=rm=-.04:bm=.07:bs=.04", 8),
 "31-website-c": ([*map(line, (1, 2, 3, 4, 5, 6, 7))], 1.10, .5, "eq=contrast=1.12:saturation=1.05:brightness=-.015,vignette=PI/5", 2),
 "31-website-d": ([(word(3, "imagine") - .06, end(3)), *map(line, (4, 0, 1, 2, 5, 6, 7))], 1.02, .5, "curves=preset=vintage,eq=saturation=1.1", 6),
 "31-website-e": ([*map(line, (4, 0, 1, 2, 5, 6, 7))], 1.06, .5, "eq=brightness=.03:contrast=1.03:saturation=1.12,colorbalance=rh=.06:gh=.02:bh=-.06", 10),
}
# speed, on-screen hook (two lines), its height
X = {
 "31-website-a": (1.08, ("ONE FINGER.", "ONE LOOP."), 470),
 "31-website-b": (1.04, ("DRAW IT.", "KEEP IT."), 300),
 "31-website-c": (1.10, ("TRY THIS", "WITH YOUR THUMB"), 300),
 "31-website-d": (1.06, ("WHAT IF WALKING", "WORKED LIKE THIS?"), 300),
 "31-website-e": (1.02, ("WHICH PARK", "WOULD YOU TAKE?"), 300),
}
HERE = os.path.dirname(os.path.abspath(__file__))
def make(k):
    parts, z, sx, look, bars = V[k]; speed, hook, hy = X[k]; F = [(round(a * 60), round(b * 60)) for a, b in parts]; n = sum(b - a for a, b in F); dur = n / 60
    v, sr = sf.read("voice.wav"); out, lines, t = [], [], 0; f = int(.004 * sr)
    for a, b in F:
        y = v[int(a / 60 * sr):int(a / 60 * sr) + int((b - a) / 60 * sr)].copy(); y = np.pad(y, (0, int((b - a) / 60 * sr) - len(y))); y[:f] *= np.linspace(0, 1, f); y[-f:] *= np.linspace(1, 0, f); out.append(y)
        ws = [dict(w, t0=round(w["t0"] - a / 60 + t, 3), t1=round(w["t1"] - a / 60 + t, 3)) for l in L for w in l["words"] if a / 60 - .01 <= w["t0"] < b / 60 - .02]; lines.append(dict(t0=ws[0]["t0"], t1=min(ws[-1]["t1"], t + (b - a) / 60), text=" ".join(w["w"] for w in ws), words=ws)); t += (b - a) / 60
    sf.write(f"out/voice/{k}.wav", np.concatenate(out), sr); json.dump(dict(dur=round(dur, 4), lines=lines), open(f"voice/timing/{k}.json", "w"))
    m, s2 = sf.read(f"music-{k[-1]}.wav"); need = int(round(dur * s2)); m = np.concatenate([m, m])[:need]; sf.write(f"out/music/{k}.wav", m, s2)
    import mix; mix.main(k)
    W, H = [int(round(x / z / 2) * 2) for x in (1080, 1920)];
    for i, h in enumerate(hook): open(f"hook{i}.txt", "w").write(h)
    text = ",".join(f"drawtext=fontfile={HERE}/font.ttf:textfile=hook{i}.txt:fontsize=118:fontcolor=white:borderw=11:bordercolor=0x15102B:x=(w-text_w)/2:y={hy + i * 126}:alpha='if(lt(t,2.3),1,max(0,1-(t-2.3)/0.3))':enable='lt(t,2.6)'" for i in range(2))
    g = "".join(f"[{i}:v]" for i in range(len(F))) + f"concat=n={len(F)}:v=1:a=0,crop={W}:{H}:{int((1080 - W) * sx)}:{(1920 - H) // 2},scale=1080:1920:flags=lanczos,{look},setpts=PTS/{speed},fps=60,{text},format=yuv420p[o];[{len(F)}:a]atempo={speed}[snd]"
    inp = [x for a, b in F for x in ("-ss", f"{a / 60:.5f}", "-t", f"{(b - a) / 60:.5f}", "-i", f"{SRC}.mp4")]
    r = subprocess.run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-threads", "2", *inp, "-i", f"out/audio/{k}.wav", "-filter_complex_threads", "2", "-filter_complex", g, "-map", "[o]", "-map", "[snd]", "-c:v", "libx264", "-preset", "medium", "-crf", "17", "-maxrate", "22M", "-bufsize", "30M", "-r", "60", "-color_range", "tv", "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", "-c:a", "aac", "-b:a", "256k", "-movflags", "+faststart", f"{OUT}/{k}.mp4"], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr[-600:]
    p = json.loads(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_type,width,height,nb_frames,duration", "-of", "json", f"{OUT}/{k}.mp4"], capture_output=True, text=True).stdout)["streams"]
    print(k, f"{dur / speed:.1f}s, wanted {n / speed:.0f} frames, got {p[0]['nb_frames']}, audio {p[1]['duration']}, {os.path.getsize(f'{OUT}/{k}.mp4') / 1e6:.0f} MB |", lines[0]["text"], "...", lines[-1]["text"], flush=True)
if __name__ == "__main__":
    for k in sys.argv[1:] or V: make(k)
    # what a person would look at: the first seconds and the whole reel, per version
    for k in V:
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", f"{k}.mp4", "-vf", "fps=1/2.4,scale=150:-1,tile=14x1", "-frames:v", "1", f"{k}.jpg"], check=True)
        q = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", f"{k}.mp4", "-vf", "scale=270:-2,blackdetect=d=0.05:pix_th=0.05,freezedetect=n=0.0003:d=1.2", "-af", "ebur128=peak=true,silencedetect=n=-45dB:d=0.7", "-f", "null", "-"], capture_output=True, text=True).stderr
        print(k, "loudness", re.findall(r"I:\s+(-?[\d.]+) LUFS", q)[-1], "problems:", re.findall(r"black_start.*|freeze_start.*|silence_start.*", q) or "none")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", *[x for k in V for x in ("-i", f"{k}.jpg")], "-filter_complex", f"vstack=inputs={len(V)}", "sheet.jpg"], check=True)
