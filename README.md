# 🎬 YT Playlist Downloader

Paste a YouTube playlist link, see every video, and download them
one by one — or the **whole playlist as a ZIP**.

> Only download videos you own or have permission to download.

## Run the web app

```sh
pip install -r requirements.txt
python app.py
```

Open http://127.0.0.1:5000

Features:

- 🔍 Fetch any playlist (or single video) and list all videos with
  thumbnails and durations
- 🎚 Quality picker: best / 720p / 480p / 360p / audio-only (m4a)
- ⬇️ Download a single video
- 📦 Download the whole playlist as one ZIP, with live progress
- 🛡 Skips unavailable/private videos instead of crashing

## 🌐 Web frontend (hosted free on GitHub Pages)

**https://pinkumeher.github.io/yt-playlist-downloader/**

Paste a playlist link, pick quality, tap download, get the ZIP —
right from your phone. First time only, it asks for a GitHub token
(the page shows the 2-minute steps; the token is stored only on
your device and can only run Actions on this repo).

## No computer? Run it on GitHub Actions (free)

1. Open this repo → **Actions** tab → **Download playlist**
2. Tap **Run workflow**, paste the playlist link, pick quality and
   how many videos (keep it small — artifacts have size limits)
3. Wait for the green tick, open the run, and download
   **playlist-download** from the Artifacts section

Artifacts expire after 3 days. YouTube sometimes blocks datacenter
IPs; if a run fails, try again later or run locally.

## 🌍 Make it public for everyone (free backend, no token)

The static frontend alone cannot download — something must run
yt-dlp. For a public version anyone can use:

**Option A — Hugging Face Spaces (easiest, no card):**
create a free account at huggingface.co, New Space → Docker,
upload the files from the `space/` folder. Your backend URL is
`https://<username>-yt-playlist-downloader.hf.space`.

**Option B — Oracle Cloud Always Free (most powerful):**
free VM forever (4 ARM cores, 24 GB RAM, 10 TB/month), card
needed only for signup verification. Run the Docker image there.

**Option C — Render:** one-click blueprint in `render.yaml`.
4. Open the frontend, paste that URL in **Backend server URL** —
   now anyone with the frontend link can download, no token, no fork

Free-tier honesty: the server sleeps after ~15 min idle (first
visit ~1 min wake-up), and YouTube sometimes blocks datacenter IPs.

## Host it as a website (free, optional)

A `render.yaml` is included for [Render](https://render.com)'s free
tier (New → Blueprint → connect this repo). Free instances sleep
when idle and downloads can be blocked by YouTube, so Actions or
local runs are more reliable.

## Or use the command line (`reel.py`)

```sh
python reel.py "https://www.youtube.com/playlist?list=..."
python reel.py "<playlist url>" 720
```

Videos land in `./downloads/`, numbered in playlist order.

## Why yt-dlp and not pytube?

The classic snippet:

```python
from pytube import Playlist
p = Playlist("https://www.youtube.com/playlist?list=...")
for video in p.videos:
    video.streams.first().download()
```

…breaks whenever YouTube changes its player, and `streams.first()`
often picks a low-quality format. [yt-dlp](https://github.com/yt-dlp/yt-dlp)
is actively maintained and merges the best video + audio streams,
so this app uses it under the hood with the same simple idea.

Note: merging best video + audio needs [ffmpeg](https://ffmpeg.org)
installed. Without it, pick 360p (single-file format) or audio-only.

## What I learned building this

- Flask routes + JSON APIs with a tiny vanilla-JS frontend
- Background jobs with threads and progress polling
- Streaming files and building ZIPs on the fly
- Validating user URLs before handing them to a downloader

## License

MIT — see [LICENSE](LICENSE).
