import json
import os
import urllib.error
import urllib.parse
import urllib.request
from datetime import date

YOUTUBE_CHANNELS_URL = "https://www.googleapis.com/youtube/v3/channels"
YOUTUBE_PLAYLIST_ITEMS_URL = "https://www.googleapis.com/youtube/v3/playlistItems"

def _parse_channel_identifier(raw_identifier):
    value = (raw_identifier or "").strip()
    if not value:
        return None

    if "youtube.com/" in value or "youtu.be/" in value:
        parsed = urllib.parse.urlparse(value if "://" in value else f"https://{value}")
        path_parts = [part for part in parsed.path.split("/") if part]
        if path_parts:
            if path_parts[0].startswith("@"):
                value = path_parts[0]
            elif path_parts[0] == "channel" and len(path_parts) > 1:
                value = path_parts[1]
            else:
                value = path_parts[-1]

    if value.startswith("UC") and len(value) >= 20 and " " not in value:
        return {"id": value}

    handle = value if value.startswith("@") else f"@{value}"
    return {"forHandle": handle}

def fetch_youtube_channel_stats(raw_identifier, api_key=None, urlopen=urllib.request.urlopen):
    key = (api_key if api_key is not None else os.environ.get("YOUTUBE_API_KEY", "")).strip()
    if not key:
        return None, "YouTube Data API key is not configured in .env (YOUTUBE_API_KEY)."

    lookup_params = _parse_channel_identifier(raw_identifier)
    if not lookup_params:
        return None, "Please enter a YouTube @handle (e.g. @vogn505) or Channel ID."

    params = {
        "part": "snippet,statistics,contentDetails",
        "key": key,
        **lookup_params,
    }
    url = f"{YOUTUBE_CHANNELS_URL}?{urllib.parse.urlencode(params)}"

    try:
        with urlopen(url, timeout=10) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        try:
            err_body = json.loads(exc.read().decode("utf-8"))
            detail = err_body.get("error", {}).get("message", f"HTTP {exc.code}")
        except Exception:
            detail = f"HTTP {exc.code}"
        return None, f"YouTube API error: {detail}"
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
        return None, f"Could not reach YouTube Data API: {exc}"

    items = payload.get("items") or []
    if not items:
        return None, f"No public YouTube channel found for '{raw_identifier}'."

    channel = items[0]
    snippet = channel.get("snippet", {})
    stats = channel.get("statistics", {})
    uploads_playlist_id = (
        channel.get("contentDetails", {})
        .get("relatedPlaylists", {})
        .get("uploads", "")
    )

    return {
        "channel_id": channel.get("id", ""),
        "channel_title": snippet.get("title", ""),
        "custom_url": snippet.get("customUrl", ""),
        "subscriber_count": int(stats.get("subscriberCount", 0) or 0),
        "video_count": int(stats.get("videoCount", 0) or 0),
        "view_count": int(stats.get("viewCount", 0) or 0),
        "uploads_playlist_id": uploads_playlist_id,
    }, None

def fetch_recent_youtube_uploads(uploads_playlist_id, api_key=None, max_results=50, urlopen=urllib.request.urlopen):
    if not uploads_playlist_id:
        return [], None

    key = (api_key if api_key is not None else os.environ.get("YOUTUBE_API_KEY", "")).strip()
    if not key:
        return [], "YouTube Data API key is not configured."

    params = {
        "part": "snippet",
        "playlistId": uploads_playlist_id,
        "maxResults": min(50, max(1, int(max_results))),
        "key": key,
    }
    url = f"{YOUTUBE_PLAYLIST_ITEMS_URL}?{urllib.parse.urlencode(params)}"

    try:
        with urlopen(url, timeout=10) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except (urllib.error.HTTPError, urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
        return [], f"Could not fetch public uploads: {exc}"

    uploads = []
    for entry in payload.get("items") or []:
        snippet = entry.get("snippet") or {}
        title = (snippet.get("title") or "").strip()
        published_raw = (snippet.get("publishedAt") or "").strip()
        if not title or len(title) < 3 or title in ("Private video", "Deleted video"):
            continue
        published_date = None
        if len(published_raw) >= 10:
            try:
                published_date = date.fromisoformat(published_raw[:10])
            except ValueError:
                published_date = None
        if not published_date:
            continue
        uploads.append({
            "title": title[:255],
            "description": (snippet.get("description") or "").strip()[:500],
            "published_date": published_date,
        })

    return uploads, None
