"""Pretend Instagram, pretend clock. Never touches the internet: python test_trials.py"""
import copy, os, unittest
from datetime import datetime, timedelta
import trials as T

os.environ["GITHUB_REPOSITORY"] = "x/y"

class Boom(Exception): pass

class Fake:
    def __init__(s, w): s.w = w
    def start(s, caption, link=None):
        w = s.w; trial = bool(link); w.n += 1; c = f"c{w.n}"; w.cont[c] = dict(caption=caption, trial=trial, st="FINISHED"); return c, "u"
    def upload(s, uri, path):
        s.w.now += timedelta(minutes=3)
        if s.w.offline: raise T.NetError("x")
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
                            is_shared_to_feed=not k["trial"] or w.ignores_trial, permalink="p"))
        if f == "timeout": raise T.NetError("timeout")
        if f == "crash": raise Boom()
        return "m" + c

class World:
    def __init__(s, live=True, start="2026-12-27 23:40", n=3, versions="abcde"):
        s.v = versions
        cap = lambda x: x + " title\n\nbody"
        s.plan = dict(live=live, feed_time="20:00",
                      reels=[dict(name=f"r{i}", caption=cap(f"r{i}"), trials=[dict(file=f"r{i}{v}", caption=cap(f"r{i}{v}")) for v in versions]) for i in range(1, n + 1)])
        s.now = datetime.strptime(start, "%Y-%m-%d %H:%M").replace(tzinfo=T.PKT)
        s.state = {"jobs": {}}; s.disk = copy.deepcopy(s.state)
        s.n = 0; s.cont = {}; s.media = []; s.fail = []; s.offline = s.lag = s.ignores_trial = False; s.logs = []
    def save(s): s.disk = copy.deepcopy(s.state)
    def tick(s):
        s.state = copy.deepcopy(s.disk)      # every run starts from the file
        try: T.run(s.plan, s.state, s.save, lambda: Fake(s), lambda r, n: n, lambda: s.now, lambda x: None, s.logs.append)
        except Boom: pass
    def go(s, hours, on=lambda t: True):
        end = s.now + timedelta(hours=hours)
        while s.now < end:
            if on(s.now): s.tick()
            s.now = s.now.replace(minute=33) if s.now.minute < 33 else (s.now + timedelta(hours=1)).replace(minute=3)
    def posts(s): return [(m["caption"].split()[0], m["timestamp"][5:16]) for m in s.media]
    def check(s, t, want=None):
        want = want or 3 * (len(s.v) + 1)
        p = [x[0] for x in s.posts()]; t.assertEqual(len(p), len(set(p)), p); t.assertEqual(len(p), want, (p, s.logs[-5:]))
        at = {n: datetime.strptime("2026-" + w if w[:2] == "12" else "2027-" + w, "%Y-%m-%dT%H:%M") for n, w in s.posts()}
        tr = sorted(v for k, v in at.items() if len(k) == 3)
        for a, b in zip(tr, tr[1:]): t.assertGreaterEqual(b - a, timedelta(hours=2, minutes=45))
        for r in ("r1", "r2", "r3")[:want // (len(s.v) + 1)]: t.assertGreaterEqual(at[r] - max(at[r + v] for v in s.v), timedelta(hours=5, minutes=59))

class Tests(unittest.TestCase):
    def test_normal(s):
        w = World(); w.go(24 * 5); w.check(s); print("\nnormal:", *w.posts(), sep="\n  ")
        s.assertEqual([x[1][:8] for x in w.posts() if len(x[0]) == 2], ["12-28T20", "12-29T20", "12-30T20"])
    def test_two_versions(s):
        for h in range(0, 24, 3):
            w = World(start=f"2026-12-28 {h:02d}:10", versions="zf"); w.go(24 * 7); w.check(s)
        w = World(versions="zf"); w.go(24 * 5); w.check(s)
        s.assertEqual([x[1][:8] for x in w.posts() if len(x[0]) == 2], ["12-28T20", "12-29T20", "12-30T20"])
    def test_not_live(s):
        w = World(live=False); w.go(72); s.assertEqual(w.media, []); s.assertEqual(w.cont, {})
    def test_any_start(s):
        for h in range(24):
            w = World(start=f"2026-12-28 {h:02d}:10"); w.go(24 * 7); w.check(s)
            f = [x[1] for x in w.posts() if len(x[0]) == 2]; s.assertEqual(len({x[:5] for x in f}), 3, f)
    def test_skipped_runs(s):
        import random
        for seed in range(40):
            R = random.Random(seed); w = World(); w.go(24 * 14, lambda t: R.random() > .5); w.check(s)
    def test_down_3_days(s):
        w = World(); w.go(24 * 12, lambda t: not (29 <= t.day <= 31)); w.check(s)
    def test_unclear_answers(s):
        for f in ("timeout", "crash", "refuse"):
            for lag in (False, True):
                w = World(); w.fail = [f, None, f, f, None, None, f]; w.lag = lag; w.go(24 * 10); w.check(s)
    def test_lost_state(s):
        w = World(); w.go(20); w.disk = {"jobs": {}}; w.go(24 * 8); w.check(s)
    def test_offline(s):
        w = World(); w.offline = True; w.go(24); s.assertEqual(w.media, []); s.assertNotIn("stopped", w.disk)
        w.offline = False; w.go(24 * 8); w.check(s)
    def test_stops(s):
        w = World(); w.fail = ["token"]; w.go(48); s.assertEqual(w.media, []); s.assertIn("token", w.disk["stopped"])
        w = World(); w.fail = ["refuse"] * 9; w.go(48); s.assertEqual(w.media, []); s.assertIn("3 times", w.disk["stopped"])
        w = World(); w.ignores_trial = True; w.go(72); s.assertEqual(len(w.media), 1); s.assertIn("feed", w.disk["stopped"])
    def test_trial_limit_waits(s):
        w = World(); w.fail = [None, None, "limit"]; w.go(24 * 9); w.check(s)

if __name__ == "__main__": unittest.main()
