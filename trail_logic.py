TRAIL_KEYS = ["id", "name", "type", "surface", "level", "length",
              "address", "notes", "lat", "lon"]

LENGTH_UNIT = "mi"

REQUIRE_AMENITIES = True


def _text(value):
    return "" if value is None else str(value).strip()


def _number(value):
    if value is None or value == "":
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def row_to_trail(row):
    if len(row) != len(TRAIL_KEYS):
        raise ValueError("Expected %d columns from TrailInfo but got %d."
                         % (len(TRAIL_KEYS), len(row)))
    t = dict(zip(TRAIL_KEYS, row))
    return {
        "id": t["id"],
        "name": _text(t["name"]),
        "type": _text(t["type"]),
        "surface": _text(t["surface"]),
        "level": _text(t["level"]),
        "length": _number(t["length"]),
        "address": _text(t["address"]),
        "notes": _text(t["notes"]),
        "lat": _number(t["lat"]),
        "lon": _number(t["lon"]),
    }


def format_length(length):
    if length is None:
        return "-"
    text = ("%.2f" % length).rstrip("0").rstrip(".")
    return f"{text} {LENGTH_UNIT}"


def unique_values(trails, key):
    seen = {}
    for t in trails:
        value = t.get(key, "")
        if value and value.lower() not in seen:
            seen[value.lower()] = value
    return sorted(seen.values(), key=str.lower)


def filter_trails(trails, search_text="", types=None, surfaces=None):
    words = _text(search_text).lower().split()
    types = {v.lower() for v in (types or [])}
    surfaces = {v.lower() for v in (surfaces or [])}
    result = []
    for t in trails:
        if types and t["type"].lower() not in types:
            continue
        if surfaces and t["surface"].lower() not in surfaces:
            continue
        haystack = " ".join([t["name"], t["type"], t["surface"], t["level"],
                             t["address"], t["notes"]]).lower()
        if all(w in haystack for w in words):
            result.append(t)
    return result


def sort_trails(trails, key, ascending=True):
    def sort_key(t):
        value = t.get(key)
        empty = value is None or value == ""
        if isinstance(value, (int, float)):
            return (empty, 0, value, "")
        return (empty, 1, 0, str(value or "").lower())

    present = [t for t in trails if not (t.get(key) is None or t.get(key) == "")]
    missing = [t for t in trails if (t.get(key) is None or t.get(key) == "")]
    present.sort(key=sort_key, reverse=not ascending)
    return present + missing


def trail_summary(t):
    parts = [t["type"], t["surface"]]
    if t["level"]:
        parts.append(t["level"])
    if t["length"] is not None:
        parts.append(format_length(t["length"]))
    line = " \u2022 ".join(p for p in parts if p)
    if t["address"]:
        line += "   |   " + t["address"]
    return line


def _match_known(value, known):
    for k in known or []:
        if k.lower() == value.lower():
            return k
    return None


def validate_trail_form(values, known=None, enums=None, max_len=None):
    known = known or {}
    enums = enums or {}
    max_len = max_len or {}
    errors = {}
    clean = {}

    for key in ("name", "type", "surface", "level", "address", "notes"):
        clean[key] = _text(values.get(key))

    required = ["name", "type", "surface", "address"]
    if REQUIRE_AMENITIES:
        required.append("notes")
    labels = {"name": "Name", "type": "Type", "surface": "Surface",
              "address": "Trailhead address", "notes": "Amenities"}
    for key in required:
        if not clean[key]:
            errors[key] = f"{labels[key]} is required."

    for key in ("type", "surface", "level"):
        if clean[key]:
            allowed = enums.get(key)
            if allowed:
                match = _match_known(clean[key], allowed)
                if match is None:
                    errors[key] = "Must be one of: " + ", ".join(allowed)
                else:
                    clean[key] = match
            else:
                match = _match_known(clean[key], known.get(key))
                if match is not None:
                    clean[key] = match

    for key, limit in max_len.items():
        if key in clean and len(clean[key]) > limit and key not in errors:
            errors[key] = f"Too long (max {limit} characters)."

    raw_length = _text(values.get("length"))
    if raw_length:
        length = _number(raw_length)
        if length is None or length < 0:
            errors["length"] = "Length must be a number (0 or more)."
        else:
            clean["length"] = length
    else:
        clean["length"] = None

    for key, low, high, label in (("lat", -90, 90, "Latitude"), ("lon", -180, 180, "Longitude")):
        raw = _text(values.get(key))
        number = _number(raw)
        if not raw:
            errors[key] = f"{label} is required (use Find on map)."
        elif number is None or not (low <= number <= high):
            errors[key] = f"{label} must be a number between {low} and {high}."
        else:
            clean[key] = number

    return clean, errors


def validate_comment(name, comment, max_name=None, max_comment=None):
    name = _text(name)
    comment = _text(comment)
    if not name:
        return name, comment, "Please enter your name."
    if not comment:
        return name, comment, "Please write a comment."
    if max_name and len(name) > max_name:
        return name, comment, f"Name is too long (max {max_name} characters)."
    if max_comment and len(comment) > max_comment:
        return name, comment, f"Comment is too long (max {max_comment} characters)."
    return name, comment, None
