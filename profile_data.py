from io import BytesIO
import re
from threading import BoundedSemaphore
from uuid import UUID
import warnings

from PIL import Image, ImageOps, PngImagePlugin, UnidentifiedImageError


GENDERS = {
    "man": "Mann",
    "women": "Kvinne",
    "non_binary": "Ikke-binær",
    "other": "Annet",
    "custom": "Beskriv selv",
}
ATTRACTION_OPTIONS = {
    "women": "Kvinner",
    "men": "Menn",
    "non_binary": "Ikke-binære",
    "everyone": "Alle",
}
INTENT_OPTIONS = {
    "date": "Leter etter en date",
    "meet_people": "Vil bli kjent med nye mennesker",
}
INTEREST_GROUPS = {
    "Sport og friluftsliv": {
        "football": "Fotball", "climbing": "Klatring", "hiking": "Turer",
        "fitness": "Trening", "skating": "Skating", "swimming": "Svømming",
    },
    "Kunst og kultur": {
        "music": "Musikk", "concerts": "Konserter", "film": "Film og serier",
        "reading": "Lesing", "theatre": "Teater", "dance": "Dans",
    },
    "Kreative hobbyer": {
        "photo": "Fotografi", "drawing": "Tegning", "design": "Design",
        "writing": "Skriving", "craft": "Håndarbeid", "instruments": "Spille instrument",
    },
    "Spill og teknologi": {
        "gaming": "Dataspill", "board_games": "Brettspill", "programming": "Programmering",
        "electronics": "Elektronikk",
    },
    "Mat og sosialt": {
        "cooking": "Matlaging", "baking": "Baking", "cafes": "Kafé",
        "travel": "Reise", "volunteering": "Frivillighet", "animals": "Dyr",
    },
}
INTERESTS = {slug: label for group in INTEREST_GROUPS.values() for slug, label in group.items()}
PROFILE_FIELDS = (
    "name", "age", "linje", "education_year", "gender", "custom_gender", "show_gender",
    "attraction_preferences", "connection_intents", "interest_slugs", "bio",
)
PHOTO_SLOTS = 6
MAX_INTERESTS = 12
MAX_UPLOAD_BYTES = 8 * 1024 * 1024
MAX_IMAGE_BYTES = 1024 * 1024
MAX_IMAGE_SIDE = 1600
IMAGE_FORMATS = ("JPEG", "PNG", "WEBP")
IMAGE_WORKERS = BoundedSemaphore(2)
Image.MAX_IMAGE_PIXELS = 20_000_000
PngImagePlugin.MAX_TEXT_MEMORY = MAX_IMAGE_BYTES
warnings.filterwarnings("error", category=Image.DecompressionBombWarning)


class PhotoValidationError(ValueError):
    pass


def form_value(form, name):
    return form.get(name, "").strip()


def validate_profile(form, programmes):
    errors = {}
    values = {
        key: form_value(form, key)
        for key in ("name", "age", "linje", "education_year", "gender", "custom_gender", "bio")
    }
    for key, options, maximum in (
        ("attraction_preferences", ATTRACTION_OPTIONS, len(ATTRACTION_OPTIONS)),
        ("connection_intents", INTENT_OPTIONS, len(INTENT_OPTIONS)),
        ("interest_slugs", INTERESTS, MAX_INTERESTS),
    ):
        selections = form.getlist(key)
        if len(selections) > maximum or len(set(selections)) != len(selections) or set(selections) - options.keys():
            errors[key] = f"Velg opptil {maximum} gyldige alternativer."
        values[key] = selections

    try:
        age = int(values["age"])
    except ValueError:
        age = 0
    if not 16 <= age <= 67:
        errors["age"] = "Alderen må være mellom 16 og 67 år."
    else:
        values["age"] = age

    if not 1 <= len(values["name"]) <= 60:
        errors["name"] = "Skriv inn et navn på maks 60 tegn."
    if values["linje"] not in programmes:
        errors["linje"] = "Velg en gyldig linje."
    if not re.fullmatch(r"Vg[123]|20[0-9]{2}|2100", values["education_year"]):
        errors["education_year"] = "Skriv Vg1, Vg2, Vg3 eller et årstall fra 2000 til 2100."
    if values["gender"] not in GENDERS:
        errors["gender"] = "Velg et gyldig kjønn."
    if values["gender"] == "custom":
        if not 1 <= len(values["custom_gender"]) <= 60:
            errors["custom_gender"] = "Skriv inn en beskrivelse på 1–60 tegn."
    else:
        values["custom_gender"] = None
    if len(values["bio"]) > 500:
        errors["bio"] = "Skriv maks 500 tegn."

    if "everyone" in values["attraction_preferences"] and len(values["attraction_preferences"]) != 1:
        errors["attraction_preferences"] = "Velg «Alle» eller ett eller flere av de andre alternativene."

    for key in ("name", "custom_gender", "bio"):
        if values[key] and any(ord(char) < 32 and char not in "\n\r\t" for char in values[key]):
            errors[key] = "Fjern ugyldige tegn."
    values["show_gender"] = form.get("show_gender") == "1"
    return values, errors


def normalize_photo(file):
    raw = file.stream.read(MAX_UPLOAD_BYTES + 1)
    if len(raw) > MAX_UPLOAD_BYTES:
        raise PhotoValidationError("Bildet kan være opptil 8 MB.")

    try:
        with IMAGE_WORKERS, Image.open(BytesIO(raw), formats=IMAGE_FORMATS) as uploaded:
            if getattr(uploaded, "is_animated", False):
                raise PhotoValidationError("Velg et stillbilde.")
            image = ImageOps.exif_transpose(uploaded)
            image.thumbnail((MAX_IMAGE_SIDE, MAX_IMAGE_SIDE), Image.Resampling.LANCZOS)
            pixels = image.convert("RGBA")
            clean = Image.new("RGB", pixels.size, "white")
            clean.paste(pixels, mask=pixels.getchannel("A"))

            for quality in (87, 76, 64, 50):
                with BytesIO() as output:
                    clean.save(output, format="JPEG", quality=quality, optimize=True)
                    if output.tell() <= MAX_IMAGE_BYTES:
                        return output.getvalue(), clean.width, clean.height
    except (Image.DecompressionBombWarning, Image.DecompressionBombError) as exc:
        raise PhotoValidationError("Bildet kan ha opptil 20 megapiksler.") from exc
    except PhotoValidationError:
        raise
    except (UnidentifiedImageError, OSError, SyntaxError, EOFError, OverflowError, ValueError, TypeError, IndexError) as exc:
        raise PhotoValidationError("Velg et gyldig JPEG-, PNG- eller WebP-bilde.") from exc
    raise PhotoValidationError("Velg et mindre bilde.")


def parse_photos(form, files):
    photos = []
    submitted_ids = set()
    occupied = set()
    errors = {}
    expected_uploads = {f"photo_file_{slot}" for slot in range(PHOTO_SLOTS)}
    if files.keys() - expected_uploads or any(len(files.getlist(key)) > 1 for key in files):
        return [], set(), {"photos": "Send maks ett bilde per plass."}

    for slot in range(PHOTO_SLOTS):
        error_key = f"photo_file_{slot}"
        existing_id = form_value(form, f"photo_id_{slot}")
        file = files.get(error_key)
        if existing_id:
            try:
                existing_id = UUID(existing_id)
            except ValueError:
                errors[error_key] = "Last inn siden på nytt for å redigere dette bildet."
                continue
            if existing_id in submitted_ids:
                errors[error_key] = "Hvert bilde kan bare brukes én gang."
                continue
            submitted_ids.add(existing_id)

        if form.get(f"photo_remove_{slot}") == "1" or not (existing_id or file):
            continue
        caption = form_value(form, f"photo_caption_{slot}")
        allowed_positions = {"0"} if slot == 0 else {"1", "2", "3", "4", "5"}
        raw_position = form.get(f"photo_position_{slot}", str(slot))
        if raw_position not in allowed_positions or int(raw_position) in occupied:
            errors[error_key] = "Velg en ledig plass for bildet."
            continue
        if len(caption) > 140 or "\x00" in caption:
            errors[error_key] = "Bildeteksten kan ha maks 140 gyldige tegn."
            continue
        position = int(raw_position)
        occupied.add(position)
        photos.append({"id": existing_id, "position": position, "caption": caption, "file": file, "slot": slot})

    return photos, submitted_ids, errors


def normalize_photo_uploads(photos):
    errors = {}
    for photo in photos:
        if photo["file"]:
            try:
                photo["image"] = normalize_photo(photo["file"])
            except PhotoValidationError as exc:
                errors[f'photo_file_{photo["slot"]}'] = str(exc)
    return errors


def public_card(profile, photos):
    gender = ""
    if profile.get("show_gender"):
        gender = profile.get("custom_gender") or GENDERS.get(profile.get("gender"), "")

    return {
        "user_id": profile.get("user_id"),
        "username": profile.get("username"),
        "name": profile.get("name", ""),
        "age": profile.get("age", ""),
        "education": " · ".join(filter(None, (profile.get("linje"), profile.get("education_year")))),
        "gender_label": gender,
        "bio": profile.get("bio", ""),
        "intents": [INTENT_OPTIONS[value] for value in profile.get("connection_intents", []) if value in INTENT_OPTIONS],
        "interests": [INTERESTS[value] for value in profile.get("interest_slugs", []) if value in INTERESTS],
        "primary": next((photo for photo in photos if photo["position"] == 0), None),
        "gallery": [photo for photo in photos if photo["position"] != 0],
    }
