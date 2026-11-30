import os, sys
from dotenv import load_dotenv

load_dotenv()

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
INPUT_DIR = os.path.join(BASE_DIR, "input")
OUTPUT_DIR = os.path.join(BASE_DIR, "output")
TEMP_DIR = os.path.join(BASE_DIR, "temp")
ASSETS_DIR = os.path.join(BASE_DIR, "assets")
IMAGES_DIR = os.path.join(ASSETS_DIR, "images")

for d in [INPUT_DIR, OUTPUT_DIR, TEMP_DIR, ASSETS_DIR, IMAGES_DIR]:
    os.makedirs(d, exist_ok=True)

# Channel Identity & Branding
CHANNEL_NAME = "THE TESLA CURRENTS"
CHANNEL_HANDLE = "@TheTeslaCurrents"
TAGLINE = "Nikola Tesla, Cosmic Energy & The Secrets of the Universe"
LOGO_PATH = os.path.join(ASSETS_DIR, "logo.png")
DEFAULT_IMAGE_PATH = os.path.join(IMAGES_DIR, "tesla_portrait_01.jpg")

# Video Dimensions & Frame Rate
VIDEO_WIDTH = 1920
VIDEO_HEIGHT = 1080
VIDEO_FPS = 30

IS_SOLO = True

# Subtitle Position & Typography (Large, bold, single-line in open right zone)
SUBTITLE_CENTER_X = 1360
SUBTITLE_Y = 470
MAX_SUBTITLE_WIDTH = 880
SUBTITLE_FONT_SIZE = 48

# Audio Spectrum Visualizer (Directly below single-line subtitle with generous breathing gap)
VIS_CENTER_X = 1360
VIS_BASE_Y = 675
VIS_NUM_BARS = 28
VIS_BAR_WIDTH = 5
VIS_BAR_SPACING = 6
VIS_MIN_HEIGHT = 3
VIS_MAX_HEIGHT = 44
VIS_COLOR = (245, 197, 66, 240)  # Luminous Antique Gold

# Voiceover Engine & Model Selection
TTS_ENGINE = "kokoro"
KOKORO_VOICE = "bm_lewis"
KOKORO_LANG = "en-gb"
KOKORO_SPEED = 0.85            # Slowed-down visionary philosophical & scientific cadence

ELEVENLABS_API_KEY = os.environ.get("ELEVENLABS_API_KEY", "")
ELEVENLABS_VOICE_ID = "pNInz6obpgDQGcFmaJgB"

# Edge-TTS Fallback Settings
VOICE_HOST1 = "en-GB-RyanNeural"
VOICE_HOST2 = "en-GB-RyanNeural"
HOST1_NAME = "The Visionary"
HOST2_NAME = "The Visionary"
HOST1_SPEAKER = "male"
HOST2_SPEAKER = "male"
HOST1_PITCH = "+0Hz"
HOST2_PITCH = "+0Hz"
TTS_RATE = "+0%"
PAUSE_BETWEEN_TURNS = 0.45

# Subtitle Sentence Chunking
MAX_WORDS_PER_CHUNK = 14
MAX_CHARS_PER_LINE = 28

# AI Generation Settings
POLLINATIONS_API_KEY = os.environ.get("POLLINATIONS_API_KEY")
POLLINATIONS_ENDPOINT = "https://gen.pollinations.ai/v1/chat/completions"
POLLINATIONS_MODEL = "openai/gpt-5.4-nano"
NICHE_PROMPT = "Profound philosophical and scientific contemplation on Nikola Tesla's visionary theories of the cosmos, 3-6-9 universal resonance, wireless power, the luminous aether, the mysteries of electricity, and the eternal clash between solitary genius and modern commercial exploitation, narrated with cosmic wonder, deep intellectual authority, and dramatic gravitas."

# Typography Candidates
FONT_CANDIDATES = [
    r"C:\Windows\Fonts\arialbd.ttf",
    r"C:\Windows\Fonts\georgiab.ttf",
    r"C:\Windows\Fonts\segoeuib.ttf",
    r"C:\Windows\Fonts\timesbd.ttf",
    r"C:\Windows\Fonts\arial.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/freefont/FreeSansBold.ttf",
]
FONT_PATH = next((p for p in FONT_CANDIDATES if os.path.exists(p)), "arial.ttf")
FALLBACK_FONT_PATH = FONT_PATH


# ---------------------------------------------------------------------------
# Publishing, branding & upload configuration
# ---------------------------------------------------------------------------
VIDEO_FILE_PREFIX = "tesla"
BRAND_NAME = "Nikola Tesla"
NARRATOR_PERSONA = (
    "Nikola Tesla's intellectual and spiritual successor, the lead visionary for 'The Tesla Currents'. "
    "Poetic, cosmic, aristocratic narration in the prophetic cadence of Tesla: wonder, precision, "
    "and dramatic historical detail."
)
ABOUT_TEXT = (
    "The Tesla Currents explores Nikola Tesla's visionary science and the mysteries of energy: "
    "alternating current, wireless power, resonance, the 3-6-9 pattern, the luminous aether, "
    "and the eternal tension between solitary genius and commercial exploitation."
)
SIGNATURE_QUOTE = "The present is theirs; the future, for which I really worked, is mine."
SIGNATURE_AUTHOR = "Nikola Tesla"
RECOMMENDED_RESOURCES = [
    "My Inventions: The Autobiography of Nikola Tesla (1919)",
    "Colorado Springs Notes, 1899-1900",
    "The Problem of Increasing Human Energy (1900)",
    "Tesla: Man Out of Time — Margaret Cheney",
    "Wizard: The Life and Times of Nikola Tesla — Marc Seifer",
    "Experiments with Alternate Currents of High Potential (1892)",
]
HASHTAGS = "#NikolaTesla #Tesla #Science #Energy"
YOUTUBE_TAGS = [
    "Nikola Tesla", "Tesla", "Science", "Physics", "Electrical Engineering",
    "Wireless Power", "Alternating Current", "Resonance", "Free Energy",
    "History of Science", "Inventions", "The Tesla Currents",
]
YOUTUBE_CHANNEL_ID = "UCwf5ovI7iG9wXblRdqaKlCg"
YOUTUBE_PLAYLIST_TITLE = "The Tesla Currents | Full Episodes"
YOUTUBE_CATEGORY_ID = "27"
YOUTUBE_UPLOAD_DAYS = list(range(7))
ENABLE_KEN_BURNS = True
THUMBNAIL_CENTER_X = 1355


# Word-level subtitle alignment (Whisper forced alignment on the finished audio)
USE_WHISPER_ALIGNMENT = True
WHISPER_MODEL = "base.en"
