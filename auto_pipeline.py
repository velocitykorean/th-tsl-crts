"""Autonomous production pipeline: script -> voice -> thumbnail -> video -> publish.

Publishing rules:
- A new, unique episode is produced on every run.
- YouTube receives every episode by default (config.YOUTUBE_UPLOAD_DAYS).
- History is written exactly once, after the publish attempt, so every record
  contains its real YouTube URL and status.
"""

import argparse
import asyncio
import json
import os
import sys
from datetime import datetime

import glob

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
if sys.platform == "win32":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass

import config
from story_generator import generate_full_podcast_story, generate_metadata, load_history_topics
from tts_engine import generate_podcast_audio
from thumbnail_generator import generate_thumbnail
from video_composer import render_podcast_video


HISTORY_FILES = ("published_videos.json", "history.json")


def _load_history():
    for name in HISTORY_FILES:
        path = os.path.join(config.BASE_DIR, name)
        if os.path.exists(path):
            try:
                with open(path, "r", encoding="utf-8") as handle:
                    data = json.load(handle)
                if isinstance(data, list):
                    return data
            except Exception:
                continue
    return []


def next_episode_number():
    numbers = []
    for record in _load_history():
        try:
            numbers.append(int(record.get("episode", 0)))
        except Exception:
            continue
    return max(numbers, default=0) + 1


def save_episode_history(record):
    """Write one canonical record per produced video to all history files."""
    base_dir = config.BASE_DIR
    history = _load_history()

    key = record.get("video_file")
    replaced = False
    for index, existing in enumerate(history):
        if key and existing.get("video_file") == key:
            history[index] = record
            replaced = True
            break
    if not replaced:
        history.append(record)

    history.sort(key=lambda item: item.get("date", ""))

    for filename in HISTORY_FILES:
        path = os.path.join(base_dir, filename)
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(history, handle, indent=2, ensure_ascii=False)

    with open(os.path.join(base_dir, "history.js"), "w", encoding="utf-8") as handle:
        handle.write("// Daily Video History Log & Topic Registry\n")
        handle.write("const PODCAST_HISTORY = " + json.dumps(history, indent=2, ensure_ascii=False) + ";\n")
        handle.write("if (typeof module !== 'undefined' && module.exports) { module.exports = PODCAST_HISTORY; }\n")
        handle.write("if (typeof window !== 'undefined') { window.PODCAST_HISTORY = PODCAST_HISTORY; }\n")

    print(f"[History] Recorded episode #{record['episode']} ({record['video_file']}).")


def _preflight_youtube():
    from publish_youtube import validate_youtube_credentials

    validate_youtube_credentials()


def run_auto_pipeline(target_minutes=20.0, topic=None, dry_run=False, preview_seconds=None, force_publish=False):
    active_voice = getattr(config, "KOKORO_VOICE", config.VOICE_HOST1) if getattr(config, "TTS_ENGINE", "kokoro") == "kokoro" else config.VOICE_HOST1
    print("=" * 78)
    print(f"    [YOUTUBE BOT] {config.CHANNEL_NAME} ({config.CHANNEL_HANDLE})")
    print(f"    Target Duration: {target_minutes:.1f} minutes | Engine: {getattr(config, 'TTS_ENGINE', 'kokoro')} ({active_voice})")
    print("=" * 78)

    publishing = not dry_run and not preview_seconds
    upload_days = set(getattr(config, "YOUTUBE_UPLOAD_DAYS", range(7)))
    today = datetime.now().weekday()
    do_youtube = publishing and (today in upload_days or force_publish)
    do_facebook = publishing

    if do_youtube:
        _preflight_youtube()

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    past_topics = load_history_topics()
    ep_num = next_episode_number()

    # Step 1: fresh script
    print(f"\n[Step 1/4] Generating original discourse (Target: {target_minutes:.1f} mins)...")
    story = generate_full_podcast_story(target_minutes=target_minutes, topic=topic, ep_num=ep_num)

    dialogue = story["dialogue"]
    if preview_seconds:
        max_turns = max(2, int(preview_seconds / 20.0) + 1)
        dialogue = dialogue[:max_turns]
        story["chapters"] = [ch for ch in story["chapters"] if ch.get("start_turn", 0) < len(dialogue)]
        print(f"[Preview Mode] Sliced dialogue to first {len(dialogue)} turns for rapid preview.")

    # Step 2: narration + word-level timings
    print(f"\n[Step 2/4] Synthesizing voiceover ({active_voice})...")
    master_audio, subtitle_chunks, total_dur = asyncio.run(generate_podcast_audio(dialogue))

    for chapter in story["chapters"]:
        start_turn = chapter["start_turn"]
        chapter_time = 0.0
        for chunk in subtitle_chunks:
            if chunk.get("turn_idx") == start_turn:
                chapter_time = chunk["start"]
                break
        chapter["start_time"] = chapter_time

    # Step 3: metadata + thumbnail
    meta = generate_metadata(story["topic"], total_dur, story["chapters"], ep_num=ep_num, story=story)
    meta_path = os.path.join(config.OUTPUT_DIR, f"metadata_ep{ep_num}_{timestamp}.json")
    with open(meta_path, "w", encoding="utf-8") as handle:
        json.dump(meta, handle, indent=2, ensure_ascii=False)
    print(f"[Metadata] Saved episode metadata: {meta_path}")

    print("\n[Step 3/4] Generating YouTube thumbnail...")
    thumb_path = os.path.join(config.OUTPUT_DIR, f"thumb_ep{ep_num}_{timestamp}.jpg")
    portraits = sorted(glob.glob(os.path.join(config.IMAGES_DIR, "*.jpg")))
    if not portraits:
        portraits = [config.DEFAULT_IMAGE_PATH]
    base_image = portraits[(ep_num - 1) % len(portraits)]
    print(f"[Image Selection] Episode #{ep_num} portrait: {os.path.basename(base_image)}")

    generate_thumbnail(
        base_image,
        story["thumbnail_title_1"],
        story["thumbnail_title_2"],
        story["thumbnail_hook"],
        thumb_path,
        ep_number=ep_num,
    )

    # Step 4: render
    prefix = getattr(config, "VIDEO_FILE_PREFIX", "episode")
    video_path = os.path.join(config.OUTPUT_DIR, f"{prefix}_ep{ep_num}_{timestamp}.mp4")
    print("\n[Step 4/4] Rendering 1080p video...")
    render_podcast_video(
        master_audio,
        subtitle_chunks,
        video_path,
        fps=config.VIDEO_FPS,
        preview_seconds=preview_seconds,
        bg_image_path=base_image,
        title_text=meta["title"],
        ep_number=ep_num,
        chapters=story["chapters"],
    )

    record = {
        "episode": ep_num,
        "topic": story["topic"],
        "dialogue_hash": story.get("dialogue_hash"),
        "date": datetime.now().isoformat(),
        "duration_sec": round(total_dur, 2),
        "duration_min": round(total_dur / 60.0, 2),
        "video_file": os.path.basename(video_path),
        "thumbnail_file": os.path.basename(thumb_path),
        "metadata_file": os.path.basename(meta_path),
        "channel": config.CHANNEL_NAME,
        "handle": config.CHANNEL_HANDLE,
        "youtube_status": "skipped",
        "facebook_status": "skipped",
    }

    youtube_url = None
    facebook_url = None
    youtube_error = None

    if publishing:
        # YouTube first.
        if do_youtube:
            from publish_youtube import upload_to_youtube

            print(f"\n[Publishing] Uploading episode #{ep_num} to YouTube...")
            try:
                youtube_url = upload_to_youtube(video_path, thumb_path, meta, privacy="public")
                record["youtube_url"] = youtube_url
                record["youtube_status"] = "uploaded"
            except Exception as exc:
                youtube_error = exc
                record["youtube_status"] = "failed"
                record["youtube_error"] = str(exc)[:500]
                print(f"[Publishing] YouTube upload FAILED: {exc}")
        else:
            print(
                f"\n[YouTube Schedule] Today is {datetime.now().strftime('%A')} and YouTube is not enabled "
                f"for this day. Skipping YouTube (use --force-publish to override)."
            )

        # Facebook independently.
        if do_facebook:
            from publish_facebook import upload_video_facebook

            print("\n[Publishing] Uploading to Facebook...")
            try:
                facebook_url = upload_video_facebook(video_path, meta["title"], meta["description"])
                if facebook_url:
                    record["facebook_url"] = facebook_url
                    record["facebook_status"] = "uploaded"
                else:
                    record["facebook_status"] = "skipped"
            except Exception as exc:
                record["facebook_status"] = "failed"
                record["facebook_error"] = str(exc)[:500]
                print(f"[Publishing] Facebook upload failed: {exc}")

        save_episode_history(record)

    print("\n" + "=" * 78)
    print(f"       PIPELINE COMPLETE! Ep. #{ep_num} ({total_dur / 60:.1f} mins)")
    print(f"       Topic:          {story['topic']}")
    print(f"       Video File:     {video_path}")
    print(f"       Thumbnail:      {thumb_path}")
    print(f"       Metadata:       {meta_path}")
    if youtube_url:
        print(f"       YouTube:        {youtube_url}")
    elif youtube_error:
        print(f"       YouTube:        FAILED - {youtube_error}")
    if facebook_url:
        print(f"       Facebook:       {facebook_url}")
    print("=" * 78)

    if youtube_error:
        raise RuntimeError(f"Episode rendered but YouTube upload failed: {youtube_error}")
    return video_path


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=f"{config.CHANNEL_NAME} Automation Pipeline")
    parser.add_argument("--duration", type=float, default=20.0, help="Target duration in minutes (default: 20.0)")
    parser.add_argument("--topic", type=str, default=None, help="Custom topic override")
    parser.add_argument("--dry-run", action="store_true", help="Generate without uploading")
    parser.add_argument("--preview", type=float, default=None, help="Render preview seconds only (e.g. 30.0)")
    parser.add_argument("--force-publish", action="store_true", help="Publish even if today is not a configured upload day")
    args = parser.parse_args()

    run_auto_pipeline(
        target_minutes=args.duration,
        topic=args.topic,
        dry_run=args.dry_run,
        preview_seconds=args.preview,
        force_publish=args.force_publish,
    )
