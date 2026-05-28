"""
FastAPI + yt-dlp video URL extraction API.
Endpoint: GET /api/videos/{video_id}
Returns direct video URLs including HLS (m3u8) streams.
Uses browser cookies to avoid YouTube bot detection / blocks.
"""
import os
import tempfile
import logging
from typing import Optional, List, Dict, Any

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
import yt_dlp

logging.basicConfig(level=logging.INFO)
log = logging.getLogger("yt-api")

app = FastAPI(title="yt-dlp Video URL API", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# ---------------------------------------------------------------------------
# Cookie handling
# ---------------------------------------------------------------------------
# Render は ephemeral 環境なので、ブラウザを直接読むのではなく
# 1. 環境変数 YTDLP_COOKIES に Netscape 形式の cookies.txt を入れる(推奨)
# 2. もしくはローカル開発時のみ COOKIES_FROM_BROWSER=chrome 等を指定
# どちらかで YouTube のブロックを回避します。

COOKIES_ENV = "YTDLP_COOKIES"
COOKIES_BROWSER_ENV = "COOKIES_FROM_BROWSER"  # e.g. "chrome", "firefox", "edge"

_cookie_file_path: Optional[str] = None


def _prepare_cookie_file() -> Optional[str]:
    """環境変数の cookies.txt 文字列を一時ファイルに書き出す。"""
    global _cookie_file_path
    if _cookie_file_path and os.path.exists(_cookie_file_path):
        return _cookie_file_path
    raw = os.environ.get(COOKIES_ENV)
    if not raw:
        return None
    # 改行が \n エスケープで入っているケースもケア
    if "\\n" in raw and "\n" not in raw:
        raw = raw.replace("\\n", "\n")
    fd, path = tempfile.mkstemp(prefix="yt_cookies_", suffix=".txt")
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        if not raw.startswith("# Netscape"):
            f.write("# Netscape HTTP Cookie File\n")
        f.write(raw)
    _cookie_file_path = path
    log.info("Loaded cookies from env -> %s", path)
    return path


def _build_ydl_opts() -> Dict[str, Any]:
    opts: Dict[str, Any] = {
        "quiet": True,
        "no_warnings": True,
        "skip_download": True,
        "noplaylist": True,
        "youtube_include_dash_manifest": True,
        "youtube_include_hls_manifest": True,
        # 安定化のために android / web クライアントを併用
        "extractor_args": {
            "youtube": {
                "player_client": ["android", "web", "ios"],
            }
        },
        "http_headers": {
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/124.0.0.0 Safari/537.36"
            )
        },
    }
    cookie_file = _prepare_cookie_file()
    if cookie_file:
        opts["cookiefile"] = cookie_file
    else:
        browser = os.environ.get(COOKIES_BROWSER_ENV)
        if browser:
            # ローカル開発用: 例 "chrome", "firefox:profile_name"
            parts = browser.split(":")
            opts["cookiesfrombrowser"] = tuple(parts) if len(parts) > 1 else (parts[0],)
            log.info("Using cookies from browser: %s", browser)
    return opts


# ---------------------------------------------------------------------------
# Format serialization
# ---------------------------------------------------------------------------
def _serialize_format(f: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "format_id": f.get("format_id"),
        "ext": f.get("ext"),
        "protocol": f.get("protocol"),
        "url": f.get("url"),
        "width": f.get("width"),
        "height": f.get("height"),
        "fps": f.get("fps"),
        "tbr": f.get("tbr"),
        "vcodec": f.get("vcodec"),
        "acodec": f.get("acodec"),
        "format_note": f.get("format_note"),
        "is_hls": (f.get("protocol") or "").startswith("m3u8")
                  or (f.get("ext") == "m3u8"),
    }


def _pick_best(formats: List[Dict[str, Any]], predicate) -> Optional[Dict[str, Any]]:
    cands = [f for f in formats if predicate(f)]
    if not cands:
        return None
    cands.sort(key=lambda x: (x.get("height") or 0, x.get("tbr") or 0), reverse=True)
    return cands[0]


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------
@app.get("/")
def root():
    return {
        "ok": True,
        "service": "yt-dlp video URL API",
        "usage": "/api/videos/{video_id}",
    }


@app.get("/healthz")
def healthz():
    return {"ok": True}


@app.get("/api/videos/{video_id}")
def get_video(
    video_id: str,
    url: Optional[str] = Query(default=None, description="フルURLを直接渡したい場合"),
):
    """
    YouTube などの動画 ID から直接再生可能な URL を取得。
    レスポンスには通常の progressive URL と HLS (m3u8) URL の両方を含めます。
    """
    target = url or f"https://www.youtube.com/watch?v={video_id}"
    opts = _build_ydl_opts()

    try:
        with yt_dlp.YoutubeDL(opts) as ydl:
            info = ydl.extract_info(target, download=False)
    except yt_dlp.utils.DownloadError as e:
        msg = str(e)
        status = 403 if "Sign in" in msg or "bot" in msg.lower() else 502
        raise HTTPException(status_code=status, detail=f"yt-dlp error: {msg}")
    except Exception as e:  # noqa: BLE001
        raise HTTPException(status_code=500, detail=f"unexpected error: {e}")

    if not info:
        raise HTTPException(status_code=404, detail="No info returned")

    formats_raw: List[Dict[str, Any]] = info.get("formats") or []
    formats = [_serialize_format(f) for f in formats_raw if f.get("url")]

    # HLS (m3u8) 最良
    best_hls = _pick_best(formats, lambda f: f["is_hls"])
    # progressive (video+audio 同梱)
    best_progressive = _pick_best(
        formats,
        lambda f: not f["is_hls"]
        and f.get("vcodec") not in (None, "none")
        and f.get("acodec") not in (None, "none"),
    )
    # 映像のみ最良 / 音声のみ最良
    best_video_only = _pick_best(
        formats,
        lambda f: not f["is_hls"]
        and f.get("vcodec") not in (None, "none")
        and f.get("acodec") in (None, "none"),
    )
    best_audio_only = _pick_best(
        formats,
        lambda f: not f["is_hls"]
        and f.get("acodec") not in (None, "none")
        and f.get("vcodec") in (None, "none"),
    )

    return {
        "id": info.get("id"),
        "title": info.get("title"),
        "duration": info.get("duration"),
        "thumbnail": info.get("thumbnail"),
        "uploader": info.get("uploader"),
        "webpage_url": info.get("webpage_url"),
        "is_live": info.get("is_live", False),
        "stream_url": (best_progressive or best_hls or {}).get("url"),
        "hls_url": (best_hls or {}).get("url"),
        "best": {
            "progressive": best_progressive,
            "hls": best_hls,
            "video_only": best_video_only,
            "audio_only": best_audio_only,
        },
        "formats": formats,
    }
