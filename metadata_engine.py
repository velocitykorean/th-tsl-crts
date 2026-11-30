"""Channel-aware YouTube metadata builder.

Produces a clean, keyword-rich title, a description with real chapter
timestamps, recommended reading/watching, and a consistent brand block.
"""

import re

import config


def _fmt_timestamp(seconds):
    seconds = max(0, int(seconds or 0))
    hours, rem = divmod(seconds, 3600)
    minutes, secs = divmod(rem, 60)
    if hours:
        return f"{hours}:{minutes:02d}:{secs:02d}"
    return f"{minutes:02d}:{secs:02d}"


def _clean_topic(topic, brand):
    topic = (topic or "").strip()
    aliases = [brand, brand.split()[-1] if brand.split() else brand]
    for alias in aliases:
        for sep in (" on ", ": ", " - ", " — ", " "):
            prefix = alias + sep
            if topic.lower().startswith(prefix.lower()):
                topic = topic[len(prefix):].strip(" :-—")
                break
        else:
            continue
        break
    topic = re.sub(r"\s+", " ", topic).strip(" .:-—")
    return topic or brand


def _build_title(topic, brand, ep_num):
    clean = _clean_topic(topic, brand)
    suffix = f" | {brand} Explained (Ep. {ep_num:02d})"
    max_topic = 96 - len(suffix)
    if len(clean) > max_topic:
        clean = clean[:max_topic].rsplit(" ", 1)[0].rstrip(" ,:;.-—")
    return (clean + suffix)[:100]


def _build_tags(topic, brand):
    raw = list(getattr(config, "YOUTUBE_TAGS", []))
    raw += [brand, topic, getattr(config, "CHANNEL_NAME", "")]
    tags = []
    seen = set()
    for tag in raw:
        tag = re.sub(r"\s+", " ", str(tag or "")).strip()
        key = tag.lower()
        if not tag or key in seen:
            continue
        if len(tag) > 40:
            continue
        seen.add(key)
        tags.append(tag)
    # YouTube caps the tag field at 500 characters.
    total = 0
    kept = []
    for tag in tags:
        cost = len(tag) + 1
        if total + cost > 490:
            break
        kept.append(tag)
        total += cost
    return kept


def build_metadata(story, total_duration_sec, ep_num):
    brand = getattr(config, "BRAND_NAME", getattr(config, "CHANNEL_NAME", ""))
    topic = story.get("topic", "")
    clean_topic = _clean_topic(topic, brand)
    focus = (story.get("focus") or "").strip() or f"A rigorous inquiry into {clean_topic}."

    title = _build_title(topic, brand, ep_num)
    hashtags = getattr(config, "HASHTAGS", "").strip()

    lines = [
        f"Episode {ep_num:02d} — {clean_topic}",
        "",
        focus,
        "",
    ]
    if hashtags:
        lines += [hashtags, ""]

    quote = getattr(config, "SIGNATURE_QUOTE", "").strip()
    author = getattr(config, "SIGNATURE_AUTHOR", brand)
    if quote:
        lines += [f'"{quote}"', f"— {author}", ""]

    lines += ["────────────────────────────────────────", "CHAPTERS", ""]
    chapters = story.get("chapters") or []
    if chapters:
        for ch in chapters:
            lines.append(f"{_fmt_timestamp(ch.get('start_time', 0))}  {ch.get('title', 'Chapter')}")
    else:
        lines.append("00:00  Episode begins")
    lines += ["", f"Runtime: {_fmt_timestamp(total_duration_sec)}", ""]

    about = getattr(config, "ABOUT_TEXT", "").strip()
    if about:
        lines += ["────────────────────────────────────────", f"ABOUT {config.CHANNEL_NAME}", "", about, ""]

    resources = list(getattr(config, "RECOMMENDED_RESOURCES", []) or [])
    if resources:
        lines += ["FURTHER READING & SOURCES", ""]
        lines += [f"• {item}" for item in resources]
        lines += [""]

    lines += [
        f"Subscribe for new episodes: {config.CHANNEL_HANDLE}",
        "",
        "If this episode gave you a new way of seeing the subject, leave a comment with the idea you will carry with you.",
    ]

    description = "\n".join(lines)
    return {
        "title": title,
        "description": description[:4990],
        "tags": _build_tags(topic, brand),
        "categoryId": getattr(config, "YOUTUBE_CATEGORY_ID", "27"),
    }
