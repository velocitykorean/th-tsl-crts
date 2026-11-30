"""One-time / on-demand cleanup for the episode history files.

Fixes the historical double-write bug:
- removes duplicate records created by saving before *and* after publishing
- merges the real YouTube/Facebook URLs into the surviving record
- renumbers episodes in production order so episode numbers are unique

Usage: python clean_history.py [--no-renumber]
"""

import argparse
import json
import os
import sys

import config

HISTORY_FILES = ("published_videos.json", "history.json")


def _record_key(record):
    return (
        record.get("video_file")
        or f"{record.get('date', '')}|{record.get('episode', '')}|{record.get('topic', '')}"
    )


def _load_all():
    records = {}
    for filename in HISTORY_FILES:
        path = os.path.join(config.BASE_DIR, filename)
        if not os.path.exists(path):
            continue
        try:
            with open(path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
        except Exception as exc:
            print(f"[CleanHistory] Could not read {filename}: {exc}")
            continue
        if not isinstance(data, list):
            continue
        for record in data:
            if not isinstance(record, dict):
                continue
            key = _record_key(record)
            if key not in records:
                records[key] = dict(record)
                continue
            merged = records[key]
            # Prefer real publish metadata over a pre-publish copy.
            for field in ("youtube_url", "facebook_url", "dialogue_hash", "duration_sec", "duration_min"):
                if record.get(field) and not merged.get(field):
                    merged[field] = record[field]
            if record.get("youtube_status") == "uploaded":
                merged["youtube_status"] = "uploaded"
                merged["youtube_error"] = ""
    return list(records.values())


def _write(records):
    for filename in HISTORY_FILES:
        with open(os.path.join(config.BASE_DIR, filename), "w", encoding="utf-8") as handle:
            json.dump(records, handle, indent=2, ensure_ascii=False)
    with open(os.path.join(config.BASE_DIR, "history.js"), "w", encoding="utf-8") as handle:
        handle.write("// Daily Video History Log & Topic Registry\n")
        handle.write("const PODCAST_HISTORY = " + json.dumps(records, indent=2, ensure_ascii=False) + ";\n")
        handle.write("if (typeof module !== 'undefined' && module.exports) { module.exports = PODCAST_HISTORY; }\n")
        handle.write("if (typeof window !== 'undefined') { window.PODCAST_HISTORY = PODCAST_HISTORY; }\n")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--renumber", action="store_true", help="Renumber episodes in production order")
    args = parser.parse_args()

    records = _load_all()
    records.sort(key=lambda item: item.get("date", ""))

    if args.renumber:
        for index, record in enumerate(records, start=1):
            if record.get("episode") != index:
                record.setdefault("legacy_episode", record.get("episode"))
                record["episode"] = index

    _write(records)
    print(f"[CleanHistory] Wrote {len(records)} unique records to {', '.join(HISTORY_FILES)}, history.js.")
    print(f"[CleanHistory] Next episode number: {max((int(r.get('episode', 0)) for r in records), default=0) + 1}")


if __name__ == "__main__":
    main()
