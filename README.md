# Instagram trial reels (@appqabza)

GitHub posts, the PC can be off. **It posts trials only, never a main reel** (owner, 2026-12-28). Every reel gets **2 trials, `-zoom` and
`-fast`**, in the order of `plan.json`. **At least 6 hours between two trials, and between a trial and any main reel, before and after** (owner,
2027-01-01). A trial may come after its own main reel. With main reels at 17:00 and 23:00 that leaves 05:00 and 11:00, so 2 trials a day; on days
without main reels 4. 10 minutes of slack for late runs. The script only knows the main reels in `plan.json`: add new ones there as soon as they're scheduled. The main reel is scheduled in Meta Business Suite; `feed` in `plan.json` is
only its time, and `null` means it isn't scheduled yet: fill it in when it is. If Instagram's trial limit is reached, it waits 6 hours.

**The timer** (`post.yml`) should look every half hour. New on 2026-12-28 and not once started by itself in its first hours, so check
`gh run list --event schedule`. By hand: `gh workflow run post.yml -f command=run` posts the one that's due, if any.

**This repo is public**: videos and captions can be seen before they're posted. No secrets, emails or private paths in any file.

- `plan.json`: the one list. Order, trial captions, main post time, and `"live"` (false = posts nothing). First caption lines must all be different.
- **Only loops and coordination are in the plan.** Roblox and older trials were removed for good (owner, 2027-01-02): don't add them back. Main reels with empty `"trials"` are there only so the 6-hour gap knows their time.
- `"first"`: the trials start at this reel.
- `"before"`: older reels whose trials should go out before `"first"`. Empty now.
- Videos: files of the GitHub release named after the reel (`31-website-zoom.mp4`, `31-website-fast.mp4`).
- `trials.py`: `status`, `check`, `run`. `run` only works on GitHub, so nothing is posted from two places.
- `state.json`: written by GitHub, so `git pull` before changing anything. Never delete it.
- `test_trials.py`: pretend Instagram, no internet. Run after any change.
- Pause: set `"live": false` and push, or disable the workflow.

**Add a reel:** make its versions, `gh release create <reel> <files>`, add it to `plan.json`, push, run the workflow with `check`.

**Safe against double posts:** a draft is written down and pushed before it's published, and only that same draft is ever retried. It
also looks for the same first caption line on the profile. If anything is unclear it stops, the run fails (GitHub sends an email) and
`"stopped"` in `state.json` says why. Fix the cause, remove that entry, push.

**Small copies for Chrome** (10 MB per upload): workflow `hq.yml` makes `<name>-hq.mp4`. libx264 2-pass veryslow High, aq-mode 3, aq-strength 0.8,
psy-rd 0.6:0, deblock 0:0, lookahead 120, keyint 600, bframes 12, 9.8 MB target, AAC 128k, faststart. Only for the December 2026 batch: later
reels must not lose visible quality because of file size.

**Token:** the secret `IG_TOKEN`, never in a file here. When it stops working: Meta dashboard > API setup with Unified login >
Generate token, run `Save token.cmd` on the owner's PC, then `python send_token.py`.

Facts (2026-12-27): host `graph.facebook.com`. **Trials must be given as a public link** (`video_url`): with the
direct upload Instagram accepted `trial_params` but posted to everyone. A real trial shows `is_shared_to_feed: false`; the script
checks that after every trial and stops if it's true.
