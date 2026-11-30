"""1080p video composer with cinematic motion, branded overlays, and synced captions."""

import os
import subprocess
import textwrap

import numpy as np
from PIL import Image, ImageDraw, ImageEnhance, ImageFont, ImageFilter, ImageOps

import config
from audio_visualizer import AudioSpectrumVisualizer


def _load_background(img_path):
    raw = Image.open(img_path).convert("RGB")
    raw = ImageOps.fit(raw, (config.VIDEO_WIDTH, config.VIDEO_HEIGHT), Image.Resampling.LANCZOS)
    raw = ImageEnhance.Contrast(raw).enhance(1.06)
    raw = ImageEnhance.Color(raw).enhance(1.04)
    raw = ImageEnhance.Brightness(raw).enhance(0.95)
    return raw.convert("RGBA")


def _build_static_overlay(logo_img, font_brand, font_path):
    """Gradient, logo, channel pill, footer and frame - all fixed on screen."""
    width, height = config.VIDEO_WIDTH, config.VIDEO_HEIGHT
    overlay = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)

    for x in range(720, width):
        alpha = int(min(178, (x - 720) / (width - 720) * 178))
        draw.line([(x, 0), (x, height)], fill=(5, 7, 12, alpha))

    # Vignette
    y, x = np.ogrid[:height, :width]
    nx = (x - width / 2) / (width / 2)
    ny = (y - height / 2) / (height / 2)
    distance = np.sqrt(nx * nx + ny * ny)
    alpha = np.clip((distance - 0.62) * 120, 0, 100).astype(np.uint8)
    vignette = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    vignette.putalpha(Image.fromarray(alpha))
    overlay = Image.alpha_composite(overlay, vignette)
    draw = ImageDraw.Draw(overlay)

    # Channel logo (top-left)
    logo_size = 92
    logo_x, logo_y = 50, 38
    if logo_img:
        try:
            logo = ImageOps.fit(logo_img.convert("RGBA"), (logo_size, logo_size), Image.Resampling.LANCZOS)
            mask = Image.new("L", (logo_size * 4, logo_size * 4), 0)
            ImageDraw.Draw(mask).ellipse((0, 0, logo_size * 4, logo_size * 4), fill=255)
            mask = mask.resize((logo_size, logo_size), Image.Resampling.LANCZOS)
            circular = Image.new("RGBA", (logo_size, logo_size), (0, 0, 0, 0))
            circular.paste(logo, (0, 0), mask)
            overlay.paste(circular, (logo_x, logo_y), circular)
            draw.ellipse(
                [(logo_x - 3, logo_y - 3), (logo_x + logo_size + 3, logo_y + logo_size + 3)],
                outline=(222, 182, 84, 235),
                width=3,
            )
        except Exception:
            pass

    # Channel pill
    brand_box = draw.textbbox((0, 0), config.CHANNEL_NAME, font=font_brand)
    brand_w = brand_box[2] - brand_box[0]
    pill_x = logo_x + logo_size + 22
    pill_right = pill_x + brand_w + 66
    draw.rounded_rectangle(
        [(pill_x, 52), (pill_right, 108)],
        radius=28,
        fill=(12, 14, 22, 225),
        outline=(198, 158, 60, 215),
        width=2,
    )
    draw.ellipse([(pill_x + 16, 73), (pill_x + 30, 87)], fill=(245, 183, 52))
    draw.text((pill_x + 42, 66), config.CHANNEL_NAME, fill=(250, 247, 238), font=font_brand)

    # Footer divider + tagline
    draw.line([(0, 1025), (width, 1025)], fill=(46, 48, 58), width=2)
    footer_font = ImageFont.truetype(font_path, 22)
    draw.text((width // 2, 1054), config.TAGLINE, fill=(215, 205, 185), font=footer_font, anchor="mm")

    # Thin frame
    draw.rounded_rectangle([(10, 10), (width - 10, height - 10)], radius=6, outline=(178, 140, 52, 130), width=2)
    return overlay


def split_sentence_into_single_lines(words, font, max_width, draw, space_w, max_words=7):
    """Split words into single-line phrase chunks, centered in the right-hand zone."""
    chunks = []
    curr_chunk = []
    curr_w = 0

    for w in words:
        w_text = w["word"]
        w_len = draw.textbbox((0, 0), w_text, font=font)[2]
        add_w = w_len if not curr_chunk else (space_w + w_len)

        has_break_punct = w_text.endswith((",", ";", ":", "—", "--", "-", ".", "?", "!"))
        exceeds_w = (curr_w + add_w > max_width)
        exceeds_count = (len(curr_chunk) >= max_words)

        if curr_chunk and (exceeds_w or exceeds_count or (len(curr_chunk) >= 4 and has_break_punct)):
            total_line_w = sum(x["width"] for x in curr_chunk) + (len(curr_chunk) - 1) * space_w
            start_x = config.SUBTITLE_CENTER_X - (total_line_w // 2)
            word_pos = []
            x_cursor = start_x
            for cw in curr_chunk:
                word_pos.append({
                    "word": cw["word"],
                    "start": cw["start"],
                    "end": cw["end"],
                    "width": cw["width"],
                    "x": x_cursor,
                    "y": config.SUBTITLE_Y,
                })
                x_cursor += cw["width"] + space_w
            chunks.append({"start": curr_chunk[0]["start"], "end": curr_chunk[-1]["end"], "words": word_pos})
            curr_chunk = [{**w, "width": w_len}]
            curr_w = w_len
        else:
            curr_chunk.append({**w, "width": w_len})
            curr_w += add_w

    if curr_chunk:
        total_line_w = sum(x["width"] for x in curr_chunk) + (len(curr_chunk) - 1) * space_w
        start_x = config.SUBTITLE_CENTER_X - (total_line_w // 2)
        word_pos = []
        x_cursor = start_x
        for cw in curr_chunk:
            word_pos.append({
                "word": cw["word"],
                "start": cw["start"],
                "end": cw["end"],
                "width": cw["width"],
                "x": x_cursor,
                "y": config.SUBTITLE_Y,
            })
            x_cursor += cw["width"] + space_w
        chunks.append({"start": curr_chunk[0]["start"], "end": curr_chunk[-1]["end"], "words": word_pos})
    return chunks


def _draw_intro_card(frame, draw, t_sec, title_text, ep_number, font_path):
    """3.4-second opening title card with a soft fade in/out."""
    duration = 2.8
    if not title_text or t_sec > duration:
        return
    fade = 1.0
    if t_sec < 0.45:
        fade = t_sec / 0.45
    elif t_sec > duration - 0.45:
        fade = max(0.0, (duration - t_sec) / 0.45)
    fade = max(0.0, min(1.0, fade))

    layer = Image.new("RGBA", frame.size, (0, 0, 0, 0))
    ld = ImageDraw.Draw(layer)
    ld.rectangle([(0, 0), frame.size], fill=(3, 5, 10, int(172 * fade)))

    kicker_font = ImageFont.truetype(font_path, 24)
    title_font = ImageFont.truetype(font_path, 52)
    meta_font = ImageFont.truetype(font_path, 22)

    ld.text((frame.width // 2, 360), config.CHANNEL_NAME, font=kicker_font, fill=(226, 186, 88, int(255 * fade)), anchor="mm")

    words = title_text.split()
    if 3 <= len(words) <= 16:
        split = (len(words) + 1) // 2
        wrapped = [" ".join(words[:split]), " ".join(words[split:])]
    else:
        wrapped = textwrap.wrap(title_text, width=46)[:2]
    y = 440
    for line in wrapped:
        ld.text((frame.width // 2, y), line, font=title_font, fill=(255, 255, 255, int(255 * fade)), anchor="mm")
        y += 62

    ld.rounded_rectangle(
        [(frame.width // 2 - 70, y + 20), (frame.width // 2 + 70, y + 27)],
        radius=4,
        fill=(224, 184, 86, int(240 * fade)),
    )
    ld.text(
        (frame.width // 2, y + 62),
        f"EPISODE {ep_number:02d}",
        font=meta_font,
        fill=(208, 198, 178, int(255 * fade)),
        anchor="mm",
    )
    frame.alpha_composite(layer)


def _draw_chapter_label(draw, frame, chapters, t_sec, font_path):
    if not chapters:
        return
    active = chapters[0]
    for chapter in chapters:
        if t_sec >= float(chapter.get("start_time", 0.0)):
            active = chapter
        else:
            break
    if t_sec < 4.0:
        return
    title = active.get("title", "")
    title = title.split(":", 1)[-1].strip() if ":" in title else title
    title = (title[:46] + "…") if len(title) > 46 else title
    if not title:
        return
    font = ImageFont.truetype(font_path, 20)
    label = f"CHAPTER {active.get('act', 1):02d}  ·  {title.upper()}"
    box = draw.textbbox((0, 0), label, font=font)
    w = box[2] - box[0]
    x1 = frame.width - 46
    x0 = x1 - w - 34
    draw.rounded_rectangle([(x0, 126), (x1, 168)], radius=21, fill=(8, 10, 16, 190), outline=(168, 132, 52, 170), width=1)
    draw.text((x0 + 17, 136), label, fill=(232, 224, 208), font=font)


def render_podcast_video(
    audio_path,
    subtitle_chunks,
    output_video_path,
    fps=30,
    preview_seconds=None,
    bg_image_path=None,
    title_text=None,
    ep_number=1,
    chapters=None,
):
    print(f"[VideoComposer] Initializing video render: {output_video_path}...")
    visualizer = AudioSpectrumVisualizer(audio_path, fps=fps)
    total_frames = visualizer.total_frames
    if preview_seconds:
        total_frames = min(total_frames, int(preview_seconds * fps))
        print(f"[VideoComposer] Preview active: rendering {total_frames} frames ({preview_seconds:.1f}s)...")

    if not bg_image_path or not os.path.exists(bg_image_path):
        bg_image_path = config.DEFAULT_IMAGE_PATH
    print(f"[VideoComposer] Background portrait: {os.path.basename(bg_image_path)}")

    font_path = config.FONT_PATH if os.path.exists(config.FONT_PATH) else config.FALLBACK_FONT_PATH
    font_quote = ImageFont.truetype(font_path, getattr(config, "SUBTITLE_FONT_SIZE", 48))
    font_brand = ImageFont.truetype(font_path, 27)

    logo_img = None
    if os.path.exists(config.LOGO_PATH):
        try:
            logo_img = Image.open(config.LOGO_PATH)
        except Exception:
            logo_img = None
    static_overlay = _build_static_overlay(logo_img, font_brand, font_path)

    # Pre-scale the portrait so a very slow Ken Burns crop never softens the image.
    base_bg = _load_background(bg_image_path)
    motion = bool(getattr(config, "ENABLE_KEN_BURNS", True))
    if motion:
        zoom_room = 1.08
        bg_large = base_bg.resize(
            (int(config.VIDEO_WIDTH * zoom_room), int(config.VIDEO_HEIGHT * zoom_room)),
            Image.Resampling.LANCZOS,
        )
    else:
        bg_large = base_bg

    dummy_draw = ImageDraw.Draw(base_bg)
    space_w = dummy_draw.textbbox((0, 0), " ", font=font_quote)[2]
    max_sub_w = getattr(config, "MAX_SUBTITLE_WIDTH", 880)

    single_line_chunks = []
    for chunk in subtitle_chunks:
        words = chunk.get("words", [])
        if not words:
            continue
        single_line_chunks.extend(
            split_sentence_into_single_lines(words, font_quote, max_sub_w, dummy_draw, space_w, max_words=7)
        )

    # Keep every line on screen through pauses and gaps. The first line is
    # visible immediately, and each line stays up until the next one begins.
    for idx, line in enumerate(single_line_chunks):
        line["display_start"] = 0.0 if idx == 0 else line["start"]
        line["display_end"] = (
            single_line_chunks[idx + 1]["start"]
            if idx + 1 < len(single_line_chunks)
            else line["end"] + 1.0
        )

    ffmpeg_cmd = [
        "ffmpeg", "-y",
        "-f", "rawvideo",
        "-vcodec", "rawvideo",
        "-s", f"{config.VIDEO_WIDTH}x{config.VIDEO_HEIGHT}",
        "-pix_fmt", "bgr24",
        "-r", str(fps),
        "-i", "-",
        "-i", audio_path,
        "-c:v", "libx264",
        "-preset", "veryfast",
        "-crf", "20",
        "-pix_fmt", "yuv420p",
        "-c:a", "aac",
        "-b:a", "192k",
        "-af", "loudnorm=I=-16:TP=-1.5:LRA=11",
        "-movflags", "+faststart",
        "-shortest",
        output_video_path,
    ]

    pipe = subprocess.Popen(ffmpeg_cmd, stdin=subprocess.PIPE, stderr=subprocess.DEVNULL)
    total_audio_sec = total_frames / float(fps)
    active_chunk_idx = 0
    num_chunks = len(single_line_chunks)
    width, height = config.VIDEO_WIDTH, config.VIDEO_HEIGHT

    for f_idx in range(total_frames):
        t_sec = f_idx / float(fps)

        if motion:
            progress = min(1.0, f_idx / max(1, total_frames - 1))
            scale = 1.0 + 0.055 * progress
            crop_w = int(width / scale)
            crop_h = int(height / scale)
            left = (bg_large.width - crop_w) // 2
            top = (bg_large.height - crop_h) // 2
            frame_img = bg_large.crop((left, top, left + crop_w, top + crop_h)).resize(
                (width, height), Image.Resampling.BILINEAR
            )
        else:
            frame_img = base_bg.copy()

        frame_img = Image.alpha_composite(frame_img, static_overlay)
        draw = ImageDraw.Draw(frame_img)

        visualizer.draw_frame(draw, f_idx)

        ratio = min(1.0, t_sec / max(1.0, total_audio_sec))
        draw.line([(0, 1025), (int(width * ratio), 1025)], fill=(218, 165, 32), width=4)

        while active_chunk_idx < num_chunks - 1 and t_sec >= single_line_chunks[active_chunk_idx + 1]["start"]:
            active_chunk_idx += 1

        curr_c = single_line_chunks[active_chunk_idx] if active_chunk_idx < num_chunks else None
        chunk = None
        if curr_c and (curr_c["display_start"] <= t_sec < curr_c["display_end"]):
            chunk = curr_c

        if chunk:
            for wm in chunk["words"]:
                is_active = (wm["start"] <= t_sec <= wm["end"])
                color = (255, 215, 0) if is_active else (245, 245, 245)
                draw.text((wm["x"] + 3, wm["y"] + 3), wm["word"], fill=(0, 0, 0, 240), font=font_quote)
                draw.text((wm["x"] - 1, wm["y"] - 1), wm["word"], fill=(10, 12, 18, 200), font=font_quote)
                draw.text((wm["x"], wm["y"]), wm["word"], fill=color, font=font_quote)

        raw_bgr = np.array(frame_img.convert("RGB"))[:, :, ::-1].tobytes()
        pipe.stdin.write(raw_bgr)

        if (f_idx + 1) % (fps * 30) == 0:
            print(f"  [Video Render] Progress: {f_idx + 1}/{total_frames} frames ({(f_idx + 1) / fps:.1f}s / {total_audio_sec:.1f}s)")

    pipe.stdin.close()
    pipe.wait()
    print(f"[VideoComposer] Video rendered successfully: {output_video_path}")
    return output_video_path
