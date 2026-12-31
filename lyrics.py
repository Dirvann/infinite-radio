"""Invents songs to sing, with a language model (local.py), or takes your own words."""
import random, re
import local
LANGUAGES = {"en": "English", "nl": "Dutch", "fr": "French", "de": "German", "es": "Spanish", "it": "Italian", "pt": "Portuguese", "ja": "Japanese", "ko": "Korean"}
VOICES = {"": "clear expressive vocals", "female": "female vocals, clear and expressive", "male": "male vocals, clear and expressive", "duet": "male and female duet vocals", "choir": "choir vocals", "rap": "rap vocals, rhythmic flow"}
ORDER = ("verse1", "chorus", "verse2", "chorus", "bridge", "chorus")
NAMES = {"verse1": "Verse 1", "verse2": "Verse 2", "chorus": "Chorus", "bridge": "Bridge"}
RULES = """You write song lyrics that sing well: a title, two verses, a chorus and a bridge.
Match the music. Rap: tight rhymes, attitude, slang, 8 to 12 syllables a line. Anything else: 5 to 9 syllables a line, a steady rhythm. Lines end on rhymes a listener hears.
Say plain things a real person would say. Use one place, objects you can touch, small things that happen. The second verse moves the story on. The chorus is simple, easy to remember, and repeats the title.
Forbidden words: neon, echo, whisper, shadow, gleam, dream, divine, fading, silver, decree, destiny, embrace.
Example of the plain style: "Peel it slow beneath the sign / Curling in one crooked line / Smells like your kitchen, like your hands / Sticky thumbs and rubber bands".
Only words to sing in the lines. Write original lyrics, never lines of existing songs, and name no artists."""
# A small model writes the same song every time unless it starts somewhere else
PLACES = ["a kitchen", "a bus stop", "a rooftop", "a parked car", "a laundromat", "a beach in winter", "a train platform", "a back garden", "a gas station", "an empty school", "a staircase", "a market", "a hospital corridor", "a bridge", "a barber shop", "a campsite", "a corner shop", "a football field", "a ferry", "a motel"]
THINGS = ["a borrowed jacket", "a broken watch", "a bag of oranges", "an old bicycle", "a wrong number", "a dog on a rope", "a half-eaten sandwich", "a map", "a red umbrella", "a voicemail", "a pair of keys", "a photograph", "a cheap guitar", "a jar of coins", "wet shoes", "a birthday cake", "a flat tyre", "a paper crown", "a radio", "a ladder"]
TELLERS = ["someone talking to an old friend", "someone who just left", "someone who is proud", "two people joking", "someone who can't sleep", "a kid grown up", "someone making a promise", "someone who is angry but laughing", "someone remembering a summer", "someone starting over"]
plain = lambda title: set(re.findall(r"\w+", title.lower())) - {"the", "a", "an", "my", "of", "in", "on", "and", "de", "het", "een"}
def repeats(title, before):
    words = plain(title)
    return any(words == plain(b) or len(words & plain(b)) >= 2 for b in before)

LINES = {"type": "array", "items": {"type": "string", "maxLength": 90}, "minItems": 4, "maxItems": 4}
SHAPE = {"type": "object", "properties": {"title": {"type": "string", "maxLength": 50}, "verse1": LINES, "chorus": LINES, "verse2": LINES, "bridge": LINES}, "required": ["title", "verse1", "chorus", "verse2", "bridge"]}

class LyricsError(RuntimeError): pass
clean = lambda line: re.sub(r"\s+", " ", re.sub(r"[\[\]{}*_#]", "", str(line))).strip()[:120]

def own(text):
    """Your own words as a song, when there are at least three lines or a [Verse] mark. Otherwise None: then it is a subject to write about."""
    lines = [l.strip() for l in text.strip().splitlines()]
    if len([l for l in lines if l]) < 3 and "[" not in text: return None
    parts, name, block = [], "", []
    def close():
        nonlocal block
        for i in range(0, len(block), 4): parts.append({"name": name or f"Verse {len(parts) + 1}", "lines": block[i:i + 4]})
        block = []
    for line in lines:
        mark = re.fullmatch(r"[\[(]([^\])]{2,30})[\])]:?|((?:verse|chorus|bridge|refrein|couplet|intro|outro|hook|pre-chorus)\s*\d*)\s*:?", line, re.I)
        if mark: close(); name = (mark.group(1) or mark.group(2)).strip().capitalize()
        elif not line: close(); name = ""
        elif clean(line): block.append(clean(line))
    close()
    return {"title": parts[0]["lines"][0][:60], "parts": parts, "own": True} if parts else None

def write(style, about, language, before=()):
    """{title, parts: [{name, lines}]}. Takes 10 to 45 seconds."""
    ask = f"Write it in {LANGUAGES.get(language, 'English')}. Music: {style[:400] or 'free'}. About: {about[:400] or 'a small moment'}."
    for _ in range(3):
        start = f" It is told by {random.choice(TELLERS)}. Work in {random.choice(PLACES)} and {random.choice(THINGS)}."
        try: song = local.ask(RULES, ask + start, SHAPE, 520, 1.0)
        except local.LocalError as error: raise LyricsError(f"{error}, so this stays instrumental for now") from error
        if not repeats(song.get("title", ""), before): break
    parts = [{"name": NAMES[k], "lines": [clean(l).rstrip(".,;") for l in song.get(k, []) if clean(l)]} for k in ORDER]
    if any(len(p["lines"]) < 2 for p in parts): raise LyricsError("The writer gave no usable song. Try another subject")
    return {"title": clean(song.get("title", ""))[:60] or parts[1]["lines"][0], "parts": parts, "own": False}

def sheet(parts): return "\n\n".join(f"[{p['name']}]\n" + "\n".join(p["lines"]) for p in parts)
