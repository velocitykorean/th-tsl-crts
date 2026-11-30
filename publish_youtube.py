"""YouTube uploader with credential validation, retries, and playlist support."""

import json
import os
import sys
import time

import config

if sys.platform == "win32":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass


_CACHED_CREDENTIALS = None
_CACHED_CHANNEL = None


def _token_candidates():
    yield "env:YOUTUBE_TOKEN_JSON"
    yield os.path.join(config.BASE_DIR, "token.json")
    fallback = os.environ.get("YOUTUBE_TOKEN_FILE", "")
    if fallback:
        yield fallback
    yield os.path.join(
        os.path.expanduser("~"),
        "Downloads",
        "kreggscode",
        "open code",
        "bots",
        "youtube refresh tokens bot",
        f"token_{config.CHANNEL_NAME.title()}.json",
    )
    # Legacy machine-specific fallback (only used for local runs).
    yield r"C:\Users\kreg9\Downloads\kreggscode\open code\bots\youtube refresh tokens bot\token_" + config.CHANNEL_NAME.title() + ".json"


def _load_token_data():
    for candidate in _token_candidates():
        try:
            if candidate.startswith("env:"):
                raw = os.environ.get(candidate.split(":", 1)[1], "")
                if raw.strip():
                    return json.loads(raw)
            elif os.path.exists(candidate):
                with open(candidate, "r", encoding="utf-8") as handle:
                    return json.load(handle)
        except Exception:
            continue
    return None


def get_youtube_credentials(force_refresh=False):
    """Build refreshed OAuth2 credentials from the environment or token file."""
    global _CACHED_CREDENTIALS
    if _CACHED_CREDENTIALS is not None and not force_refresh:
        return _CACHED_CREDENTIALS

    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials

    token_data = _load_token_data()
    if not token_data or not token_data.get("refresh_token"):
        raise RuntimeError(
            "No YouTube refresh token found. Set the YOUTUBE_TOKEN_JSON secret "
            "or place token.json in the repository root."
        )

    creds = Credentials(
        None,
        refresh_token=token_data["refresh_token"],
        token_uri=token_data.get("token_uri", "https://oauth2.googleapis.com/token"),
        client_id=token_data.get("client_id"),
        client_secret=token_data.get("client_secret"),
        scopes=["https://www.googleapis.com/auth/youtube"],
    )
    try:
        creds.refresh(Request())
    except Exception as exc:
        raise RuntimeError(f"Could not refresh the YouTube OAuth token: {exc}") from exc

    _CACHED_CREDENTIALS = creds
    return creds


def _youtube_client():
    from googleapiclient.discovery import build

    return build("youtube", "v3", credentials=get_youtube_credentials(), cache_discovery=False)


def validate_youtube_credentials():
    """Fail fast if the token is dead or belongs to the wrong channel."""
    global _CACHED_CHANNEL
    if _CACHED_CHANNEL:
        return _CACHED_CHANNEL

    youtube = _youtube_client()
    response = youtube.channels().list(part="snippet,statistics", mine=True).execute()
    items = response.get("items") or []
    if not items:
        raise RuntimeError("YouTube token is valid but no channel is attached to it.")
    channel = items[0]
    expected = getattr(config, "YOUTUBE_CHANNEL_ID", "")
    if expected and channel["id"] != expected:
        raise RuntimeError(
            f"YouTube token belongs to '{channel['snippet']['title']}' ({channel['id']}), "
            f"but this repository is configured for channel {expected}. Refusing to upload."
        )

    stats = channel.get("statistics", {})
    print(
        f"[YouTube] Authenticated as '{channel['snippet']['title']}' "
        f"({channel['id']}) | subscribers={stats.get('subscriberCount', 'hidden')} "
        f"| videos={stats.get('videoCount', '?')}"
    )
    _CACHED_CHANNEL = channel
    return channel


def _is_retryable(exc):
    text = str(exc)
    return any(code in text for code in ("401", "500", "502", "503", "504", "429", "timed out", "Timeout", "Connection"))


def _ensure_playlist(youtube, video_id):
    playlist_title = getattr(config, "YOUTUBE_PLAYLIST_TITLE", "").strip()
    if not playlist_title:
        return None
    try:
        playlists = youtube.playlists().list(part="id,snippet", mine=True, maxResults=50).execute()
        playlist = next(
            (
                item for item in playlists.get("items", [])
                if item["snippet"]["title"].strip().lower() == playlist_title.lower()
            ),
            None,
        )
        if playlist is None:
            playlist = youtube.playlists().insert(
                part="snippet,status",
                body={
                    "snippet": {"title": playlist_title, "description": f"Full episodes from {config.CHANNEL_NAME}."},
                    "status": {"privacyStatus": "public"},
                },
            ).execute()
            print(f"[YouTube] Created playlist: {playlist_title}")

        youtube.playlistItems().insert(
            part="snippet",
            body={
                "snippet": {
                    "playlistId": playlist["id"],
                    "resourceId": {"kind": "youtube#video", "videoId": video_id},
                }
            },
        ).execute()
        print(f"[YouTube] Added video to playlist: {playlist_title}")
        return playlist["id"]
    except Exception as exc:
        print(f"[YouTube] Playlist step skipped: {exc}")
        return None


def upload_to_youtube(video_path, thumbnail_path, metadata, privacy="public", max_retries=3):
    """Upload a video, set its thumbnail, and add it to the channel playlist.

    Raises RuntimeError if the upload cannot be completed so the workflow turns
    red instead of silently pretending a video was published.
    """
    from googleapiclient.errors import HttpError
    from googleapiclient.http import MediaFileUpload

    validate_youtube_credentials()

    title = (metadata.get("title") or f"{config.CHANNEL_NAME} Episode")[:100]
    description = (metadata.get("description") or "")[:5000]
    tags = metadata.get("tags") or []
    category_id = str(metadata.get("categoryId") or getattr(config, "YOUTUBE_CATEGORY_ID", "27"))

    body = {
        "snippet": {
            "title": title,
            "description": description,
            "tags": tags,
            "categoryId": category_id,
            "defaultLanguage": "en",
            "defaultAudioLanguage": "en",
        },
        "status": {
            "privacyStatus": privacy,
            "selfDeclaredMadeForKids": False,
            "license": "youtube",
            "embeddable": True,
            "publicStatsViewable": True,
        },
    }

    file_size = os.path.getsize(video_path)
    last_error = None

    for attempt in range(1, max_retries + 1):
        try:
            youtube = _youtube_client()
            print(f"\n[YouTube] Uploading '{title[:70]}...' ({file_size / (1024 * 1024):.1f} MB, {privacy})")
            print(f"[YouTube] Attempt {attempt}/{max_retries}")
            media = MediaFileUpload(video_path, chunksize=8 * 1024 * 1024, resumable=True)
            request = youtube.videos().insert(part="snippet,status", body=body, media_body=media)

            response = None
            while response is None:
                status, response = request.next_chunk()
                if status:
                    print(f"  [YouTube Progress] {int(status.progress() * 100)}% uploaded...")

            video_id = response.get("id")
            if not video_id:
                raise RuntimeError(f"YouTube returned no video id: {response}")
            video_url = f"https://youtu.be/{video_id}"
            print(f"[YouTube] SUCCESS! Video live at: {video_url}")

            if thumbnail_path and os.path.exists(thumbnail_path):
                try:
                    youtube.thumbnails().set(
                        videoId=video_id,
                        media_body=MediaFileUpload(thumbnail_path),
                    ).execute()
                    print("[YouTube] Custom thumbnail set successfully.")
                except Exception as exc:
                    print(f"[YouTube] Warning: could not set thumbnail: {exc}")

            _ensure_playlist(youtube, video_id)
            return video_url

        except Exception as exc:
            last_error = exc
            # A stale access token can be refreshed and retried.
            try:
                get_youtube_credentials(force_refresh=True)
            except Exception:
                pass
            if attempt < max_retries and _is_retryable(exc):
                wait = 5 * attempt
                print(f"[YouTube] Upload attempt {attempt} failed ({exc}); retrying in {wait}s...")
                time.sleep(wait)
                continue
            break

    raise RuntimeError(f"YouTube upload failed after {max_retries} attempts: {last_error}")
