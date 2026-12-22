#!/usr/bin/env python3
"""Download a whole YouTube playlist from the command line.

The simple idea, modernised: pytube breaks whenever YouTube changes
its player, so this uses yt-dlp (actively maintained) instead.

Usage:
    python reel.py "https://www.youtube.com/playlist?list=..."
    python reel.py "<playlist url>" 720      # quality: best/720/480/360/audio

Only download videos you own or have permission to download.
"""

import os
import sys

from yt_dlp import YoutubeDL

FORMATS = {
    "best": "bestvideo[ext=mp4]+bestaudio[ext=m4a]/best[ext=mp4]/best",
    "720": "bestvideo[height<=720][ext=mp4]+bestaudio[ext=m4a]/best[height<=720]",
    "480": "bestvideo[height<=480][ext=mp4]+bestaudio[ext=m4a]/best[height<=480]",
    "360": "bestvideo[height<=360][ext=mp4]+bestaudio[ext=m4a]/best[height<=360]",
    "audio": "bestaudio[ext=m4a]/bestaudio",
}


def main() -> None:
    if len(sys.argv) < 2:
        print(__doc__)
        raise SystemExit(1)
    url = sys.argv[1]
    quality = sys.argv[2] if len(sys.argv) > 2 else "best"
    out_dir = os.path.join(os.getcwd(), "downloads")
    os.makedirs(out_dir, exist_ok=True)

    opts = {
        "format": FORMATS.get(quality, FORMATS["best"]),
        "outtmpl": os.path.join(
            out_dir, "%(playlist_index)02d - %(title).80s.%(ext)s"),
        "merge_output_format": "mp4",
        "ignoreerrors": True,  # skip unavailable videos, keep going
    }
    with YoutubeDL(opts) as ydl:
        ydl.download([url])
    print(f"\nDone! Videos saved in {out_dir}")


if __name__ == "__main__":
    main()
