"""Channel curriculum + thin wrapper around the shared story engine."""

import json
import os

import config
from metadata_engine import build_metadata
from story_engine import generate_story

TESLA_CURRICULUM = [
    {
        "id": "ep_1",
        "topic": "If You Only Knew the Magnificence of 3, 6, and 9: The Cosmic Geometry of Energy",
        "focus": "A deep contemplation on Nikola Tesla's most enigmatic revelation: the universal mathematics of vibration, frequency, vortex mathematics, and the sacred triadic geometry that governs cosmic reality.",
        "thumbnail_title_1": "THE 3 6 9 CODE",
        "thumbnail_title_2": "COSMIC ENERGY",
        "thumbnail_hook": "The Secret Key to the Universe",
        "acts": [
            ("Act 1: The Supreme Secret of the Universe", "Energy, frequency, and vibration as the true foundational currency of all existence."),
            ("Act 2: The Sacred Triad: The Mathematics of 3, 6, and 9", "Vortex mathematics, doubling patterns, and why 3, 6, and 9 govern the flux of universal energy."),
            ("Act 3: The Ocean of Primal Energy", "The luminous aether, radiant energy, and the inexhaustible cosmic engine sustaining all matter."),
            ("Act 4: Resonance: The Key to Infinite Power", "How aligning with the natural frequencies of the earth and cosmos unlocks boundless force."),
            ("Act 5: The Promethean Awakening: Aligning with Cosmic Law", "Transcending crude materialism to harmonize human consciousness with the cosmic transmitter.")
        ]
    },
    {
        "id": "ep_2",
        "topic": "The War of the Currents: Alternating Current and the Electrification of the Modern World",
        "focus": "The epic battle between Thomas Edison's direct current and Nikola Tesla's polyphase alternating current: corporate smear campaigns, the Niagara Falls triumph, and how Tesla gave light to civilization.",
        "thumbnail_title_1": "WAR OF CURRENTS",
        "thumbnail_title_2": "TESLA VS EDISON",
        "thumbnail_hook": "How Tesla Lit the World",
        "acts": [
            ("Act 1: The Dark World Before the Spark", "The limitations of direct current and the suffocating darkness of nineteenth-century cities."),
            ("Act 2: The Revelation in the Budapest Park", "Tesla's sudden visionary epiphany of the rotating magnetic field while reciting Goethe's Faust."),
            ("Act 3: The Smear Campaign: The Battle for the Future", "Edison's ruthless war against alternating current, fear-mongering, and the electrocution circus."),
            ("Act 4: The Triumph at Niagara Falls", "Harnessing the primordial power of the waterfall to electrify civilization across hundreds of miles."),
            ("Act 5: The Gift of Fire: Lighting the Century", "Why Tesla surrendered his billion-dollar royalties so that humanity could have light.")
        ]
    },
    {
        "id": "ep_3",
        "topic": "Wireless Power and Wardenclyffe: The Tragedy of Free Global Energy",
        "focus": "The supreme vision of Wardenclyffe Tower: terrestrial stationary waves, universal wireless power transmission, and the corporate betrayal that extinguished free global energy.",
        "thumbnail_title_1": "WIRELESS ENERGY",
        "thumbnail_title_2": "WARDENCLYFFE TOWER",
        "thumbnail_hook": "The Lost Free Power Dream",
        "acts": [
            ("Act 1: The Earth as a Resonating Conductor", "Discovering that our planet is charged with electricity and can be vibrated like a giant tuning fork."),
            ("Act 2: The Vision of the World Wireless System", "Transmitting power, news, voice, and pictures across the globe without a single wire."),
            ("Act 3: The Magnificent Tower of Long Island", "Constructing the architectural marvel of Wardenclyffe and its subterranean energetic roots."),
            ("Act 4: J.P. Morgan and the Question of the Meter", "The fatal corporate dilemma: 'If anyone can draw power, where do we put the meter?'"),
            ("Act 5: The Demolition of Prometheus: A Dream Deferred", "The destruction of the tower and the enduring prophecy of wireless universal connection.")
        ]
    },
    {
        "id": "ep_4",
        "topic": "The Mystery of the Luminous Aether: Beyond Einstein and Modern Physics",
        "focus": "Nikola Tesla's radical Dynamic Theory of Gravity: the luminous aether as the all-pervading carrier of light, force, and life, and why matter is merely condensed energy.",
        "thumbnail_title_1": "THE AETHER MYSTERY",
        "thumbnail_title_2": "BEYOND EINSTEIN",
        "thumbnail_hook": "The Hidden Medium of Space",
        "acts": [
            ("Act 1: The Ancient Conception of the Aether", "The fifth element: the continuous, invisible medium that connects all cosmic phenomena."),
            ("Act 2: Tesla's Dynamic Theory of Gravity", "Rejecting curved spacetime in favor of an electromagnetic field vibrating through the aether."),
            ("Act 3: Matter as Condensed Radiant Energy", "How primary substance creates atomic form through whirlpools of force and motion."),
            ("Act 4: Cosmic Rays and Celestial Transmissions", "Tapping the radiant energies streaming ceaselessly from the sun and distant stars."),
            ("Act 5: The Unified Fabric of Nature", "Why understanding the aether restores the spiritual unity of science and existence.")
        ]
    },
    {
        "id": "ep_5",
        "topic": "The Solitary Mind: Hyperphantasia, Celibacy, and the Burden of Prophetic Genius",
        "focus": "Inside the miraculous psychological mechanism of Nikola Tesla: building operating engines entirely in his imagination, ascetic solitude, and the loneliness of living decades ahead of time.",
        "thumbnail_title_1": "SOLITARY GENIUS",
        "thumbnail_title_2": "BURDEN OF VISION",
        "thumbnail_hook": "Inside the Mind of Tesla",
        "acts": [
            ("Act 1: The Inner Eye: The Gift of Hyperphantasia", "Constructing, running, and measuring machines in three-dimensional mental projection."),
            ("Act 2: The Ascetic Crucible: Celibacy and Discipline", "Sacrificing romantic love and domestic comfort on the altar of pure creative invention."),
            ("Act 3: The Hypersensitivity of the Senses", "Hearing the ticking of a pocket watch three rooms away; the agony of acute perception."),
            ("Act 4: The White Pigeon of Room 3327", "The mysterious, tender bond between a solitary titan and an injured white bird."),
            ("Act 5: The Solitude of Prometheus", "Why true visionaries must walk alone in the wilderness of their own minds.")
        ]
    },
    {
        "id": "ep_6",
        "topic": "Resonance and Vibration: The Power to Move the Earth",
        "focus": "Nikola Tesla's mechanical oscillators and telegeodynamics: tuning into the resonant frequency of buildings, bedrock, and the planet, and how micro-impulses compound into seismic force.",
        "thumbnail_title_1": "EARTH RESONANCE",
        "thumbnail_title_2": "VIBRATION & POWER",
        "thumbnail_hook": "Could a Pocket Device Shake a City?",
        "acts": [
            ("Act 1: The Rhythm of the Swing", "How tiny periodic impulses add together to create titanic, overwhelming power."),
            ("Act 2: The Manhattan Earthquake Experiment", "The day Tesla attached a pocket oscillator to an iron pillar and shook Lower Manhattan."),
            ("Act 3: Telegeodynamics: Communicating Through the Bedrock", "Sending seismic acoustic messages and energy through the core of the globe."),
            ("Act 4: Tuning to the Earth's Electromagnetic Pulse", "Discovering terrestrial stationary waves decades before the Schumann resonance."),
            ("Act 5: The Symphony of the Cosmos", "Why everything in existence is an instrument waiting to be tuned.")
        ]
    },
    {
        "id": "ep_7",
        "topic": "Signals from the Cosmos: The Colorado Springs Lightning Experiments",
        "focus": "The 1899 Colorado Springs high-voltage laboratory: artificial lightning bolts 130 feet long, the magnifying transmitter, and the interception of rhythmic extraterrestrial pulses.",
        "thumbnail_title_1": "SIGNALS FROM SPACE",
        "thumbnail_title_2": "COLORADO SPRINGS",
        "thumbnail_hook": "Who Was Tesla Contacting?",
        "acts": [
            ("Act 1: High Altitude Storms on the Colorado Plateau", "Building a cathedral of lightning beneath Pikes Peak to conquer electrical voltage."),
            ("Act 2: The Magnifying Transmitter", "Generating millions of volts and thunderclaps audible fifteen miles away."),
            ("Act 3: The Interception of the Unknown", "Hearing rhythmic mathematical clicks: one, two, three — a voice from deep space."),
            ("Act 4: The Ridicule of the Scientific Establishment", "How the world mocked Tesla's claim of extraterrestrial intelligent contact."),
            ("Act 5: The Cosmic Horizon of Humanity", "Why man is not alone in the vast electromagnetic ocean of the stars.")
        ]
    },
    {
        "id": "ep_8",
        "topic": "The Promethean Tragedy: Forgotten in Room 3327 and the Redemption of Time",
        "focus": "The final quiet chapter of Nikola Tesla at the Hotel New Yorker: the teleforce beam, the seizure of his trunks by the Alien Property Custodian, and his prophetic vindication across history.",
        "thumbnail_title_1": "THE FINAL SECRET",
        "thumbnail_title_2": "ROOM 3327",
        "thumbnail_hook": "The Future Was His",
        "acts": [
            ("Act 1: The Twilight of an Inventor", "Feeding pigeons in Bryant Park while living on warm milk and crackers in Room 3327."),
            ("Act 2: The Teleforce Weapon: A Shield Against War", "Inventing the macroscopic particle beam to render national borders impregnable."),
            ("Act 3: The Cold January Night of 1943", "The silent passing of an impoverished titan who gave humanity the electric age."),
            ("Act 4: The Seizure of the Trunks", "The FBI, the Alien Property Custodian, and the classified blueprints of a visionary."),
            ("Act 5: The Eternal Triumph of Nikola Tesla", "'The present is theirs; the future, for which I really worked, is mine.'")
        ]
    },
    {
        "id": "ep_9",
        "topic": "The Philadelphia Experiment: Tesla, Invisibility, and the Myth of the Vanished Ship",
        "focus": "The enduring legend of the 1943 naval invisibility tests: Tesla\u2019s rumored early role, unified field theory mythology, and what the documented historical record actually shows.",
        "thumbnail_title_1": "THE VANISHED SHIP",
        "thumbnail_title_2": "INVISIBLE NAVY",
        "thumbnail_hook": "Did Tesla Make a Ship Disappear?",
        "acts": [
            ("Act 1: The Legend of the Eldridge", "A warship shrouded in green fog, sailors embedded in bulkheads, and a secret 1943 experiment."),
            ("Act 2: Tesla\u2019s Unified Field Obsession", "The quest for a theory uniting gravity and electromagnetism that outlived its creator."),
            ("Act 3: Resonance and the Veil of Matter", "Could tuned electromagnetic fields ever bend light and perception around solid steel?"),
            ("Act 4: Fact, Fiction, and the Navy\u2019s Denial", "Declassified logs, contradictory witnesses, and the official record that says it never happened."),
            ("Act 5: The Eternal Allure of the Impossible", "Why humanity needs Tesla myths: the inventor as modern Prometheus beyond the grave.")
        ]
    },
    {
        "id": "ep_10",
        "topic": "The Death Ray and the Peace Beam: Tesla\u2019s Vision to End All War",
        "focus": "Tesla\u2019s teleforce particle beam: a defensive shield of charged pellets meant to make borders impregnable and war itself obsolete.",
        "thumbnail_title_1": "THE DEATH RAY",
        "thumbnail_title_2": "PEACE BEAM",
        "thumbnail_hook": "The Weapon That Could End War?",
        "acts": [
            ("Act 1: A Beam to End All Wars", "An 84-year-old inventor offers world leaders a weapon no army could withstand."),
            ("Act 2: The Physics of Teleforce", "Macroscopic charged particles accelerated to staggering velocities through open air."),
            ("Act 3: Letters to Kings and Presidents", "Tesla\u2019s appeals to America, Britain, and the League of Nations \u2014 all politely ignored."),
            ("Act 4: The League of Impenetrable Borders", "A world where every nation is an unassailable fortress, and invasion is suicide."),
            ("Act 5: The Prophet of Defensive Peace", "Peace not through disarmament, but through defense so absolute that aggression dies.")
        ]
    }
]


def _history_records():
    records = []
    seen_files = set()
    for filename in ("published_videos.json", "history.json"):
        path = os.path.join(config.BASE_DIR, filename)
        if not os.path.exists(path):
            continue
        try:
            with open(path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
        except Exception:
            continue
        if not isinstance(data, list):
            continue
        for item in data:
            if not isinstance(item, dict):
                continue
            key = item.get("video_file") or (item.get("date", "") + str(item.get("episode", "")))
            if key in seen_files:
                continue
            seen_files.add(key)
            records.append(item)
    return records


def load_history_topics():
    topics = []
    seen = set()
    for record in _history_records():
        topic = (record.get("topic") or "").strip()
        key = topic.lower()
        if topic and key not in seen:
            seen.add(key)
            topics.append(topic)
    return topics


def load_history_hashes():
    return {record["dialogue_hash"] for record in _history_records() if record.get("dialogue_hash")}


def generate_full_podcast_story(target_minutes=20.0, topic=None, ep_num=1):
    print(f"[StoryGenerator] Preparing an original episode #{ep_num} (Target: {target_minutes:.1f} mins)...")
    return generate_story(
        ep_num=ep_num,
        curriculum=TESLA_CURRICULUM,
        past_topics=load_history_topics(),
        past_hashes=load_history_hashes(),
        topic=topic,
        target_minutes=target_minutes,
    )


def generate_metadata(topic, total_duration_sec, chapters, ep_num=1, story=None):
    payload = dict(story or {})
    payload["topic"] = payload.get("topic") or topic
    payload["chapters"] = chapters
    return build_metadata(payload, total_duration_sec, ep_num)
