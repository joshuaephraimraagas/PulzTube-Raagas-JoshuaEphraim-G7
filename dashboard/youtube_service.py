import json
import os
import urllib.error
import urllib.parse
import urllib.request


YOUTUBE_CHANNELS_URL = "https://www.googleapis.com/youtube/v3/channels"


def _parse_channel_identifier(raw_identifier):
    """
    Normalize a YouTube handle, channel ID, or channel URL into a query parameter dict
    for the YouTube Data API v3 `channels` endpoint.
    """
    value = (raw_identifier or "").strip()
    if not value:
        return None

    # Handle full YouTube URLs such as https://www.youtube.com/@handle or /channel/UC...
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

    # Channel IDs start with UC and are 24 characters
    if value.startswith("UC") and len(value) >= 20 and " " not in value:
        return {"id": value}

    handle = value if value.startswith("@") else f"@{value}"
    return {"forHandle": handle}


def fetch_youtube_channel_stats(raw_identifier, api_key=None, urlopen=urllib.request.urlopen):
    """
    Fetch public YouTube channel statistics (subscribers, videos, views) via YouTube Data API v3.
    Returns (data_dict, error_message).
    """
    key = (api_key if api_key is not None else os.environ.get("YOUTUBE_API_KEY", "")).strip()
    if not key:
        return None, "YouTube Data API key is not configured in .env (YOUTUBE_API_KEY)."

    lookup_params = _parse_channel_identifier(raw_identifier)
    if not lookup_params:
        return None, "Please enter a YouTube @handle (e.g. @vogn505) or Channel ID."

    params = {
        "part": "snippet,statistics",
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

    return {
        "channel_id": channel.get("id", ""),
        "channel_title": snippet.get("title", ""),
        "custom_url": snippet.get("customUrl", ""),
        "subscriber_count": int(stats.get("subscriberCount", 0) or 0),
        "video_count": int(stats.get("videoCount", 0) or 0),
        "view_count": int(stats.get("viewCount", 0) or 0),
    }, None
