"""A copy under 10 MB that looks like the original (Chrome uploads at most 10 MB). Runs on GitHub, see .github/workflows/hq.yml.

  python3 hq.py ORIGINAL OUT VARIANT [OLD]     encode, measure VMAF, save the worst frames as original | new (| old)
"""
import json, subprocess, sys, os
src, out, variant = sys.argv[1:4]
old = sys.argv[4] if len(sys.argv) > 4 and os.path.exists(sys.argv[4]) else None
X = {
 "h264": ["libx264", "-preset", "veryslow", "-profile:v", "high", "-x264-params", "aq-mode=3"],
 "h264-b": ["libx264", "-preset", "veryslow", "-profile:v", "high", "-x264-params", "aq-mode=3:aq-strength=0.8:rc-lookahead=120:keyint=600:bframes=12:psy-rd=0.6,0.0:deblock=0,0"],
 "h264-c": ["libx264", "-preset", "veryslow", "-profile:v", "high", "-x264-params", "aq-mode=1:rc-lookahead=120:keyint=600:bframes=12"],
 "hevc": ["libx265", "-preset", "slower", "-tag:v", "hvc1"],
}[variant]
FF = os.environ.get("VMAF_FFMPEG", "ffmpeg")
run = lambda *a: subprocess.run(a, check=True)
probe = lambda f, *a: subprocess.run(["ffprobe", "-v", "error", *a, "-of", "csv=p=0", f], check=True, capture_output=True, text=True).stdout.strip()
fps = eval(probe(src, "-select_streams", "v:0", "-show_entries", "stream=r_frame_rate").split(",")[0].split()[0])
d = float(probe(src, "-show_entries", "format=duration"))
target = 9.8e6
while True:
    kbps = int(target * 8 / d / 1000 - 128 - 10)          # 10: the file's own index
    for p in (1, 2):
        x = list(X)
        if x[0] == "libx265":
            x += ["-x265-params", f"pass={p}:aq-mode=3:rc-lookahead=60:log-level=error"]
            pas = []
        else:
            pas = ["-pass", str(p)]
        end = ["-an", "-f", "null", "/dev/null"] if p == 1 else ["-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart", out]
        run("ffmpeg", "-y", "-loglevel", "error", "-i", src, "-c:v", *x, "-b:v", f"{kbps}k", *pas, "-pix_fmt", "yuv420p", *end)
    size = os.path.getsize(out)
    if size < 10_000_000:
        break
    target *= 9.75e6 / size


def vmaf(f):
    run(FF, "-loglevel", "error", "-i", f, "-i", src, "-lavfi",
        "[0:v]setpts=N/60/TB[a];[1:v]setpts=N/60/TB[b];[a][b]libvmaf=n_threads=4:log_fmt=json:log_path=v.json", "-f", "null", "-")
    return [x["metrics"]["vmaf"] for x in json.load(open("v.json"))["frames"]]


def summary(v):
    s = sorted(v)
    return {"mean": round(sum(v) / len(v), 2), "p1": round(s[len(s) // 100], 2), "p5": round(s[len(s) // 20], 2), "min": round(s[0], 2), "frames": len(v)}


new = vmaf(out)
base = os.path.splitext(out)[0]
r = {"name": base, "variant": variant, "size": size, "kbps": kbps, "new": summary(new)}
if old:
    r["old"] = summary(vmaf(old))
r["original_info"] = probe(src, "-show_entries", "stream=codec_name,width,height,r_frame_rate,color_space,duration")
r["info"] = probe(out, "-show_entries", "stream=codec_name,width,height,r_frame_rate,color_space,duration")
worst = []                                               # the worst frames, at least a second apart
for i in sorted(range(len(new)), key=new.__getitem__):
    if all(abs(i - j) >= fps for j in worst):
        worst.append(i)
    if len(worst) == 5:
        break
r["worst"] = [[i, round(new[i], 1)] for i in worst]
files = [src, out] + ([old] if old else [])
for i in worst:
    a = [y for f in files for y in ("-ss", f"{max(i / fps - .004, 0):.4f}", "-i", f)]
    run("ffmpeg", "-y", "-loglevel", "error", *a, "-filter_complex", f"hstack=inputs={len(files)}", "-frames:v", "1", "-q:v", "2", f"{base}-{variant}-f{i}.jpg")
json.dump(r, open(f"{base}-{variant}.json", "w"), indent=1)
print(json.dumps(r, indent=1))
