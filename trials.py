"""Instagram trial reels for @appqabza, on Meta's official API. Runs on GitHub Actions, see README.md.
Only the trials: the main reels are scheduled in Meta Business Suite (owner, 2026-12-28).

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
GAP = timedelta(hours=6) - timedelta(minutes=10)   # 6 h to the last trial and to every main reel, both sides (owner, 2027-01-01); 10 min for late runs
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

    def start(self, caption, link):
        """A trial; Instagram fetches the video from the link. Never the direct upload: Instagram accepts trial_params
        there, then posts to everyone (2026-12-27)."""
        return self.post(self.id + "/media", {"media_type": "REELS", "caption": caption, "video_url": link,
                                              "trial_params": {"graduation_strategy": "MANUAL"}})["id"]

    def status(self, container):
        return self.call(GRAPH + container + "?fields=status_code")["status_code"]

    def publish(self, container):
        return self.post(self.id + "/media_publish", {"creation_id": container})["id"]

    def recent(self, n=50):
        return self.call(GRAPH + self.id + "/media?fields=id,caption,timestamp,permalink,is_shared_to_feed&limit=" + str(n))["data"]


# ---------- what is due ----------
def when(s):
    return datetime.fromisoformat(s)


def done(state, name):
    j = state["jobs"].get(name)
    return j if j and j.get("published") else None


def pkt(s):
    return datetime.strptime(s, "%Y-%m-%d %H:%M").replace(tzinfo=PKT)


def feed_at(reel):
    """Time of the main post, or None while it isn't scheduled yet ("feed": null)."""
    return pkt(reel["feed"]) if reel["feed"] else None


def waiting(plan):
    """The reels named in "before", in that order, then the reels from "first" on (owner, 2027-01-01, late evening).
    Any other reel earlier than "first" stays out."""
    reels = {r["name"]: r for r in plan["reels"]}; early = plan.get("before", []); names = list(reels)
    main = names[names.index(plan["first"]) if plan.get("first") else 0:]
    return [reels[n] for n in early] + [reels[n] for n in main if n not in early]


def due(plan, state, now):
    """The trial to post now, as (file, caption, reel name), or None. In the order of plan.json, from the reel named in "first".
    At least 6 hours from the last trial and from every main reel; it may come after its own main reel (owner, 2027-01-01)."""
    if any(now - when(j["published"]) < GAP for j in state["jobs"].values() if j.get("published")):
        return None
    if any(abs(now - feed_at(r)) < GAP for r in plan["reels"] if r["feed"]):
        return None
    for reel in waiting(plan):
        for t in reel["trials"]:
            if not done(state, t["file"] + "/trial"):
                return t["file"], t["caption"], reel["name"]
    return None


# ---------- posting, never twice ----------
def title(caption):
    return (caption or "").strip().split("\n")[0].strip()


def on_instagram(api, name, caption):
    """The same trial already up? Protects against a lost or edited state file."""
    same = [m for m in api.recent() if title(m.get("caption")) == title(caption)]
    if any(m.get("is_shared_to_feed") for m in same):
        raise Halt(f"{name} is already on the feed, so it can't be a trial.")
    return same[0] if same else None


def do_job(api, job_, state, save, clock, sleep, log):
    name, caption, reel = job_
    key = f"{name}/trial"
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
            if m.get("is_shared_to_feed"):
                raise Halt(f"{key} was meant as a trial, but Instagram shows it on the feed.")

    def found():
        m = on_instagram(api, name, caption)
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
        job["fails"] = job.get("fails", 0) + 1
        save()
        try:
            cid = api.start(caption, link(reel, name))
            log(f"sending {key}")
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
    # Processing can take minutes, so look once more, then write down the attempt before sending it.
    if found():
        return
    job.update(attempted=clock().isoformat(), tries=job.get("tries", 0) + 1)
    save()
    finish(api.publish(job["container"]), clock())


def run(plan, state, save, api_factory, clock, sleep, log):
    if state.get("stopped"):
        return log("STOPPED: " + state["stopped"])
    if state.get("wait_until") and clock() < when(state["wait_until"]):
        return
    job = due(plan, state, clock())
    if not job:
        return
    if not plan["live"]:
        return log("Not live yet. Due now: " + job[0])
    try:
        do_job(api_factory(), job, state, save, clock, sleep, log)
    except NetError as e:
        log(f"No clear answer ({e}), trying again next run")
    except (ApiError, Halt) as e:
        if isinstance(e, ApiError):
            if e.sub == 2207078:
                j = state["jobs"][job[0] + "/trial"]      # the limit isn't the draft's fault: don't count it towards the 3 tries
                if j.get("tries"):
                    j["tries"] -= 1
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


def link(reel, name):
    """The public address of a trial version, for Instagram to fetch: a file of the GitHub release named after the reel."""
    return f"https://github.com/{os.environ['GITHUB_REPOSITORY']}/releases/download/{reel}/{name}.mp4"


def check_plan(plan):
    names = [r["name"] for r in plan["reels"]] + [t["file"] for r in plan["reels"] for t in r["trials"]]
    caps = [t["caption"] for r in plan["reels"] for t in r["trials"]]
    days = [feed_at(r) for r in plan["reels"] if r["feed"]]
    assert days == sorted(set(days)), "feed times must be in order and all different"
    assert not plan.get("first") or plan["first"] in names, "\"first\" is not a reel in the plan"
    assert set(plan.get("before", [])) <= {r["name"] for r in plan["reels"]}, "\"before\" names a reel that is not in the plan"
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
            print(f"{r['name']:22} feed  {r['feed'] or 'not scheduled yet'} (Meta Business Suite)")
    elif cmd == ["check"]:
        api = Instagram()
        print("account ok, recent posts readable:", len(posts := api.recent(100)))
        seen = {m["id"]: m for m in posts}; bad = 0
        for k, j in state["jobs"].items():
            if j.get("published"):
                m = seen.get(j.get("media")); feed = m.get("is_shared_to_feed") if m else None
                bad += feed is True
                print(f"{k:28}", "not among the last 100 posts" if not m else "ON THE FEED, NOT A TRIAL" if feed else "trial ok" if feed is False else "no answer")
        print("trials on the feed by mistake:", bad)
        for r in plan["reels"]:
            have = json.loads(sh("gh", "release", "view", r["name"], "--json", "assets"))["assets"]
            miss = {f"{n}.mp4" for n in [t["file"] for t in r["trials"]]} - {a["name"] for a in have}
            print(r["name"], "videos", "MISSING " + ", ".join(sorted(miss)) if miss else "all there")
            if miss:
                sys.exit(1)
    elif cmd == ["run"]:
        if os.environ.get("GITHUB_ACTIONS") != "true":
            sys.exit("Only GitHub posts, so that nothing is ever posted from two places.")
        before = state.get("stopped")
        run(plan, state, save, Instagram, lambda: datetime.now(PKT), time.sleep, lambda t: print(t, flush=True))
        if state.get("stopped") and not before:
            sys.exit(1)     # a failed run makes GitHub send an email
    else:
        print(__doc__)


if __name__ == "__main__":
    main()
