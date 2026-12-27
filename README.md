# Instagram trial reels (@appqabza)

GitHub posts, the PC can be off. Every reel gets **5 trial versions, about 3 hours apart**, and then goes on the **feed at 20:00** (Pakistan
time), at least 6 hours after its last trial. The next reel's trials start once this one is on the feed. The script looks every half
hour; GitHub sometimes starts it late.

**This repo is public**: videos and captions can be seen before they're posted. No secrets, emails or private paths in any file.

- `plan.json`: the one list. Order, captions, feed time, and `"live"` (false = posts nothing). First caption lines must all be different.
- Videos: files of the GitHub release named after the reel (`31-website.mp4`, `31-website-a.mp4` ... `-e.mp4`).
- `trials.py`: `status`, `check`, `run`. `run` only works on GitHub, so nothing is posted from two places.
- `state.json`: written by GitHub, so `git pull` before changing anything. Never delete it.
- `test_trials.py`: pretend Instagram, no internet. Run after any change.
- Pause: set `"live": false` and push, or disable the workflow.

**Add a reel:** make its versions, `gh release create <reel> <6 files>`, add it to `plan.json`, push, run the workflow with `check`.

**Safe against double posts:** a draft is written down and pushed before it's published, and only that same draft is ever retried. It
also looks for the same first caption line on the profile. If anything is unclear it stops, the run fails (GitHub sends an email) and
`"stopped"` in `state.json` says why. Fix the cause, remove that entry, push.

**Token:** the secret `IG_TOKEN`, never in a file here. When it stops working: Meta dashboard > API setup with Unified login >
Generate token, run `Save token.cmd` on the owner's PC, then `python send_token.py`.

Facts (2026-12-27): host `graph.facebook.com`. Feed reels upload directly. **Trials must be given as a public link** (`video_url`): with the
direct upload Instagram accepted `trial_params` but posted to everyone. A real trial shows `is_shared_to_feed: false`; the script
checks that after every trial and stops if it's true.
