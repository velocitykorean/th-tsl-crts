"""Audit the channel's uploads and find repeated uploads of the same episode.

The old pipeline accidentally uploaded the same script under several titles
and episode numbers. This tool groups uploads by a title fingerprint + duration
and can hide all but the best-performing copy.

Default is a dry run. Pass --apply to set duplicate copies to private
(reversible; nothing is deleted).
"""

import argparse
import re
import sys

import config
from publish_youtube import _youtube_client


def _fingerprint(title, duration):
    text = (title or "").lower()
    text = re.sub(r"\(ep\.?\s*\d+\)", "", text)
    text = re.sub(r"\|\s*ep\.?\s*\d+", "", text)
    text = re.sub(r"\|\s*(sigmund freud|karl marx|nikola tesla|friedrich nietzsche) explained.*$", "", text)
    text = re.sub(r"\|\s*full 20-minute documentary.*$", "", text)
    text = re.sub(r"[^a-z0-9]+", " ", text).strip()
    return text, duration


def _list_uploads():
    youtube = _youtube_client()
    channel = youtube.channels().list(part="contentDetails", mine=True).execute()["items"][0]
    uploads = channel["contentDetails"]["relatedPlaylists"]["uploads"]
    items = []
    page_token = None
    while True:
        response = youtube.playlistItems().list(
            part="snippet,contentDetails", playlistId=uploads, maxResults=50, pageToken=page_token
        ).execute()
        items.extend(response.get("items", []))
        page_token = response.get("nextPageToken")
        if not page_token:
            break

    videos = []
    ids = [item["contentDetails"]["videoId"] for item in items]
    for start in range(0, len(ids), 50):
        response = youtube.videos().list(
            part="snippet,status,statistics,contentDetails", id=",".join(ids[start:start + 50])
        ).execute()
        videos.extend(response.get("items", []))
    return youtube, videos


def _duration_seconds(iso):
    import re as _re

    match = _re.match(r"PT(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", iso or "")
    if not match:
        return 0
    hours, minutes, seconds = (int(part or 0) for part in match.groups())
    return hours * 3600 + minutes * 60 + seconds


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--apply", action="store_true", help="Set duplicate copies to private")
    args = parser.parse_args()

    youtube, videos = _list_uploads()
    groups = {}
    for video in videos:
        if video["status"]["privacyStatus"] == "private":
            continue
        key = _fingerprint(video["snippet"]["title"], _duration_seconds(video["contentDetails"]["duration"]))
        groups.setdefault(key, []).append(video)

    duplicates = []
    for key, group in groups.items():
        if len(group) < 2:
            continue
        group.sort(key=lambda v: int(v.get("statistics", {}).get("viewCount", 0)), reverse=True)
        keeper = group[0]
        print("\n" + "=" * 100)
        print(f"KEEP: {keeper['snippet']['publishedAt'][:10]} | views={keeper.get('statistics', {}).get('viewCount', 0):>5} | {keeper['snippet']['title']}")
        for video in group[1:]:
            duplicates.append(video)
            print(f"HIDE: {video['snippet']['publishedAt'][:10]} | views={video.get('statistics', {}).get('viewCount', 0):>5} | {video['snippet']['title']}")

    print(f"\nTotal duplicate uploads found: {len(duplicates)}")

    if args.apply and duplicates:
        for video in duplicates:
            youtube.videos().update(
                part="status",
                body={"id": video["id"], "status": {"privacyStatus": "private"}},
            ).execute()
            print(f"[Hidden] {video['id']} - {video['snippet']['title'][:80]}")
        print("Done. Duplicates are now private; the best-performing copy of each episode remains public.")
    elif duplicates:
        print("Dry run only. Re-run with --apply to make these copies private.")


if __name__ == "__main__":
    main()
