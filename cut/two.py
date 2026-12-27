"""Cuts the 2 trial versions of any finished reel (owner, 2026-12-27): one zoomed in a little, one a little faster.
Runs on GitHub (workflow "Cut versions"), next to <reel>.mp4:  python two.py <reel> zoom|fast"""
import json, re, subprocess, sys

ZOOM, SPEED = 1.07, 1.08
LESS_ZOOM = {"20-rope": 1.02}     # numbers close to the edge


def sh(*c):
    r = subprocess.run(c, capture_output=True, text=True)
    assert r.returncode == 0, r.stderr[-800:]
    return r


def probe(f):
    s = json.loads(sh("ffprobe", "-v", "error", "-show_entries", "stream=codec_type,width,height,duration", "-of", "json", f).stdout)["streams"]
    return next(x for x in s if x["codec_type"] == "video"), next(x for x in s if x["codec_type"] == "audio")


reel, kind = sys.argv[1:]
ZOOM = LESS_ZOOM.get(reel, ZOOM)
src, out = f"{reel}.mp4", f"{reel}-{kind}.mp4"
if kind == "zoom":
    w, h = (int(round(x / ZOOM / 2) * 2) for x in (1080, 1920))
    vf, af = f"crop={w}:{h},scale=1080:1920:flags=lanczos", "anull"
elif kind == "fast":
    vf, af = f"setpts=PTS/{SPEED}", f"atempo={SPEED}"
else:
    sys.exit("zoom or fast")
sh("ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-i", src, "-vf", f"{vf},fps=60,format=yuv420p", "-af", af, "-c:v", "libx264",
   "-preset", "medium", "-crf", "17", "-maxrate", "22M", "-bufsize", "30M", "-color_range", "tv", "-colorspace", "bt709",
   "-color_primaries", "bt709", "-color_trc", "bt709", "-c:a", "aac", "-b:a", "256k", "-movflags", "+faststart", out)
(v0, _), (v, a) = probe(src), probe(out)
want = float(v0["duration"]) / (SPEED if kind == "fast" else 1)
print(out, f"{v['width']}x{v['height']}, wanted {want:.2f}s, video {v['duration']}, audio {a['duration']}")
assert (v["width"], v["height"]) == (1080, 1920) and all(abs(float(x["duration"]) - want) < .25 for x in (v, a)), "wrong size or length"
# what a person would look at: 16 moments of the whole reel
sh("ffmpeg", "-y", "-loglevel", "error", "-i", out, "-vf", f"fps={15.5 / want:.4f},scale=240:-1,tile=8x2", "-frames:v", "1", f"{reel}-{kind}.jpg")
q = sh("ffmpeg", "-hide_banner", "-nostats", "-i", out, "-af", "ebur128=peak=true", "-vn", "-f", "null", "-").stderr
print("loudness", re.findall(r"I:\s+(-?[\d.]+) LUFS", q)[-1])
