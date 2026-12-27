"""Instagram trial reels for @appqabza, on Meta's official API. Runs on GitHub Actions, see README.md.

  python trials.py status    what is done and what comes next (posts nothing)
  python trials.py check     real account, posts nothing: token, account, plan and videos
  python trials.py run       do whatever is due now (only on GitHub, and only when plan.json has "live": true)

The token comes from the repository secret IG_TOKEN and is never printed.
"""
import json, os, subprocess, sys, time, urllib.error, urllib.parse, urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
PKT = timezone(timedelta(hours=5))
BEFORE_FEED = timedelta(hours=6)          # last trial to feed (owner, 2026-12-27)
GAP = timedelta(hours=2, minutes=50)      # between two trials
GRAPH = "https://graph.facebook.com/v27.0/"


class ApiError(Exception):
    def __init__(self, msg, code=None, sub=None):
        super().__init__(f"{msg} (code {code}, subcode {sub})")
        self.code, self.sub = code, sub


class NetError(Exception):
    """No clear answer from Meta: try again on the next run."""


class Halt(Exception):
    """Needs a person. Nothing more is posted until 'stopped' is cleared from state.json."""


# ---------- Instagram ----------
class Instagram:
    def __init__(self):
        self.t = os.environ["IG_TOKEN"].strip()
        found = self.call(GRAPH + "me/assigned_instagram_accounts?fields=id,username")["data"]
        self.id = next((a["id"] for a in found if a["username"] == "appqabza"), None)
        if not self.id:
            raise Halt("The token no longer gives access to @appqabza.")

    def call(self, url, data=None, headers=None, timeout=60):
        q = urllib.request.Request(url, data=data, headers={"Authorization": "Bearer " + self.t, **(headers or {})})
        try:
            with urllib.request.urlopen(q, timeout=timeout) as r:
                return json.loads(r.read())
        except urllib.error.HTTPError as e:
            try:
                j = json.loads(e.read())
            except Exception:
                raise NetError(f"HTTP {e.code}") from None
            err = j.get("error") or {}
            msg = str(err.get("error_user_msg") or err.get("message") or j.get("debug_info") or j)
            raise ApiError(msg.replace(self.t, "[hidden]"), err.get("code"), err.get("error_subcode")) from None
        except (OSError, ValueError) as e:
            raise NetError(type(e).__name__) from None

    def post(self, path, body):
        return self.call(GRAPH + path, json.dumps(body).encode(), {"Content-Type": "application/json"})

    def start(self, caption, link=None):
        """A trial (link given: Instagram fetches the video itself) or a feed reel (uploaded from here).
        A trial must not use the direct upload: Instagram accepts trial_params there, then posts to everyone (2026-12-27)."""
        body = {"media_type": "REELS", "caption": caption}
        body.update({"video_url": link, "trial_params": {"graduation_strategy": "MANUAL"}} if link
                    else {"upload_type": "resumable", "share_to_feed": True})
        r = self.post(self.id + "/media", body)
        return r["id"], r.get("uri")

    def upload(self, uri, path):
        if urllib.parse.urlparse(uri).hostname != "rupload.facebook.com":
            raise Halt("Meta gave an unexpected upload address.")
        n = os.path.getsize(path)     # the full-quality file, straight from here
        with open(path, "rb") as f:
            r = self.call(uri, f, {"Authorization": "OAuth " + self.t, "offset": "0", "file_size": str(n),
                                   "Content-Length": str(n), "Content-Type": "application/octet-stream"}, 600)
        if not r.get("success"):
            raise ApiError("The upload failed")

    def status(self, container):
        return self.call(GRAPH + container + "?fields=status_code")["status_code"]

    def publish(self, container):
        return self.post(self.id + "/media_publish", {"creation_id": container})["id"]

    def recent(self):
        return self.call(GRAPH + self.id + "/media?fields=id,caption,timestamp,permalink,is_shared_to_feed&limit=50")["data"]


# ---------- what is due ----------
def at(day, hhmm):
    h, m = map(int, hhmm.split(":"))
    return datetime(day.year, day.month, day.day, h, m, tzinfo=PKT)


def when(s):
    return datetime.fromisoformat(s)


def done(state, name):
    j = state["jobs"].get(name)
    return j if j and j.get("published") else None


def trials_of(state, reel):
    return [j for j in (done(state, t["file"] + "/trial") for t in reel["trials"]) if j]


def feed_due(plan, state, reel):
    """The first feed time that is at least 6 hours after the last trial. None while trials are missing."""
    got = trials_of(state, reel)
    if len(got) < len(reel["trials"]):
        return None
    d = (max(when(j["published"]) for j in got) + BEFORE_FEED).astimezone(PKT)
    evening = at(d.date(), plan["feed_time"])
    if d <= evening:
        return evening
    return d if d.hour < 23 else at(d.date() + timedelta(days=1), plan["feed_time"])


def due(plan, state, now):
    """What to post now, as (file, kind, caption, reel name): the feed reel, or else the next trial.
    A reel's trials start once the reel before it is on the feed."""
    posted = lambda kind: [when(j["published"]) for n, j in state["jobs"].items() if n.endswith(kind) and j.get("published")]
    reel = next((r for r in plan["reels"] if not done(state, r["name"] + "/feed")), None)
    if not reel:
        return []
    if len(trials_of(state, reel)) == len(reel["trials"]):
        ok = now >= feed_due(plan, state, reel) and all(now - f >= timedelta(hours=20) for f in posted("/feed"))
        return [(reel["name"], "feed", reel["caption"], reel["name"])] if ok else []
    if any(now - t < GAP for t in posted("/trial")):
        return []
    t = next(t for t in reel["trials"] if not done(state, t["file"] + "/trial"))
    return [(t["file"], "trial", t["caption"], reel["name"])]


# ---------- posting, never twice ----------
def title(caption):
    return (caption or "").strip().split("\n")[0].strip()


def on_instagram(api, name, caption, kind):
    """The same reel already up? Protects against a lost or edited state file."""
    same = [m for m in api.recent() if title(m.get("caption")) == title(caption)]
    on_feed = [m for m in same if m.get("is_shared_to_feed")]
    if kind == "feed":
        return on_feed[0] if on_feed else None
    if on_feed:
        raise Halt(f"{name} is already on the feed, so it can't be a trial.")
    return same[0] if same else None


def do_job(api, video, job_, state, save, clock, sleep, log):
    name, kind, caption, reel = job_
    key = f"{name}/{kind}"
    job = state["jobs"].setdefault(key, {})

    def finish(media, moment):
        job.update(published=moment.isoformat(), media=media)
        save()
        log(f"POSTED {key}")
        try:
            m = next((x for x in api.recent() if x["id"] == media), None)
        except (ApiError, NetError):
            m = None
        if m:
            job["link"] = m.get("permalink")
            save()
            if kind == "trial" and m.get("is_shared_to_feed"):
                raise Halt(f"{key} was meant as a trial, but Instagram shows it on the feed.")

    def found():
        m = on_instagram(api, name, caption, kind)
        if m:
            finish(m["id"], datetime.strptime(m["timestamp"], "%Y-%m-%dT%H:%M:%S%z").astimezone(PKT))
        return bool(m)

    if found():
        return
    # A publish was sent before without a clear answer. Only ever retry that same draft: it can go out once.
    if job.get("attempted"):
        if clock() - when(job["attempted"]) < timedelta(minutes=5):
            return
        st = api.status(job["container"])
        if st == "PUBLISHED":
            return finish(None, when(job["attempted"]))
        if st == "EXPIRED":
            job.clear()
        elif st != "FINISHED":
            raise Halt(f"{key}: not clear if it was posted (Instagram says {st}). Look at the profile.")
        elif job.get("tries", 0) >= 3:
            raise Halt(f"{key}: Instagram refused to publish it 3 times.")
    elif job.get("container") and (clock() - when(job["made"]) > timedelta(hours=20)
                                   or api.status(job["container"]) not in ("FINISHED", "IN_PROGRESS")):
        fails = job.get("fails", 0)
        job.clear()
        job["fails"] = fails

    if not job.get("container"):
        if job.get("fails", 0) >= 4:
            raise Halt(f"{key}: the video failed 4 times.")
        src = link(reel, name) if kind == "trial" else video(reel, name)
        job["fails"] = job.get("fails", 0) + 1
        save()
        try:
            cid, uri = api.start(caption, src if kind == "trial" else None)
            log(f"sending {key}")
            if kind == "feed":
                api.upload(uri, src)
        except NetError:
            job["fails"] -= 1       # no internet is not the video's fault
            save()
            raise
        job.update(container=cid, made=clock().isoformat())
        save()
    for _ in range(20):
        st = api.status(job["container"])
        if st != "IN_PROGRESS":
            break
        sleep(15)
    if st != "FINISHED":
        log(f"{key}: draft is {st}, trying again next run")
        return
    # The upload can take minutes, so look once more, then write down the attempt before sending it.
    if found():
        return
    job.update(attempted=clock().isoformat(), tries=job.get("tries", 0) + 1)
    save()
    finish(api.publish(job["container"]), clock())


def run(plan, state, save, api_factory, video, clock, sleep, log):
    if state.get("stopped"):
        return log("STOPPED: " + state["stopped"])
    if state.get("wait_until") and clock() < when(state["wait_until"]):
        return
    jobs = due(plan, state, clock())
    if not jobs:
        return
    if not plan["live"]:
        return log("Not live yet. Due now: " + ", ".join(f"{j[0]} ({j[1]})" for j in jobs))
    try:
        api = api_factory()
        for j in jobs:
            do_job(api, video, j, state, save, clock, sleep, log)
    except NetError as e:
        log(f"No clear answer ({e}), trying again next run")
    except (ApiError, Halt) as e:
        if isinstance(e, ApiError):
            if e.sub == 2207078:
                state["wait_until"] = (clock() + timedelta(hours=6)).isoformat()
                save()
                return log("Trial limit reached, waiting 6 hours")
            if e.code not in (190, 10, 200) and e.sub != 2207081:
                return log(f"Instagram said: {e}. Trying again next run")
            if e.code == 190:
                e = "The token stopped working. Make a new one, run 'Save token.cmd', then 'python send_token.py'."
        state["stopped"] = str(e)
        save()
        log("STOPPED: " + state["stopped"])


# ---------- GitHub ----------
def sh(*cmd):
    r = subprocess.run(cmd, cwd=HERE, capture_output=True, text=True)
    if r.returncode:
        raise NetError(f"{' '.join(cmd[:3])} failed: {r.stderr.strip()[-200:]}")
    return r.stdout


def video(reel, name):
    """Each reel's videos are the files of the GitHub release with its name."""
    f = HERE / "videos" / f"{name}.mp4"
    if not f.exists():
        sh("gh", "release", "download", reel, "-p", f.name, "-D", str(f.parent))
    return f


def link(reel, name):
    """The public address of a trial version, for Instagram to fetch."""
    return f"https://github.com/{os.environ['GITHUB_REPOSITORY']}/releases/download/{reel}/{name}.mp4"


def check_plan(plan):
    names = [r["name"] for r in plan["reels"]] + [t["file"] for r in plan["reels"] for t in r["trials"]]
    caps = [x["caption"] for r in plan["reels"] for x in [r, *r["trials"]]]
    assert len(names) == len(set(names)), "a name is used twice"
    assert len({title(c) for c in caps}) == len(caps), "two captions share their first line"
    assert all(len(c) <= 2200 and c.count("#") <= 5 for c in caps), "caption too long, or more than 5 hashtags"


def main():
    plan, sf = json.loads((HERE / "plan.json").read_text("utf-8")), HERE / "state.json"
    state = json.loads(sf.read_text("utf-8")) if sf.exists() else {"jobs": {}}
    check_plan(plan)

    def save():     # pushed every time, so a run that dies halfway can't make the next one post again
        sf.write_text(json.dumps(state, indent=1) + "\n", "utf-8")
        sh("git", "add", "state.json")
        if subprocess.run(["git", "diff", "--cached", "--quiet"], cwd=HERE).returncode:
            sh("git", "commit", "-qm", "state")
        sh("git", "push", "-q")

    cmd = sys.argv[1:]
    if cmd == ["status"]:
        print("LIVE" if plan["live"] else "NOT LIVE", "| stopped:", state.get("stopped", "no"))
        for r in plan["reels"]:
            for t in r["trials"]:
                j = done(state, t["file"] + "/trial")
                print(f"{t['file']:22} trial {j['published'][:16] + ' ' + (j.get('link') or '') if j else '-'}")
            j, d = done(state, r["name"] + "/feed"), feed_due(plan, state, r)
            print(f"{r['name']:22} FEED  {j['published'][:16] + ' ' + (j.get('link') or '') if j else f'due {d:%Y-%m-%d %H:%M}' if d else '-'}")
    elif cmd == ["check"]:
        api = Instagram()
        print("account ok, recent posts readable:", len(api.recent()))
        for r in plan["reels"]:
            have = json.loads(sh("gh", "release", "view", r["name"], "--json", "assets"))["assets"]
            miss = {f"{n}.mp4" for n in [r["name"], *(t["file"] for t in r["trials"])]} - {a["name"] for a in have}
            print(r["name"], "videos", "MISSING " + ", ".join(sorted(miss)) if miss else "all there")
            if miss:
                sys.exit(1)
    elif cmd == ["run"]:
        if os.environ.get("GITHUB_ACTIONS") != "true":
            sys.exit("Only GitHub posts, so that nothing is ever posted from two places.")
        before = state.get("stopped")
        run(plan, state, save, Instagram, video, lambda: datetime.now(PKT), time.sleep, lambda t: print(t, flush=True))
        if state.get("stopped") and not before:
            sys.exit(1)     # a failed run makes GitHub send an email
    else:
        print(__doc__)


if __name__ == "__main__":
    main()
