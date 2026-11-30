"""High-CTR 1080p YouTube thumbnail generator.

Improvements over the old version:
- text auto-fits the safe right-hand zone instead of overflowing the frame
- cinematic color grade, vignette, and a thin gold frame
- channel logo, channel pill, episode badge, and a clear "FULL EPISODE" tag
- consistent, legible typography at every title length
"""

import os

import numpy as np
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont, ImageOps

import config


def _fit_font(draw, text, font_path, max_width, start_size, min_size=42):
    """Return the largest font size that keeps text inside max_width."""
    size = start_size
    while size > min_size:
        font = ImageFont.truetype(font_path, size)
        box = draw.textbbox((0, 0), text, font=font)
        if box[2] - box[0] <= max_width:
            return font
        size -= 2
    return ImageFont.truetype(font_path, min_size)


def draw_heavy_3d_text(draw, text, font, center_x, y, fill_color, stroke_color=(8, 9, 14), stroke_width=8):
    box = draw.textbbox((0, 0), text, font=font)
    text_w = box[2] - box[0]
    x = center_x - (text_w // 2)

    # Soft drop shadow first.
    shadow = Image.new("RGBA", draw._image.size, (0, 0, 0, 0))
    shadow_draw = ImageDraw.Draw(shadow)
    shadow_draw.text(
        (x + stroke_width // 2, y + stroke_width // 2 + 5),
        text,
        font=font,
        fill=(0, 0, 0, 220),
        stroke_width=stroke_width,
        stroke_fill=(0, 0, 0, 220),
    )
    shadow = shadow.filter(ImageFilter.GaussianBlur(6))
    draw._image.alpha_composite(shadow)

    draw.text(
        (x, y),
        text,
        font=font,
        fill=fill_color,
        stroke_width=stroke_width,
        stroke_fill=stroke_color,
    )


def _vignette(size):
    width, height = size
    y, x = np.ogrid[:height, :width]
    nx = (x - width / 2) / (width / 2)
    ny = (y - height / 2) / (height / 2)
    distance = np.sqrt(nx * nx + ny * ny)
    alpha = np.clip((distance - 0.55) * 150, 0, 135).astype(np.uint8)
    layer = Image.new("RGBA", size, (0, 0, 0, 0))
    layer.putalpha(Image.fromarray(alpha))
    return layer


def _circular_logo(logo_img, size):
    logo = ImageOps.fit(logo_img.convert("RGBA"), (size, size), Image.Resampling.LANCZOS)
    mask = Image.new("L", (size * 4, size * 4), 0)
    ImageDraw.Draw(mask).ellipse((0, 0, size * 4, size * 4), fill=255)
    mask = mask.resize((size, size), Image.Resampling.LANCZOS)
    circular = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    circular.paste(logo, (0, 0), mask)
    return circular


def _pill(draw, box, fill, outline, radius=18, width=2):
    draw.rounded_rectangle(box, radius=radius, fill=fill, outline=outline, width=width)


def generate_thumbnail(image_path, title_1, title_2, hook, output_path, ep_number=1):
    width, height = config.VIDEO_WIDTH, config.VIDEO_HEIGHT

    base = Image.open(image_path).convert("RGB")
    base = ImageOps.fit(base, (width, height), Image.Resampling.LANCZOS)
    base = ImageEnhance.Contrast(base).enhance(1.07)
    base = ImageEnhance.Color(base).enhance(1.05)
    base = ImageEnhance.Brightness(base).enhance(0.94)
    base = base.convert("RGBA")

    # Right-hand cinematic gradient for the typography block.
    overlay = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    ov = ImageDraw.Draw(overlay)
    for x in range(720, width):
        alpha = int(min(215, (x - 720) / (width - 720) * 215))
        ov.line([(x, 0), (x, height)], fill=(5, 7, 12, alpha))
    base = Image.alpha_composite(base, overlay)
    base = Image.alpha_composite(base, _vignette((width, height)))

    draw = ImageDraw.Draw(base)
    font_path = config.FONT_PATH if os.path.exists(config.FONT_PATH) else config.FALLBACK_FONT_PATH
    center_x = getattr(config, "THUMBNAIL_CENTER_X", 1355)
    max_text_w = 980

    # Thin gold frame.
    draw.rounded_rectangle(
        [(10, 10), (width - 10, height - 10)],
        radius=6,
        outline=(196, 154, 56, 190),
        width=3,
    )

    # Channel logo + channel pill (top-left).
    logo_size = 92
    logo_x, logo_y = 48, 38
    if os.path.exists(config.LOGO_PATH):
        try:
            logo = _circular_logo(Image.open(config.LOGO_PATH), logo_size)
            base.paste(logo, (logo_x, logo_y), logo)
            draw.ellipse(
                [(logo_x - 3, logo_y - 3), (logo_x + logo_size + 3, logo_y + logo_size + 3)],
                outline=(224, 184, 86, 235),
                width=3,
            )
        except Exception:
            pass

    brand_font = ImageFont.truetype(font_path, 25)
    brand_text = config.CHANNEL_NAME
    brand_box = draw.textbbox((0, 0), brand_text, font=brand_font)
    brand_w = brand_box[2] - brand_box[0]
    pill_x0 = logo_x + logo_size + 22
    _pill(draw, [(pill_x0, 52), (pill_x0 + brand_w + 38, 108)], (12, 14, 22, 225), (198, 158, 60, 215), radius=28)
    draw.text((pill_x0 + 19, 66), brand_text, fill=(250, 247, 238), font=brand_font)

    # "FULL EPISODE" tag (top-right).
    tag_font = ImageFont.truetype(font_path, 22)
    tag_text = "FULL EPISODE"
    tag_box = draw.textbbox((0, 0), tag_text, font=tag_font)
    tag_w = tag_box[2] - tag_box[0]
    tag_x1 = width - 46
    tag_x0 = tag_x1 - tag_w - 34
    _pill(draw, [(tag_x0, 52), (tag_x1, 100)], (198, 154, 56, 235), (255, 236, 190, 230), radius=24)
    draw.text((tag_x0 + 17, 62), tag_text, fill=(12, 13, 18), font=tag_font)

    # Episode badge above the headline.
    badge_font = ImageFont.truetype(font_path, 27)
    badge_text = f"EPISODE {ep_number:02d}"
    badge_box = draw.textbbox((0, 0), badge_text, font=badge_font)
    badge_w = badge_box[2] - badge_box[0]
    badge_h = badge_box[3] - badge_box[1]
    badge_x = center_x - badge_w // 2
    _pill(
        draw,
        [(badge_x - 22, 192), (badge_x + badge_w + 22, 192 + badge_h + 20)],
        (221, 178, 74, 242),
        (255, 238, 196, 235),
        radius=15,
    )
    draw.text((badge_x, 199), badge_text, fill=(14, 15, 20), font=badge_font)

    # Headline lines, auto-fitted to the right-hand safe zone.
    line1 = (title_1 or "THE HIDDEN TRUTH").upper()
    line2 = (title_2 or "").upper()
    font_1 = _fit_font(draw, line1, font_path, max_text_w, 84, 48)
    draw_heavy_3d_text(draw, line1, font_1, center_x, 290, (255, 255, 255), stroke_width=7)
    if line2:
        font_2 = _fit_font(draw, line2, font_path, max_text_w, 84, 48)
        draw_heavy_3d_text(draw, line2, font_2, center_x, 405, (255, 210, 74), stroke_width=7)

    # Gold separator.
    bar_y = 505
    draw.rounded_rectangle(
        [(center_x - 88, bar_y), (center_x + 88, bar_y + 7)],
        radius=4,
        fill=(224, 184, 86, 240),
    )

    # Hook pill.
    if hook:
        hook_font = _fit_font(draw, hook, font_path, 900, 35, 26)
        hook_box = draw.textbbox((0, 0), hook, font=hook_font)
        hook_w = hook_box[2] - hook_box[0]
        hook_h = hook_box[3] - hook_box[1]
        hook_x = center_x - hook_w // 2
        hook_y = 555
        _pill(
            draw,
            [(hook_x - 24, hook_y - 8), (hook_x + hook_w + 24, hook_y + hook_h + 16)],
            (10, 12, 20, 232),
            (204, 164, 66, 215),
            radius=16,
        )
        draw.text((hook_x, hook_y + 2), hook, fill=(244, 239, 226), font=hook_font)

    # Small footer line for polish.
    footer_font = ImageFont.truetype(font_path, 20)
    footer = getattr(config, "TAGLINE", "").upper()
    if footer:
        draw.text((center_x, 1018), footer, fill=(198, 188, 166), font=footer_font, anchor="mm")

    os.makedirs(os.path.dirname(output_path) or ".", exist_ok=True)
    base.convert("RGB").save(output_path, quality=93, optimize=True)
    print(f"[Thumbnail] Created thumbnail: {output_path}")
    return output_path
