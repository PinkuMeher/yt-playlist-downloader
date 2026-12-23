#!/usr/bin/env python3
"""YT Playlist Downloader - a tiny web app.

Paste a YouTube playlist link, see every video, then download them
one by one or all together as a ZIP.

Run:
    pip install -r requirements.txt
    python app.py
Then open http://127.0.0.1:5000

Only download videos you own or have permission to download.
"""

import os
import re
import shutil
import tempfile
import threading
import uuid
import zipfile
from urllib.parse import urlparse

from flask import Flask, jsonify, render_template_string, request, send_file
from yt_dlp import YoutubeDL

app = Flask(__name__)


@app.after_request
def add_cors(response):
    response.headers["Access-Control-Allow-Origin"] = "*"
    response.headers["Access-Control-Allow-Headers"] = "Content-Type"
    response.headers["Access-Control-Allow-Methods"] = "GET, POST, OPTIONS"
    return response

MAX_VIDEOS = int(os.environ.get("MAX_VIDEOS", "100"))
VIDEO_ID_RE = re.compile(r"^[A-Za-z0-9_-]{6,20}$")
JOBS = {}  # job_id -> {status, done, total, current, zip_path, error}

QUALITY_FORMATS = {
    "best": "bestvideo[ext=mp4]+bestaudio[ext=m4a]/best[ext=mp4]/best",
    "720": "bestvideo[height<=720][ext=mp4]+bestaudio[ext=m4a]/best[height<=720]",
    "480": "bestvideo[height<=480][ext=mp4]+bestaudio[ext=m4a]/best[height<=480]",
    "360": "bestvideo[height<=360][ext=mp4]+bestaudio[ext=m4a]/best[height<=360]",
    "audio": "bestaudio[ext=m4a]/bestaudio",
}


def is_youtube_url(url: str) -> bool:
    try:
        host = (urlparse(url).hostname or "").lower()
    except ValueError:
        return False
    return host in {
        "youtube.com", "www.youtube.com", "m.youtube.com",
        "music.youtube.com", "youtu.be",
    }


def fetch_playlist(url: str) -> dict:
    """List playlist videos without downloading (fast, flat extraction)."""
    opts = {"quiet": True, "no_warnings": True, "extract_flat": True,
            "skip_download": True}
    with YoutubeDL(opts) as ydl:
        info = ydl.extract_info(url, download=False)
    entries = [e for e in (info.get("entries") or []) if e][:MAX_VIDEOS]
    videos = []
    for entry in entries:
        video_id = entry.get("id")
        if not video_id:
            continue
        videos.append({
            "id": video_id,
            "title": entry.get("title") or video_id,
            "duration": entry.get("duration"),
            "thumbnail": f"https://i.ytimg.com/vi/{video_id}/mqdefault.jpg",
            "url": f"https://www.youtube.com/watch?v={video_id}",
        })
    if not videos and info.get("id"):
        # A single video link also works.
        videos.append({
            "id": info["id"],
            "title": info.get("title") or info["id"],
            "duration": info.get("duration"),
            "thumbnail": f"https://i.ytimg.com/vi/{info['id']}/mqdefault.jpg",
            "url": f"https://www.youtube.com/watch?v={info['id']}",
        })
    return {"title": info.get("title") or "Playlist",
            "count": len(videos), "videos": videos}


def download_video(video_id: str, quality: str, out_dir: str,
                   index: int | None = None) -> str:
    prefix = f"{index:02d} - " if index is not None else ""
    opts = {
        "quiet": True,
        "no_warnings": True,
        "format": QUALITY_FORMATS.get(quality, QUALITY_FORMATS["best"]),
        "outtmpl": os.path.join(out_dir, prefix + "%(title).80s.%(ext)s"),
        "merge_output_format": "mp4",
        "noplaylist": True,
    }
    url = f"https://www.youtube.com/watch?v={video_id}"
    with YoutubeDL(opts) as ydl:
        info = ydl.extract_info(url, download=True)
        return ydl.prepare_filename(info)


@app.post("/api/playlist")
def api_playlist():
    url = (request.get_json(silent=True) or {}).get("url", "").strip()
    if not is_youtube_url(url):
        return jsonify(error="Please paste a valid YouTube playlist link."), 400
    try:
        return jsonify(fetch_playlist(url))
    except Exception as exc:  # yt-dlp raises many error types
        return jsonify(error=f"Could not read that playlist: {exc}"), 502


@app.get("/download/<video_id>")
def download_one(video_id):
    if not VIDEO_ID_RE.match(video_id):
        return jsonify(error="Invalid video id."), 400
    quality = request.args.get("quality", "best")
    tmp = tempfile.mkdtemp(prefix="yt-dl-")
    try:
        path = download_video(video_id, quality, tmp)
    except Exception as exc:
        shutil.rmtree(tmp, ignore_errors=True)
        return jsonify(error=f"Download failed: {exc}"), 502

    @app.after_request
    def _cleanup(response):
        shutil.rmtree(tmp, ignore_errors=True)
        return response

    return send_file(path, as_attachment=True,
                     download_name=os.path.basename(path))


def run_job(job_id: str, url: str, quality: str):
    job = JOBS[job_id]
    tmp = tempfile.mkdtemp(prefix="yt-playlist-")
    try:
        playlist = fetch_playlist(url)
        videos = playlist["videos"]
        job.update(total=len(videos), title=playlist["title"])
        files = []
        for i, video in enumerate(videos, start=1):
            job["current"] = video["title"]
            try:
                files.append(download_video(video["id"], quality, tmp, i))
            except Exception:
                job["failed"] = job.get("failed", 0) + 1
            job["done"] = i
        if not files:
            raise RuntimeError("No videos could be downloaded.")
        zip_path = os.path.join(tmp, "playlist.zip")
        with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
            for path in files:
                zf.write(path, os.path.basename(path))
        job.update(status="done", zip_path=zip_path, tmp=tmp)
    except Exception as exc:
        job.update(status="error", error=str(exc))
        shutil.rmtree(tmp, ignore_errors=True)


@app.post("/api/download-all")
def api_download_all():
    data = request.get_json(silent=True) or {}
    url = data.get("url", "").strip()
    quality = data.get("quality", "best")
    if not is_youtube_url(url):
        return jsonify(error="Please paste a valid YouTube playlist link."), 400
    job_id = uuid.uuid4().hex[:12]
    JOBS[job_id] = {"status": "running", "done": 0, "total": 0,
                    "current": "", "failed": 0}
    threading.Thread(target=run_job, args=(job_id, url, quality),
                     daemon=True).start()
    return jsonify(job_id=job_id)


@app.get("/api/job/<job_id>")
def api_job(job_id):
    job = JOBS.get(job_id)
    if not job:
        return jsonify(error="Unknown job."), 404
    return jsonify({k: job.get(k) for k in
                    ("status", "done", "total", "current", "failed",
                     "title", "error")})


@app.get("/api/job/<job_id>/zip")
def api_job_zip(job_id):
    job = JOBS.get(job_id)
    if not job or job.get("status") != "done":
        return jsonify(error="ZIP is not ready yet."), 404
    name = re.sub(r"[^\w\- ]+", "", job.get("title") or "playlist").strip()
    return send_file(job["zip_path"], as_attachment=True,
                     download_name=f"{name or 'playlist'}.zip")


@app.get("/health")
def health():
    return jsonify(ok=True)


@app.get("/")
def index():
    return render_template_string(PAGE)


PAGE = r"""
<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>YT Playlist Downloader</title>
<style>
  body { font-family: system-ui, sans-serif; background:#0d1117; color:#e6edf3;
         margin:0; padding:24px; }
  .wrap { max-width: 860px; margin: 0 auto; }
  h1 { font-size: 30px; } .sub { color:#8b949e; }
  .card { background:#161b22; border:1px solid #30363d; border-radius:16px;
          padding:18px; margin:16px 0; }
  input[type=text] { width:100%; box-sizing:border-box; padding:12px;
    border-radius:10px; border:1px solid #30363d; background:#0d1117;
    color:#e6edf3; font-size:15px; }
  select, button { padding:11px 16px; border-radius:10px; font-size:15px;
    border:1px solid #30363d; background:#21262d; color:#e6edf3; cursor:pointer; }
  button.primary { background:#da3633; border-color:#da3633; color:white;
    font-weight:600; }
  button:disabled { opacity:.5; cursor:wait; }
  .row { display:flex; gap:10px; flex-wrap:wrap; margin-top:12px;
         align-items:center; }
  .video { display:flex; gap:14px; align-items:center; padding:10px 0;
           border-bottom:1px solid #21262d; }
  .video img { width:120px; border-radius:8px; }
  .video .meta { flex:1; } .dur { color:#8b949e; font-size:13px; }
  progress { width:100%; height:18px; }
  .err { color:#f85149; } .ok { color:#3fb950; }
</style>
</head>
<body>
<div class="wrap">
  <h1>🎬 YT Playlist Downloader</h1>
  <p class="sub">Paste a playlist link → see every video → download one,
     or all of them as a ZIP. Only download videos you own or have
     permission to download.</p>

  <div class="card">
    <input id="url" type="text"
      placeholder="https://www.youtube.com/playlist?list=...">
    <div class="row">
      <select id="quality">
        <option value="best">Best quality</option>
        <option value="720">720p</option>
        <option value="480">480p</option>
        <option value="360">360p (small)</option>
        <option value="audio">Audio only (m4a)</option>
      </select>
      <button class="primary" id="fetchBtn" onclick="fetchPlaylist()">
        🔍 Fetch playlist</button>
      <button id="allBtn" onclick="downloadAll()" disabled>
        ⬇️ Download all as ZIP</button>
    </div>
    <p id="status"></p>
    <progress id="bar" value="0" max="100" hidden></progress>
  </div>

  <div class="card" id="resultsCard" hidden>
    <h2 id="playlistTitle"></h2>
    <div id="videos"></div>
  </div>
</div>

<script>
const $ = id => document.getElementById(id);
let playlistUrl = '';

function fmtDuration(s) {
  if (!s) return '';
  const m = Math.floor(s / 60), sec = String(Math.floor(s % 60)).padStart(2,'0');
  return m >= 60 ? Math.floor(m/60) + ':' + String(m%60).padStart(2,'0') + ':' + sec
                 : m + ':' + sec;
}

async function fetchPlaylist() {
  playlistUrl = $('url').value.trim();
  $('status').textContent = 'Fetching playlist…';
  $('status').className = '';
  $('fetchBtn').disabled = true;
  try {
    const res = await fetch('/api/playlist', {
      method: 'POST', headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({url: playlistUrl})
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.error || 'Failed');
    $('playlistTitle').textContent = data.title + ' · ' + data.count + ' videos';
    $('videos').innerHTML = data.videos.map((v, i) => `
      <div class="video">
        <img src="${v.thumbnail}" alt="">
        <div class="meta">
          <div>${i+1}. ${v.title}</div>
          <div class="dur">${fmtDuration(v.duration)}</div>
        </div>
        <a href="/download/${v.id}?quality=${$('quality').value}">
          <button>⬇️ Download</button></a>
      </div>`).join('');
    $('resultsCard').hidden = false;
    $('allBtn').disabled = false;
    $('status').textContent = 'Playlist loaded ✓';
    $('status').className = 'ok';
  } catch (e) {
    $('status').textContent = e.message;
    $('status').className = 'err';
  } finally {
    $('fetchBtn').disabled = false;
  }
}

async function downloadAll() {
  $('allBtn').disabled = true;
  $('bar').hidden = false; $('bar').value = 0;
  $('status').textContent = 'Starting download…';
  const res = await fetch('/api/download-all', {
    method: 'POST', headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({url: playlistUrl, quality: $('quality').value})
  });
  const data = await res.json();
  if (!res.ok) { $('status').textContent = data.error; return; }
  const timer = setInterval(async () => {
    const job = await (await fetch('/api/job/' + data.job_id)).json();
    if (job.total) $('bar').value = 100 * job.done / job.total;
    $('status').textContent =
      `Downloading ${job.done}/${job.total}: ${job.current || ''}`;
    if (job.status === 'done') {
      clearInterval(timer);
      $('status').innerHTML = 'Done! <a style="color:#3fb950" href="/api/job/'
        + data.job_id + '/zip">⬇️ Download ZIP</a>'
        + (job.failed ? ` (${job.failed} failed)` : '');
      $('allBtn').disabled = false;
    } else if (job.status === 'error') {
      clearInterval(timer);
      $('status').textContent = 'Error: ' + job.error;
      $('status').className = 'err';
      $('allBtn').disabled = false;
    }
  }, 1500);
}
</script>
</body>
</html>
"""

if __name__ == "__main__":
    port = int(os.environ.get("PORT", "5000"))
    app.run(host="127.0.0.1", port=port, debug=False)
