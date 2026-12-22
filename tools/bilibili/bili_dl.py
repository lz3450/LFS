#!/usr/bin/env python3
"""Download a Bilibili video as a widely playable MP4 on Windows or Linux.

Examples:
    python bili_dl.py BV1zZrCBoEie
    python bili_dl.py "https://www.bilibili.com/video/BV1zZrCBoEie" --cookies-from-browser firefox
    python bili_dl.py BV1zZrCBoEie --cookies cookies.txt --output-dir ./videos
    python bili_dl.py BV1zZrCBoEie --cookies-from-browser firefox --list-formats

Only download videos you are allowed to save, and use the result for personal
use. Login-only or paid videos are fetched with the user's own authorized
session; the script does not bypass DRM or account entitlements.
"""

from __future__ import annotations

import argparse
import importlib.util
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Optional, Sequence


BV_PATTERN = re.compile(r"(?i)(BV[0-9A-Za-z]{10})")

# Dependencies pre-installed in this workspace. A normal installation via
# requirements.txt works without this directory.
BUNDLED_DEPS = Path(__file__).resolve().parent / ".tools" / "bilibili-download" / "packages"


def normalize_bv(value: str) -> str:
    """Accept a raw BV number or a Bilibili URL and return its canonical BV."""
    match = BV_PATTERN.search(value.strip())
    if not match:
        raise argparse.ArgumentTypeError(f"not a valid Bilibili BV number: {value!r}")
    return "BV" + match.group(1)[2:]


def build_format(max_height: int) -> str:
    """Prefer H.264 + AAC (the most compatible MP4 combination).

    Filters are tried left to right. Lower-priority fallbacks make the script
    work when a video offers only muxed formats or another codec.
    """
    limit = f"[height<={max_height}]"
    return "/".join(
        [
            f"bv*[vcodec^=avc1][ext=mp4]{limit}+ba[acodec^=mp4a][ext=m4a]",
            f"bv*[vcodec^=avc1]{limit}+ba[acodec^=mp4a]",
            f"bv*[ext=mp4]{limit}+ba[ext=m4a]",
            f"b[ext=mp4]{limit}",
            f"b{limit}",
        ]
    )


def find_ffmpeg() -> Optional[Path]:
    """Return a packaged FFmpeg binary if available, then fall back to PATH."""
    try:
        import imageio_ffmpeg

        candidate = Path(imageio_ffmpeg.get_ffmpeg_exe())
        if candidate.is_file():
            return candidate
    except Exception:
        pass

    from_path = shutil.which("ffmpeg")
    return Path(from_path) if from_path else None


def make_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Download one Bilibili video as a standard MP4 (Windows/Linux).",
        epilog=(
            "Authentication is optional for public videos. For higher quality, login-only "
            "or paid videos, use --cookies-from-browser (e.g. firefox) or --cookies with a "
            "Netscape-format cookies.txt exported from an authorized account. "
            "Never share your cookies or account password with anyone."
        ),
    )
    parser.add_argument("bv", type=normalize_bv, help="BV number or Bilibili video URL")
    parser.add_argument(
        "-o",
        "--output-dir",
        type=Path,
        default=Path("downloads"),
        help="destination directory (default: ./downloads)",
    )
    parser.add_argument(
        "--max-height",
        type=int,
        default=1080,
        help="maximum vertical resolution to consider (default: 1080)",
    )
    auth = parser.add_mutually_exclusive_group()
    auth.add_argument(
        "--cookies",
        "--cookies-file",
        dest="cookies",
        type=Path,
        metavar="FILE",
        help="Netscape-format cookies.txt (most portable between Windows and Linux)",
    )
    auth.add_argument(
        "--cookies-from-browser",
        "--browser",
        dest="cookies_from_browser",
        metavar="BROWSER",
        help="read cookies from a local browser, e.g. firefox, chrome, edge",
    )
    parser.add_argument(
        "--list-formats",
        action="store_true",
        help="list available formats (including those unlocked by the login) and exit",
    )
    parser.add_argument(
        "--workers",
        type=int,
        default=4,
        metavar="N",
        help="parallel fragment downloads, 1-16 (default: 4)",
    )
    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = make_parser()
    args = parser.parse_args(argv)

    if args.max_height <= 0:
        parser.error("--max-height must be a positive number")
    if not 1 <= args.workers <= 16:
        parser.error("--workers must be between 1 and 16")

    if BUNDLED_DEPS.is_dir() and str(BUNDLED_DEPS) not in sys.path:
        sys.path.insert(0, str(BUNDLED_DEPS))
    if importlib.util.find_spec("yt_dlp") is None:
        requirements = Path(__file__).resolve().with_name("requirements.txt")
        print(
            "yt-dlp is not installed. Install the dependencies first:\n"
            f'  "{sys.executable}" -m pip install -r "{requirements}"',
            file=sys.stderr,
        )
        return 2

    cookie_args: list[str] = []
    if args.cookies is not None:
        cookie_file = args.cookies.expanduser().resolve()
        if not cookie_file.is_file():
            parser.error(f"cookie file not found: {cookie_file}")
        cookie_args = ["--cookies", str(cookie_file)]
    elif args.cookies_from_browser:
        cookie_args = ["--cookies-from-browser", args.cookies_from_browser]

    cmd = [
        sys.executable,
        "-m",
        "yt_dlp",
        "--no-playlist",
        *cookie_args,
    ]

    if args.list_formats:
        cmd.extend(["-F", f"https://www.bilibili.com/video/{args.bv}/"])
    else:
        output_dir = args.output_dir.expanduser().resolve()
        try:
            output_dir.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            print(f"Cannot create output directory {output_dir}: {exc}", file=sys.stderr)
            return 2

        ffmpeg = find_ffmpeg()
        if ffmpeg is None:
            print(
                "FFmpeg was not found. Install it with `pip install imageio-ffmpeg` "
                "or install FFmpeg and add it to PATH.",
                file=sys.stderr,
            )
            return 2

        if not cookie_args:
            print(
                "Note: no login cookies supplied. Some qualities and paid/login-only "
                "videos may only be available as a preview.",
                flush=True,
            )

        cmd.extend(
            [
                "--newline",
                "--progress-delta",
                "15",
                "--retries",
                "20",
                "--fragment-retries",
                "20",
                "--concurrent-fragments",
                str(args.workers),
                "--ffmpeg-location",
                str(ffmpeg),
                "--windows-filenames",
                "--merge-output-format",
                "mp4",
                "-f",
                build_format(args.max_height),
                "-P",
                str(output_dir),
                "-o",
                "%(title).150s [%(id)s].%(ext)s",
                f"https://www.bilibili.com/video/{args.bv}/",
            ]
        )

    # Make sure the child process can also see the workspace-local dependencies.
    env = os.environ.copy()
    env["PYTHONIOENCODING"] = "utf-8"
    if BUNDLED_DEPS.is_dir():
        old_pythonpath = env.get("PYTHONPATH")
        env["PYTHONPATH"] = (
            str(BUNDLED_DEPS) + (os.pathsep + old_pythonpath if old_pythonpath else "")
        )

    try:
        return subprocess.run(cmd, env=env, check=False).returncode
    except KeyboardInterrupt:
        return 130
    except OSError as exc:
        print(f"Failed to start yt-dlp: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
