# Canonical copy: D:\Agent work\shared-core\speech_text.py. Edit there, then re-copy into each
# project's vendor/ folder (tts-reader-local, discord-summariser). See shared-core/README.md.
"""Rewrite text so Kokoro TTS reads it the way a person would say it.

    normalize_for_speech(text, finance=False) -> text

Kokoro's pronunciation front end (misaki) misreads several common formats. Each rule here was
found by printing Kokoro's phonemes (what it will actually say) for real text:
    "-3 degrees"   -> "degrees"            (the minus AND the number vanish)
    "+8.6%"        -> "plus eight six percent"   (a leading sign drops the decimal point)
    "$14,800/MWh"  -> "fourteen, eight hundred slash M W H"
    "Version 3.10" -> "three point one"    (drops the trailing zero)
    "7:00 pm"      -> "seven zero zero pm";  "08:00" -> "zero eight zero zero"
    "7am"          -> "seven am" (the word);  "US$1,000" -> "us one thousand dollars"
    "50k", "30x", "70M" -> "fifty K", "thirty ex", "seventy M"
    "170 - 172"    -> "170,172";  "Jan-27 $150 calls" -> "$27,150 calls"
    "tts_reader.py", "huggingface.co" -> every "." read as a sentence break
    "VIX", "KOSPI" -> spelled letter by letter;  "GIS", "MU" (tickers) -> "geez", "mew"
Each rule only fires next to a number (or on a known word), so ordinary text is left alone.
Formats Kokoro already reads well ("$42.10", "38%", "2026", "Q3 FY26") are not touched.

finance=True adds rules that only make sense in market text: tickers that Kokoro would read as
words are spelled out (TICKERS_SPELLED), and option shorthand "40c"/"10p" becomes "40 call".

To check a rule, print the phonemes rather than trusting a transcript:
    from kokoro import KPipeline
    p = KPipeline(lang_code="a", model=False)
    print(" ".join(r.phonemes for r in p(normalize_for_speech("..."))))
"""
import re

# ---------------------------------------------------------------------------
# Tables (extend these)
# ---------------------------------------------------------------------------
UNITS = {  # abbreviation (case-sensitive) -> (singular, plural)
    "TWh": ("terawatt hour", "terawatt hours"),
    "GWh": ("gigawatt hour", "gigawatt hours"),
    "MWh": ("megawatt hour", "megawatt hours"),
    "kWh": ("kilowatt hour", "kilowatt hours"),
    "TW": ("terawatt", "terawatts"),
    "GW": ("gigawatt", "gigawatts"),
    "MW": ("megawatt", "megawatts"),
    "kW": ("kilowatt", "kilowatts"),
    "kV": ("kilovolt", "kilovolts"),
    "GHz": ("gigahertz", "gigahertz"),
    "MHz": ("megahertz", "megahertz"),
    "kHz": ("kilohertz", "kilohertz"),
    "Hz": ("hertz", "hertz"),
    "°C": ("degree Celsius", "degrees Celsius"),
    "°F": ("degree Fahrenheit", "degrees Fahrenheit"),
    "km/h": ("kilometre per hour", "kilometres per hour"),
    "km": ("kilometre", "kilometres"),
    "kg": ("kilogram", "kilograms"),
    "TB": ("terabyte", "terabytes"),
    "GB": ("gigabyte", "gigabytes"),
    "MB": ("megabyte", "megabytes"),
}

# Capitals Kokoro would spell letter by letter, but people say as a word.
SAY_AS_WORD = {"VIX": "Vix", "KOSPI": "Kospi", "EBITDA": "Ebitda", "FINRA": "Finra"}

# finance=True: tickers Kokoro would read as an English word ("GIS" -> "geez", "MU" -> "mew").
# The dotted form makes it say the letters. Tickers people say as words (ANT, APP, DASH, TRIP,
# BUG) are deliberately left out.
TICKERS_SPELLED = {"GIS", "HAS", "NOW", "NET", "MU"}

CURRENCY_PREFIXES = {"US": "US", "A": "Australian", "AU": "Australian", "C": "Canadian",
                     "CA": "Canadian", "HK": "Hong Kong", "NZ": "New Zealand", "S": "Singapore"}

_MAGNITUDES = {"bn": "billion", "billion": "billion", "b": "billion",
               "mn": "million", "million": "million", "m": "million",
               "tn": "trillion", "trillion": "trillion", "t": "trillion", "k": "thousand"}

_MONTHS = {"Jan": "January", "Feb": "February", "Mar": "March", "Apr": "April", "May": "May",
           "Jun": "June", "Jul": "July", "Aug": "August", "Sep": "September",
           "Sept": "September", "Oct": "October", "Nov": "November", "Dec": "December"}

_FILE_EXT_SPOKEN = {  # extension -> how to say it; extensions not listed are said as written
    "py": "py", "md": "md", "txt": "text", "json": "json", "csv": "csv", "pdf": "pdf",
    "html": "html", "htm": "htm", "css": "css", "js": "js", "ts": "ts", "tsx": "tsx",
    "jsx": "jsx", "yaml": "yaml", "yml": "yaml", "toml": "toml", "ini": "ini", "cfg": "cfg",
    "log": "log", "bat": "bat", "ps1": "ps1", "exe": "exe", "dll": "dll", "zip": "zip",
    "docx": "docx", "xlsx": "xlsx", "pptx": "pptx", "png": "png", "jpg": "jpeg",
    "jpeg": "jpeg", "gif": "gif", "svg": "svg", "wav": "wave", "mp3": "mp3", "mp4": "mp4",
    "ipynb": "I P Y N B", "gguf": "gguf", "onnx": "onnx", "safetensors": "safetensors",
    "rs": "rs", "sql": "sql", "xml": "xml", "sh": "sh",
}
# Web domains need a recognised ending, so ordinary "word.word" typos aren't caught. File
# extensions are matched first, so "README.md" is a file, not a domain.
_TLDS = ("com|org|net|io|ai|co|dev|app|gov|edu|au|uk|nz|ca|us|de|fr|cn|jp|in|eu|xyz|info|tv"
         "|gg|ly")
# Two-letter name parts Kokoro would read as a word ("au" -> "oh", "ai" -> "eye"): spell them.
_SPELL_OUT = {"ai": "A I", "au": "A U", "io": "I O", "uk": "U K", "nz": "N Z", "us": "U S",
              "eu": "E U", "tv": "T V", "gg": "G G", "ly": "L Y", "de": "D E", "fr": "F R",
              "cn": "C N", "jp": "J P", "ca": "C A", "in": "I N"}

# ---------------------------------------------------------------------------
# Patterns
# ---------------------------------------------------------------------------
_UNIT_ALT = "|".join(re.escape(u) for u in sorted(UNITS, key=len, reverse=True))
_NUMBER = r"\d[\d,]*(?:\.\d+)?"
_MAG_ALT = r"(?i:bn|billion|b|mn|million|m|tn|trillion|t|k)"
_MONTH_ALT = "|".join(sorted(_MONTHS, key=len, reverse=True))

_EMAIL = re.compile(r"(?<![\w.+-])([\w.+-]+)@([\w-]+(?:\.[\w-]+)+)(?![\w-])")
_URL = re.compile(
    rf"(?<![\w@/.-])(?:https?://)?(?:www\.)?((?:[a-z0-9-]+\.)+(?:{_TLDS}))(?![\w-])"
    r"(/[^\s?#]*)?([?#]\S*)?", re.I)
_FILE = re.compile(
    rf"(?<![\w@/.\\-])((?:[\w-]+[/\\])*[\w-]+(?:\.[\w-]+)*)\.({'|'.join(_FILE_EXT_SPOKEN)})(?![\w-])",
    re.I)
_VERSION = re.compile(r"\b(version|ver\.|v|python|py|node|release)\s?(-?)(\d+(?:\.\d+)+)\b", re.I)
_PHONE = re.compile(r"(?<![\w+])((?:\+\d{1,3}|0\d{1,3})(?: \d{2,4}){2,3})(?!\w)")
_CURRENCY = re.compile(
    rf"(?<![\w$])({'|'.join(sorted(CURRENCY_PREFIXES, key=len, reverse=True))})\$"
    rf"({_NUMBER})(?:\s?({_MAG_ALT})\b)?")
_MONEY_MAGNITUDE = re.compile(rf"\$(\d+(?:\.\d+)?)\s?({_MAG_ALT})\b")
_OPTION = re.compile(r"(?<![\w.])(\$?\d+(?:\.\d+)?)([cp])\b")
_BARE_MAGNITUDE = re.compile(r"(?<=\d)(bn|mn|tn|[MBTk])\b")
_MULTIPLE = re.compile(r"(?<=\d)x\b")
_UNIT_PAIR = re.compile(rf"({_NUMBER}\s?(?:{_UNIT_ALT}))\s?/\s?(?={_NUMBER}\s?(?:{_UNIT_ALT})(?!\w))")
_PER_UNIT = re.compile(rf"(\$?)/({_UNIT_ALT})(?!\w)")
_NUMBER_UNIT = re.compile(rf"(?<![\w.])({_NUMBER})\s?({_UNIT_ALT})(?![\w/])")
_EXPIRY = re.compile(rf"\b({_MONTH_ALT})-(\d{{1,2}})\b(\s*(?=\$))?")
_NEGATIVE = re.compile(r"(?<![\w.])[-−](?=\$?\d)")
_PLUS = re.compile(r"(?<![\w.+])\+(?=\$?\d)")
_RANGE = re.compile(r"(?<![\w.-])(\d+(?:\.\d+)?)\s?[-–]\s?(\d+(?:\.\d+)?)(?![\w-]|\.\d)")
# "am"/"pm" or "a.m."/"p.m.". A full stop straight after "pm" is the sentence's own and is left
# in the text; the last dot of "p.m." is taken, and given back only at the end of a line.
_AMPM = r"(?:[ap]\.m\.?|[ap]m\b)"
_TIME = re.compile(rf"(?<![\d:])([01]?\d|2[0-3]):([0-5]\d)(?![\d:])(\s?{_AMPM})?(?=(\s*$)?)", re.I | re.M)
_HOUR_AMPM = re.compile(rf"(?<![\d:.])(1[0-2]|0?[1-9])\s?({_AMPM})(?=(\s*$)?)", re.I | re.M)
_DECIMAL = re.compile(r"(?<![\d$£€,.])(\d+)\.(\d+)(?!\d|\.\d)")
_SAY_AS_WORD = re.compile(rf"\b({'|'.join(SAY_AS_WORD)})\b")


# ---------------------------------------------------------------------------
# How each match is said
# ---------------------------------------------------------------------------
def _say_words(part, domain_label=False):
    """'gradium-ai' -> 'gradium A I': hyphens and underscores become spaces.

    ALL-CAPS words of 5+ letters are lowercased so they are read as words ("README",
    "CHECKLIST"); Kokoro spells out anything in capitals. "ai" is always spelled out; other
    two-letter codes ("au", "uk", "io") only as a web-domain label, where they can't be words.
    """
    words = []
    for w in re.split(r"[-_]+", part):
        if not w:
            continue
        low = w.lower()
        if low == "ai" or (domain_label and low in _SPELL_OUT):
            w = _SPELL_OUT[low]
        elif w.isupper() and len(w) >= 5:
            w = low
        words.append(w)
    return " ".join(words)


def _say_email(m):
    user, domain = m.group(1), m.group(2)
    return (" dot ".join(_say_words(p) for p in user.split("."))
            + " at " + " dot ".join(_say_words(p, domain_label=True) for p in domain.split(".")))


def _say_url(m):
    domain, path, query = m.group(1), m.group(2) or "", m.group(3) or ""
    # Sentence punctuation after the address isn't part of it: give it back. The query string
    # ("?ref=newsletter") and fragment ("#top") are dropped, so only their tail matters.
    tail_source = query or path
    trail = tail_source[len(tail_source.rstrip(".,;:!)'\"")):]
    if not query:
        path = path[:len(path) - len(trail)]
    spoken = " dot ".join(_say_words(p, domain_label=True) for p in domain.split("."))
    for seg in (s for s in path.split("/") if s):
        spoken += " slash " + _say_file_or_words(seg)
    return spoken + trail


def _say_file_or_words(seg):
    m = _FILE.fullmatch(seg)
    return _say_file(m) if m else " dot ".join(_say_words(p) for p in seg.split("."))


def _say_file(m):
    path, ext = m.group(1), m.group(2)
    parts = re.split(r"[/\\]", path)
    name = " slash ".join(" dot ".join(_say_words(p) for p in part.split(".")) for part in parts)
    return f"{name} dot {_FILE_EXT_SPOKEN[ext.lower()]}"


def _say_version(m):
    word, dash, number = m.group(1), m.group(2), m.group(3)
    return f"{word} {'dash ' if dash else ''}{' point '.join(number.split('.'))}"


def _say_phone(m):
    spoken = []
    for g in m.group(1).split(" "):
        spoken.append(("plus " if g.startswith("+") else "") + " ".join(g.lstrip("+")))
    return ", ".join(spoken)


def _say_currency(m):
    # "US$1,000" -> "1,000 US dollars"; "A$2.5bn" -> "2.5 billion Australian dollars";
    # with cents, "C$3.13" -> "$3.13 Canadian" (Kokoro reads "$3.13" as "3 dollars and 13 cents")
    prefix, number, mag = m.group(1), m.group(2), m.group(3)
    if mag:
        return f"{number} {_MAGNITUDES[mag.lower()]} {CURRENCY_PREFIXES[prefix]} dollars"
    if "." in number:
        return f"${number} {CURRENCY_PREFIXES[prefix]}"
    return f"{number} {CURRENCY_PREFIXES[prefix]} dollars"


def _say_unit(m):
    number, unit = m.group(1), m.group(2)
    singular, plural = UNITS[unit]
    return f"{number} {singular if number.replace(',', '') == '1' else plural}"


def _say_expiry(m):
    # "Jan-27 $150 calls" -> "January 27, $150 calls" (the comma stops "27 $150" merging)
    return f"{_MONTHS[m.group(1)]} {m.group(2)}" + (", " if m.group(3) is not None else "")


def _say_time(m):
    # "AM"/"PM" in capitals: Kokoro says "A M" for those, but sometimes the word "am" for "am".
    hour_text, minute, ampm = m.group(1), m.group(2), m.group(3) or ""
    hour = int(hour_text)
    ampm = ampm.strip().replace(".", "").upper()
    if not ampm and hour_text.startswith("0"):
        # A 24-hour time with a leading zero is a morning time: "08:13" -> "8 13 AM"
        # (Kokoro said "zero eight thirteen"). "00:30" -> "12 30 AM".
        ampm, hour = "AM", hour or 12
    if minute == "00":
        if ampm:
            spoken = f"{hour}"
        else:
            spoken = f"{hour} o'clock" if hour <= 12 else f"{hour} hundred"
    elif minute.startswith("0"):
        spoken = f"{hour} oh {minute[1]}"
    else:
        spoken = f"{hour} {minute}"
    return (f"{spoken} {ampm}" if ampm else spoken) + _line_end_dot(m, 3)


def _line_end_dot(m, group):
    # "...at 7 p.m." at the end of a line: the dot the pattern took was also the full stop.
    return "." if m.group(group) and m.group(group).endswith(".") and m.group(group + 1) is not None else ""


def _say_hour_ampm(m):
    return f"{int(m.group(1))} {m.group(2)[0].upper()}M" + _line_end_dot(m, 2)


def normalize_for_speech(text, finance=False):
    """Rewrite numbers, units, money, times, phone numbers, file names, web addresses and
    version numbers into words Kokoro reads correctly. finance=True adds the market-text rules
    (ticker spelling, option shorthand)."""
    # Addresses and names first: they contain dots and digits the number rules would grab.
    text = _EMAIL.sub(_say_email, text)
    text = _URL.sub(_say_url, text)
    text = _FILE.sub(_say_file, text)
    text = _VERSION.sub(_say_version, text)
    text = _PHONE.sub(_say_phone, text)
    # Money and magnitudes
    text = _CURRENCY.sub(_say_currency, text)
    text = _MONEY_MAGNITUDE.sub(
        lambda m: f"{m.group(1)} {_MAGNITUDES[m.group(2).lower()]} dollars", text)
    if finance:
        text = _OPTION.sub(lambda m: f"{m.group(1)} {'call' if m.group(2) == 'c' else 'put'}", text)
    text = _BARE_MAGNITUDE.sub(lambda m: " " + _MAGNITUDES[m.group(1).lower()], text)
    text = _MULTIPLE.sub(" times", text)
    # Units
    text = _UNIT_PAIR.sub(lambda m: m.group(1) + ", ", text)   # "100 MW / 200 MWh": a size pair, not "per"
    text = _PER_UNIT.sub(
        lambda m: (" dollars" if m.group(1) else "") + " per " + UNITS[m.group(2)][0], text)
    text = _NUMBER_UNIT.sub(_say_unit, text)
    # Dates, signs, ranges, times
    text = _EXPIRY.sub(_say_expiry, text)
    text = _NEGATIVE.sub("minus ", text)
    text = _PLUS.sub("plus ", text)
    text = _RANGE.sub(r"\1 to \2", text)
    text = _TIME.sub(_say_time, text)
    text = _HOUR_AMPM.sub(_say_hour_ampm, text)
    text = _DECIMAL.sub(lambda m: f"{m.group(1)} point {' '.join(m.group(2))}", text)
    # Words
    text = _SAY_AS_WORD.sub(lambda m: SAY_AS_WORD[m.group(1)], text)
    if finance:
        # "MU" -> "M.U." (a sentence-ending "MU." keeps one full stop)
        text = re.sub(rf"\b({'|'.join(sorted(TICKERS_SPELLED))})\b\.?",
                      lambda m: ".".join(m.group(1)) + ".", text)
    return text
