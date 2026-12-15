# lawrencegray.com

Personal site for Lawrence Gray. A single static page served by GitHub Pages from the `main` branch.

- `index.html` — the whole site in one file. It loads Google Fonts and the YouTube thumbnails in the video block; everything else is local.
- `img/` — photos, screenshots, and `og-card.jpg`, the image shown when the site is shared.
- `CNAME` — custom domain for GitHub Pages
- `.nojekyll` — tells Pages to serve files as-is without a Jekyll build

## The video block updates itself

The "On video" block in the Marcus section is written by `scripts/update_videos.py`, which reads the YouTube channel's public feed (no API key) and rewrites the HTML between the `videos:start` and `videos:end` markers in `index.html`. Edits made by hand inside those markers are overwritten.

- `.github/workflows/update-videos.yml` runs the script every day at 16:30 UTC, commits `index.html` if the block changed, and asks Pages to rebuild. It can also be started by hand from the Actions tab.
- Because that workflow commits to `main`, run `git pull --rebase` before pushing your own changes.
- To run it locally: `python3 scripts/update_videos.py`
- It shows channel uploads whose title or description mentions "Marcus". To choose the videos by hand, make a YouTube playlist and set `PLAYLIST_ID` at the top of the script.
