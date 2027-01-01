"""Pretend Instagram, pretend clock. Never touches the internet: python test_trials.py"""
import copy, os, random, unittest
from datetime import datetime, timedelta
import trials as T

os.environ["GITHUB_REPOSITORY"] = "x/y"

class Boom(Exception): pass

class Fake:
    def __init__(s, w): s.w = w
    def start(s, caption, link):
        w = s.w
        if w.offline: raise T.NetError("x")
        assert link.endswith(".mp4"); w.n += 1; c = f"c{w.n}"; w.cont[c] = dict(caption=caption, st="FINISHED"); return c
    def status(s, c): return s.w.cont[c]["st"]
    def recent(s):
        if s.w.offline: raise T.NetError("x")
        return [] if s.w.lag else list(reversed(s.w.media))
    def publish(s, c):
        w = s.w; k = w.cont[c]; f = w.fail.pop(0) if w.fail else None
        if f == "refuse": raise T.ApiError("busy", 24, 2207008)
        if f == "limit": raise T.ApiError("limit", 9, 2207078)
        if f == "token": raise T.ApiError("bad", 190)
        assert k["st"] == "FINISHED"
        k["st"] = "PUBLISHED"
        w.media.append(dict(id="m" + c, caption=k["caption"], timestamp=w.now.strftime("%Y-%m-%dT%H:%M:%S%z"),
                            is_shared_to_feed=w.ignores_trial, permalink="p"))
        if f == "timeout": raise T.NetError("timeout")
        if f == "crash": raise Boom()
        return "m" + c

class World:
    def __init__(s, live=True, start="2026-12-28 00:10"):
        days = ["28 20", "29 13", "29 20", "30 13", "30 20"]
        s.plan = dict(live=live, reels=[dict(name=f"r{i}", feed=f"2026-12-{d}:00",
                      trials=[dict(file=f"r{i}{v}", caption=f"r{i}{v} title\n\nbody") for v in "zf"]) for i, d in enumerate(days, 1)])
        s.now = datetime.strptime(start, "%Y-%m-%d %H:%M").replace(tzinfo=T.PKT)
        s.state = {"jobs": {}}; s.disk = copy.deepcopy(s.state)
        s.n = 0; s.cont = {}; s.media = []; s.fail = []; s.offline = s.lag = s.ignores_trial = False; s.logs = []
    def save(s): s.disk = copy.deepcopy(s.state)
    def tick(s):
        s.state = copy.deepcopy(s.disk)      # every run starts from the file
        try: T.run(s.plan, s.state, s.save, lambda: Fake(s), lambda: s.now, lambda x: None, s.logs.append)
        except Boom: pass
    def go(s, hours, on=lambda t: True):
        end = s.now + timedelta(hours=hours)
        while s.now < end:
            if on(s.now): s.tick()
            s.now = s.now.replace(minute=33) if s.now.minute < 33 else (s.now + timedelta(hours=1)).replace(minute=3)
    def posts(s): return [(m["caption"].split()[0], datetime.strptime(m["timestamp"], "%Y-%m-%dT%H:%M:%S%z")) for m in s.media]
    def check(s, t, want=10):
        p = s.posts(); names = [n for n, _ in p]
        t.assertEqual(len(names), len(set(names)), names)
        if want is not None: t.assertEqual(len(p), want, (p, s.logs[-5:]))
        for (_, a), (_, b) in zip(p, p[1:]): t.assertGreaterEqual(b - a, T.GAP)
        for n, a in p:      # 6 h from every main reel, before and after
            for r in s.plan["reels"]:
                if r["feed"]: t.assertGreaterEqual(abs(a - T.feed_at(r)), T.GAP, (n, a, r["name"]))

class Tests(unittest.TestCase):
    def test_normal(s):
        w = World(); w.go(24 * 9); w.check(s); print("\nnormal:", *(f"{n} {a:%d %b %H:%M}" for n, a in w.posts()), sep="\n  ")
    def test_no_feed_time(s):   # main reel not scheduled yet: its trials still go out, in order
        w = World(); [r.update(feed=None) for r in w.plan["reels"][2:]]; T.check_plan(w.plan); w.go(24 * 6); w.check(s)
        s.assertEqual([n for n, _ in w.posts()], [f"r{i}{v}" for i in range(1, 6) for v in "zf"])
    def test_not_live(s):
        w = World(live=False); w.go(72); s.assertEqual((w.media, w.cont), ([], {}))
    def test_any_start(s):      # started late: still all of them, only later
        for h in range(24):
            w = World(start=f"2026-12-28 {h:02d}:10"); w.go(24 * 10); w.check(s)
    def test_skipped_runs(s):
        for seed in range(60):
            R = random.Random(seed); w = World(); w.go(24 * 25, lambda t: R.random() > .5); w.check(s)
    def test_down_a_day(s):
        w = World(); w.go(24 * 10, lambda t: not t.day == 29); w.check(s)
    def test_unclear_answers(s):
        for f in ("timeout", "crash", "refuse"):
            for lag in (False, True):
                w = World(); w.fail = [f, None, f, f, None, None, f]; w.lag = lag; w.go(24 * 12); w.check(s)
    def test_lost_state(s):
        w = World(); w.go(20); w.disk = {"jobs": {}}; w.go(24 * 10); w.check(s)
    def test_offline(s):
        w = World(); w.offline = True; w.go(24); s.assertEqual(w.media, []); s.assertNotIn("stopped", w.disk)
        w.offline = False; w.go(24 * 10); w.check(s)
    def test_stops(s):
        w = World(); w.fail = ["token"]; w.go(48); s.assertEqual(w.media, []); s.assertIn("token", w.disk["stopped"])
        w = World(); w.fail = ["refuse"] * 9; w.go(48); s.assertEqual(w.media, []); s.assertIn("3 times", w.disk["stopped"])
        w = World(); w.ignores_trial = True; w.go(72); s.assertEqual(len(w.media), 1); s.assertIn("feed", w.disk["stopped"])
    def test_trial_limit_waits(s):
        w = World(); w.fail = [None, None, "limit"]; w.go(24 * 10); w.check(s)
    def test_first(s):      # reels before "first" stay out
        w = World(); w.plan["first"] = "r3"; T.check_plan(w.plan); w.go(24 * 9); w.check(s, 6); s.assertEqual({n[:2] for n, _ in w.posts()}, {"r3", "r4", "r5"})
    def test_limit_is_no_try(s):    # many limit answers in a row only wait, they never stop everything
        w = World(); w.fail = ["refuse"] + ["limit"] * 6; w.go(24 * 12); w.check(s); s.assertNotIn("stopped", w.disk)
    def test_before(s):     # named older reels go first
        w = World(); w.plan.update(first="r3", before=["r1"]); T.check_plan(w.plan); w.go(24 * 9); w.check(s, 8)
        s.assertEqual([n for n, _ in w.posts()], ["r1z", "r1f", "r3z", "r3f", "r4z", "r4f", "r5z", "r5f"])
    def test_two_a_day(s):  # main reels at 17:00 and 23:00 leave room for 05:00 and 11:00
        w = World(start="2027-01-03 00:10"); feeds = [f"2027-01-{d:02d} {h}:00" for d in range(2, 12) for h in (17, 23)]
        for i, f in enumerate(feeds): (w.plan["reels"].append(dict(name=f"x{i}", feed=f, trials=[])))
        w.go(24 * 5); w.check(s); s.assertEqual({a.hour for _, a in w.posts()}, {5, 11})
    def test_the_real_plan(s):      # the real reels and the real state, played to the end
        import json
        plan, state = (json.loads((T.HERE / f).read_text("utf-8")) for f in ("plan.json", "state.json"))
        T.check_plan(plan); done = {k for k, j in state["jobs"].items() if j.get("published")}
        w = World(); w.plan = dict(plan, live=True); last = max(T.when(j["published"]) for j in state["jobs"].values() if j.get("published"))
        w.now, w.disk = last, state; old = copy.deepcopy(state["jobs"])
        for j in state["jobs"].values():     # drafts of the real Instagram: expired there by then
            if j.get("container") and not j.get("published"): w.cont[j["container"]] = dict(caption="", st="EXPIRED")
        left = [t["caption"].split("\n")[0] for r in T.waiting(plan) for t in r["trials"] if t["file"] + "/trial" not in done]
        w.go(24 * (len(left) + 2))
        got = [T.title(m["caption"]) for m in w.media]; at = [datetime.strptime(m["timestamp"], "%Y-%m-%dT%H:%M:%S%z") for m in w.media]
        s.assertEqual(got, left)
        for x, y in zip([last] + at, at): s.assertGreaterEqual(y - x, T.GAP)
        for x in at: s.assertTrue(all(abs(x - T.feed_at(r)) >= T.GAP for r in plan["reels"] if r["feed"]), x)
        print("\nreal plan:", len(got), "trials", *(f"  {x:%a %d %b %H:%M}  {g[:45]}" for x, g in zip(at, got)), sep="\n")

if __name__ == "__main__": unittest.main()
