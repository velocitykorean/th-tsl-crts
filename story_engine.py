"""Shared, duplicate-safe episode generation engine.

The engine builds an episode in two stages:

1. Pick a genuinely new topic (from the channel curriculum first, then from
   the AI topic planner once the curriculum is exhausted).
2. Write the narration act-by-act in small JSON calls, then verify the final
   script against every dialogue fingerprint already in the history files.

Nothing here ever falls back to a previously published script. If a fresh,
unique episode cannot be produced, the pipeline fails loudly instead of
silently re-uploading an old video.
"""

import hashlib
import json
import os
import re
import time

import requests

import config


class AIContentFilterError(RuntimeError):
    """Raised when the model provider rejects a prompt/output on safety grounds."""


# ---------------------------------------------------------------------------
# Text fingerprints
# ---------------------------------------------------------------------------

def normalize_turn_text(text):
    """Normalize turn text for duplicate detection."""
    return re.sub(r"[^a-z0-9\s]", "", (text or "").lower()).strip()


def normalize_topic(topic):
    """Normalize a topic so punctuation/case differences cannot hide a repeat."""
    return re.sub(r"[^a-z0-9\s]", "", (topic or "").lower()).strip()


def dialogue_fingerprint(dialogue):
    """Stable hash of a dialogue's normalized texts (order-independent)."""
    norm = sorted(normalize_turn_text(t.get("text", "")) for t in dialogue or [])
    norm = [t for t in norm if t]
    return hashlib.sha256("\n".join(norm).encode("utf-8")).hexdigest()


# ---------------------------------------------------------------------------
# AI transport
# ---------------------------------------------------------------------------

def _endpoint():
    return getattr(config, "POLLINATIONS_ENDPOINT", None) or "https://text.pollinations.ai/"


def _model():
    return getattr(config, "POLLINATIONS_MODEL", None) or "openai/gpt-5.4-nano"


def _api_key():
    return os.environ.get("POLLINATIONS_API_KEY") or getattr(config, "POLLINATIONS_API_KEY", "") or ""


def _chat(prompt, temperature=0.9, max_tokens=2400, retries=4):
    """Small, retrying chat call. Raises on persistent failure."""
    headers = {"Content-Type": "application/json"}
    key = _api_key()
    if key:
        headers["Authorization"] = f"Bearer {key}"

    payload = {
        "model": _model(),
        "messages": [{"role": "user", "content": prompt}],
        "temperature": max(0.0, min(1.15, temperature)),
        "max_tokens": max_tokens,
    }

    last_error = None
    for attempt in range(retries):
        try:
            r = requests.post(_endpoint(), json=payload, headers=headers, timeout=120)
            if r.status_code == 200:
                try:
                    data = r.json()
                except Exception:
                    data = r.text
                if isinstance(data, str) and data.strip():
                    return data
                if isinstance(data, dict) and data.get("choices"):
                    return data["choices"][0]["message"]["content"]
                if isinstance(data, dict) and isinstance(data.get("dialogue"), list):
                    return json.dumps(data["dialogue"])
                if isinstance(data, list):
                    return json.dumps(data)
                raise RuntimeError("AI returned an unrecognized response shape")
            last_error = f"AI HTTP {r.status_code}: {(r.text or '')[:240]}"
            lowered = (r.text or "").lower()
            if r.status_code in (400, 422) and (
                "content management" in lowered or "content policy" in lowered or "filtered" in lowered
            ):
                raise AIContentFilterError(last_error)
            if r.status_code not in (408, 425, 429, 500, 502, 503, 504):
                raise RuntimeError(last_error)
        except requests.RequestException as exc:
            last_error = f"AI network error: {exc}"
        if attempt < retries - 1:
            time.sleep(3 * (attempt + 1))
    raise RuntimeError(last_error or "AI request failed")


def _sanitize_prompt_text(text):
    """Soften terms that some providers over-aggressively flag as unsafe."""
    replacements = {
        "fetishism": "commodity mystique",
        "fetish": "mystique",
        "sexual": "intimate",
        "sexuality": "intimate life",
        "murder": "destruction",
        "suicide": "self-destruction",
        "blood": "sacrifice",
        "vampire": "parasitic force",
    }
    cleaned = text or ""
    for bad, good in replacements.items():
        cleaned = re.sub(bad, good, cleaned, flags=re.I)
    return cleaned


def _chat_secondary(prompt, temperature=0.72, max_tokens=2200):
    """Fallback provider used when the primary endpoint trips a content filter."""
    headers = {"Content-Type": "application/json"}
    key = _api_key()
    if key:
        headers["Authorization"] = f"Bearer {key}"
    payload = {
        "messages": [{"role": "user", "content": prompt}],
        "jsonMode": True,
    }
    last_error = None
    for attempt in range(3):
        try:
            r = requests.post("https://text.pollinations.ai/", json=payload, headers=headers, timeout=120)
            if r.status_code == 200:
                try:
                    data = r.json()
                except Exception:
                    data = r.text
                if isinstance(data, str) and data.strip():
                    return data
                if isinstance(data, dict) and data.get("choices"):
                    return data["choices"][0]["message"]["content"]
                if isinstance(data, dict) and isinstance(data.get("dialogue"), list):
                    return json.dumps(data["dialogue"])
                if isinstance(data, list):
                    return json.dumps(data)
            last_error = f"Fallback AI HTTP {r.status_code}: {(r.text or '')[:200]}"
        except requests.RequestException as exc:
            last_error = f"Fallback AI network error: {exc}"
        if attempt < 2:
            time.sleep(2 * (attempt + 1))
    # gpt-5.4-nano on the secondary route is the final attempt.
    return _chat(prompt, temperature=temperature, max_tokens=max_tokens)


# ---------------------------------------------------------------------------
# JSON salvage
# ---------------------------------------------------------------------------

def _strip_code_fences(text):
    text = (text or "").strip()
    if "```json" in text:
        text = text.split("```json", 1)[1].split("```", 1)[0].strip()
    elif "```" in text:
        text = text.split("```", 1)[1].split("```", 1)[0].strip()
    return text


def _extract_json_object(content):
    text = _strip_code_fences(content)
    try:
        obj = json.loads(text)
        if isinstance(obj, dict):
            return obj
    except Exception:
        pass

    start = text.find("{")
    end = text.rfind("}")
    if start != -1 and end > start:
        try:
            obj = json.loads(text[start:end + 1])
            if isinstance(obj, dict):
                return obj
        except Exception:
            pass
    return None


def repair_and_extract_turns(content, speaker="male", name=None):
    """Extract every complete turn object from possibly-truncated AI JSON."""
    name = name or getattr(config, "HOST1_NAME", "The Narrator")
    turns = []
    if not content:
        return turns

    text = _strip_code_fences(content)
    candidates = []
    try:
        obj = json.loads(text)
        if isinstance(obj, dict) and isinstance(obj.get("dialogue"), list):
            candidates = obj["dialogue"]
        elif isinstance(obj, list):
            candidates = obj
    except Exception:
        obj = None

    if not candidates:
        for match in re.finditer(r'\{[^{}]*"text"\s*:\s*"(?:[^"\\]|\\.)*"[^{}]*\}', text):
            try:
                candidates.append(json.loads(match.group(0)))
            except Exception:
                continue

    for candidate in candidates:
        if not isinstance(candidate, dict):
            continue
        body = (candidate.get("text") or "").strip()
        if not body:
            continue
        turns.append({
            "speaker": candidate.get("speaker") or speaker,
            "name": candidate.get("name") or name,
            "text": body,
        })
    return turns


# ---------------------------------------------------------------------------
# Topic planning
# ---------------------------------------------------------------------------

def _clean_thumb_phrase(value, fallback):
    value = re.sub(r"[^A-Za-z0-9 &'\-]", "", (value or "").upper()).strip()
    value = re.sub(r"\b(TESLA|NIETZSCHE|FREUD|MARX)S\b", r"\1'S", value)
    value = re.sub(r"\s+", " ", value)
    if not value:
        return fallback
    words = value.split()
    if len(words) > 4:
        value = " ".join(words[:4])
    return value[:24].strip()


def _plan_from_payload(payload, fallback_topic=None):
    if not isinstance(payload, dict):
        return None
    topic = (payload.get("topic") or fallback_topic or "").strip()
    acts_raw = payload.get("acts")
    if not topic or not isinstance(acts_raw, list) or len(acts_raw) < 3:
        return None

    acts = []
    for idx, act in enumerate(acts_raw[:5], start=1):
        if isinstance(act, dict):
            title = (act.get("title") or act.get("act") or f"Act {idx}").strip()
            summary = (act.get("summary") or act.get("description") or "").strip()
        elif isinstance(act, (list, tuple)) and act:
            title = str(act[0]).strip()
            summary = str(act[1]).strip() if len(act) > 1 else ""
        else:
            title = str(act).strip()
            summary = ""
        if not title:
            continue
        if not re.match(r"^act\s*\d", title, re.I):
            title = f"Act {idx}: {title}"
        acts.append({"title": title, "description": summary})

    if len(acts) < 3:
        return None
    while len(acts) < 5:
        n = len(acts) + 1
        acts.append({"title": f"Act {n}: The Deeper Implication", "description": "The concluding movement of the argument."})
    acts = acts[:5]

    return {
        "id": payload.get("id") or "",
        "topic": topic,
        "focus": (payload.get("focus") or "").strip(),
        "thumbnail_title_1": _clean_thumb_phrase(payload.get("thumbnail_title_1"), "THE HIDDEN TRUTH"),
        "thumbnail_title_2": _clean_thumb_phrase(payload.get("thumbnail_title_2"), "WHAT LIES BENEATH"),
        "thumbnail_hook": (payload.get("thumbnail_hook") or "The Idea That Changes Everything").strip()[:80],
        "acts": acts,
    }


def _plan_from_curriculum_item(item):
    return {
        "id": item.get("id", ""),
        "topic": item["topic"].strip(),
        "focus": (item.get("focus") or "").strip(),
        "thumbnail_title_1": _clean_thumb_phrase(item.get("thumbnail_title_1"), "THE HIDDEN TRUTH"),
        "thumbnail_title_2": _clean_thumb_phrase(item.get("thumbnail_title_2"), "WHAT LIES BENEATH"),
        "thumbnail_hook": (item.get("thumbnail_hook") or "The Idea That Changes Everything").strip()[:80],
        "acts": [
            {"title": act[0], "description": act[1] if len(act) > 1 else ""}
            for act in item.get("acts", [])
        ] or [
            {"title": f"Act {i}: The Argument", "description": ""} for i in range(1, 6)
        ],
    }


def _topic_history_block(past_topics, limit=45):
    unique = []
    seen = set()
    for topic in past_topics or []:
        key = normalize_topic(topic)
        if key and key not in seen:
            seen.add(key)
            unique.append(topic.strip())
    unique = unique[-limit:]
    if not unique:
        return "(none yet - this is the first episode)"
    return "\n".join(f"- {t}" for t in unique)


def generate_topic_plan(ep_num, past_topics, topic_hint=None):
    """Ask the AI for a completely fresh episode plan."""
    persona = getattr(config, "NARRATOR_PERSONA", "an authoritative documentary narrator")
    niche = getattr(config, "NICHE_PROMPT", "")
    hint_line = f'Use this subject as the foundation: "{topic_hint}".\n' if topic_hint else ""

    prompt = f"""You are the creative director for the YouTube channel {config.CHANNEL_NAME}.
Channel premise: {niche}
Narrator persona: {persona}

Design a brand-new episode (#{ep_num}) that has never been covered on this channel.
Never repeat, remix, or lightly paraphrase any of these already-published topics:
{_topic_history_block(past_topics)}

{hint_line}Requirements:
- "topic": a specific, curiosity-driven subject, 6-14 words. No episode numbers, no fake claims.
- "focus": 2-3 sentences stating the central argument and why it matters.
- "thumbnail_title_1" and "thumbnail_title_2": 2-4 ALL-CAPS words each. Together they must form a compelling thumbnail headline. Maximum 22 characters each.
- "thumbnail_hook": a 4-8 word question or teaser.
- "acts": exactly 5 objects, each with "title" (starting with "Act N:") and a one-sentence "summary".
- The five acts must build a real argument, not a list of vague themes.
- Everything must be historically/philosophically accurate and distinct from all previous topics.

Return ONLY valid JSON in this exact shape:
{{
  "topic": "...",
  "focus": "...",
  "thumbnail_title_1": "...",
  "thumbnail_title_2": "...",
  "thumbnail_hook": "...",
  "acts": [
    {{"title": "Act 1: ...", "summary": "..."}},
    {{"title": "Act 2: ...", "summary": "..."}},
    {{"title": "Act 3: ...", "summary": "..."}},
    {{"title": "Act 4: ...", "summary": "..."}},
    {{"title": "Act 5: ...", "summary": "..."}}
  ]
}}"""

    seen = {normalize_topic(t) for t in (past_topics or [])}
    for attempt in range(4):
        content = _chat(prompt, temperature=0.95 + 0.05 * attempt, max_tokens=1600)
        plan = _plan_from_payload(_extract_json_object(content))
        if not plan:
            print(f"[StoryEngine] Topic planner returned unusable JSON (attempt {attempt + 1}); retrying...")
            continue
        if topic_hint:
            plan["topic"] = topic_hint.strip()
        if normalize_topic(plan["topic"]) not in seen:
            print(f"[StoryEngine] Fresh topic selected: {plan['topic']}")
            return plan
        print(f"[StoryEngine] Topic planner repeated an old subject ('{plan['topic']}'); retrying...")
        time.sleep(1)
    raise RuntimeError("Could not obtain a genuinely new topic from the AI planner.")


def choose_plan(ep_num, past_topics, curriculum, topic=None, exclude_topics=None):
    """Select the next curriculum item, or invent a fresh one when exhausted."""
    excluded = {normalize_topic(t) for t in (exclude_topics or [])}
    seen = {normalize_topic(t) for t in (past_topics or [])} | excluded

    if topic:
        for item in curriculum:
            if topic.lower() == item["topic"].lower() or topic == item.get("id"):
                plan = _plan_from_curriculum_item(item)
                print(f"[StoryEngine] Using requested curriculum topic: {plan['topic']}")
                return plan
        # Custom topic outside the curriculum: build a proper five-act plan.
        return generate_topic_plan(ep_num, past_topics, topic_hint=topic)

    for item in curriculum:
        if normalize_topic(item["topic"]) not in seen:
            plan = _plan_from_curriculum_item(item)
            print(f"[StoryEngine] Next curriculum topic: {plan['topic']}")
            return plan

    print("[StoryEngine] Curriculum exhausted; commissioning a new episode topic...")
    return generate_topic_plan(ep_num, list(past_topics or []) + list(exclude_topics or []))


# ---------------------------------------------------------------------------
# Dialogue generation
# ---------------------------------------------------------------------------

def request_act_dialogue(plan, act, ep_num, need, tail_texts, attempt, past_topics):
    persona = getattr(config, "NARRATOR_PERSONA", "an authoritative documentary narrator")
    host = getattr(config, "HOST1_NAME", "The Narrator")
    continuity = ""
    if tail_texts:
        continuity = (
            "Continue seamlessly from these final lines of the previous act. "
            "Do not repeat their wording or ideas:\n"
            + "\n".join(f"- {t[:240]}" for t in tail_texts[-2:])
            + "\n"
        )

    avoid = ""
    if past_topics:
        avoid = (
            "Never reuse sentences, openings, or rhetorical structures from earlier episodes. "
            "Earlier episode subjects (for context only): "
            + "; ".join(past_topics[-10:])
            + ".\n"
        )

    prompt = f"""You are {persona}.
Write EXACTLY {need} consecutive narration turns for Episode #{ep_num} of {config.CHANNEL_NAME}.

Episode subject: {plan['topic']}
Central thesis: {plan.get('focus') or 'a rigorous exploration of the subject'}
Current act: {act['title']} - {act['description']}
{continuity}{avoid}
RULES:
1. One narrator only: name "{host}", speaker "male".
2. Every turn must be 55-75 words of rich, specific, spoken narration.
3. Build a real argument: claim, evidence, concrete example or historical detail, implication.
4. Use accurate quotations and attributions; if uncertain, paraphrase instead of inventing a quote.
5. No filler, no repeated sentences, no "in this video", no mention of AI or prompts.
6. Keep continuity between turns and vary sentence rhythm so it sounds natural when read aloud.
7. This is an educational, non-graphic documentary. Avoid graphic violence, gore, sexual content, self-harm, slurs, and hateful stereotypes.
8. Return ONLY a JSON array of objects:
[{{"speaker": "male", "name": "{host}", "text": "..."}}]"""

    try:
        content = _chat(prompt, temperature=0.88 + 0.06 * attempt, max_tokens=2600)
    except AIContentFilterError:
        # Retry with a shorter, explicitly academic prompt and softened terms.
        safe_topic = _sanitize_prompt_text(plan["topic"])
        safe_tail = _sanitize_prompt_text(" | ".join((tail_texts or [])[-2:]))
        safe_prompt = f"""You are {persona}.
This is a calm, university-level educational documentary script for {config.CHANNEL_NAME}.
Write EXACTLY {need} narration turns continuing the act "{act['title']}" for the episode "{safe_topic}".
Thesis: {_sanitize_prompt_text(plan.get('focus') or '')}
Previous lines to continue from (do not repeat them): {safe_tail}
Use a scholarly, non-graphic register. Discuss ideas, institutions, and historical processes without graphic violence, gore, sexual content, self-harm, slurs, or hateful stereotypes.
One narrator named "{host}" (speaker "male"). Each turn 55-75 words. Give every turn new evidence or a new implication.
Return ONLY a JSON array:
[{{"speaker": "male", "name": "{host}", "text": "..."}}]"""
        try:
            content = _chat(safe_prompt, temperature=0.74, max_tokens=2400)
        except AIContentFilterError:
            content = _chat_secondary(safe_prompt, temperature=0.70, max_tokens=2400)
    turns = repair_and_extract_turns(content, speaker="male", name=host)
    if not turns:
        raise RuntimeError("AI returned no usable dialogue turns")
    return turns


def generate_dialogue(plan, ep_num, past_topics, target_turns, past_hashes, min_turns, min_words):
    acts = plan["acts"]
    per_act = max(3, (target_turns + len(acts) - 1) // len(acts))
    dialogue = []
    seen = set()

    for act_idx, act in enumerate(acts):
        collected = 0
        for attempt in range(4):
            try:
                tail = [t["text"] for t in dialogue[-2:]]
                chunk = request_act_dialogue(plan, act, ep_num, per_act, tail, attempt, past_topics)
                fresh = 0
                for turn in chunk:
                    norm = normalize_turn_text(turn.get("text", ""))
                    if norm and norm not in seen and len(turn.get("text", "").split()) >= 8:
                        seen.add(norm)
                        dialogue.append(turn)
                        fresh += 1
                        collected += 1
                        if collected >= per_act:
                            break
                print(
                    f"[StoryEngine] Act {act_idx + 1}/{len(acts)} attempt {attempt + 1}: "
                    f"+{fresh} turns (total {len(dialogue)}/{target_turns})"
                )
                if collected >= per_act:
                    break
            except Exception as exc:
                print(f"[StoryEngine] Act {act_idx + 1} attempt {attempt + 1} issue: {exc}")
                time.sleep(2)

        if collected < max(3, per_act - 2):
            raise RuntimeError(
                f"Dialogue generation failed for act {act_idx + 1} ('{act['title']}') "
                f"after 4 attempts. Refusing to publish a thin or repeated episode."
            )

    total_words = sum(len(t["text"].split()) for t in dialogue)
    if len(dialogue) < min_turns or total_words < min_words:
        raise RuntimeError(
            f"Dialogue produced only {len(dialogue)} turns / {total_words} words "
            f"(minimum {min_turns} turns / {min_words} words)."
        )

    fingerprint = dialogue_fingerprint(dialogue)
    if fingerprint in (past_hashes or set()):
        raise RuntimeError("Generated dialogue duplicates a previously published episode.")
    return dialogue, fingerprint


# ---------------------------------------------------------------------------
# Public entry point
# ---------------------------------------------------------------------------

def generate_story(
    ep_num,
    curriculum,
    past_topics=None,
    past_hashes=None,
    topic=None,
    target_minutes=20.0,
    target_turns=None,
    min_turns=None,
    min_words=None,
):
    target_minutes = float(target_minutes or 9.0)
    if target_turns is None:
        target_turns = max(10, min(36, round(target_minutes * 1.7)))
    if min_turns is None:
        min_turns = max(9, int(round(target_turns * 0.8)))
    if min_words is None:
        min_words = max(600, int(round(target_minutes * 80)))
    past_topics = list(past_topics or [])
    past_hashes = set(past_hashes or set())

    last_error = None
    attempted_topics = []
    for full_attempt in range(2):
        plan = choose_plan(
            ep_num,
            past_topics,
            curriculum,
            topic=topic if full_attempt == 0 else None,
            exclude_topics=attempted_topics,
        )
        attempted_topics.append(plan["topic"])
        print(f"[StoryEngine] Building Episode #{ep_num}: {plan['topic']}")
        try:
            dialogue, fingerprint = generate_dialogue(
                plan,
                ep_num,
                past_topics,
                target_turns=target_turns,
                past_hashes=past_hashes,
                min_turns=min_turns,
                min_words=min_words,
            )
        except RuntimeError as exc:
            last_error = exc
            if "duplicates a previously published episode" in str(exc) and full_attempt == 0:
                print("[StoryEngine] Duplicate script detected; selecting a different topic and retrying...")
                continue
            raise
        break
    else:
        raise RuntimeError(f"Unable to generate a unique episode: {last_error}")

    total_turns = len(dialogue)
    chapters = []
    for act_idx, act in enumerate(plan["acts"]):
        chapters.append({
            "act": act_idx + 1,
            "title": act["title"],
            "description": act["description"],
            "start_turn": min(total_turns - 1, round(act_idx * total_turns / len(plan["acts"]))),
            "start_time": 0.0,
        })

    total_words = sum(len(t["text"].split()) for t in dialogue)
    est_minutes = (total_words / 130.0) + (len(dialogue) * getattr(config, "PAUSE_BETWEEN_TURNS", 0.45) / 60.0)
    print(f"[StoryEngine] Dialogue assembled: {total_turns} turns, {total_words} words (~{est_minutes:.1f} min).")

    return {
        "episode": ep_num,
        "topic": plan["topic"],
        "focus": plan.get("focus", ""),
        "thumbnail_title_1": plan["thumbnail_title_1"],
        "thumbnail_title_2": plan["thumbnail_title_2"],
        "thumbnail_hook": plan["thumbnail_hook"],
        "chapters": chapters,
        "dialogue": dialogue,
        "dialogue_hash": fingerprint,
    }
