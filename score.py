"""Reads whatever is typed or pasted: beat grids, chords, tempo, key and swing are taken out and played exactly; the rest describes the music."""
import math, re
import numpy as np
import chords as chordbook
RATE = chordbook.RATE
HIT = {"X": 1.0, "x": 0.62, "O": 1.0, "o": 0.7, "g": 0.3, "G": 0.4, "f": 0.7, "F": 0.9, "*": 0.8}
REST = "-._·–—"
# What a line plays, by its name: the first that fits
ROLES = [("kick", r"kick|\bbd\b|\bkd?\b|bass ?drum"), ("open", r"open|\boh\b"), ("rim", r"rim|side ?stick|cross ?stick|\brs\b|clave|wood"), ("ghost", r"ghost"), ("clap", r"clap|snap|\bcp\b"),
         ("snare", r"snare|\bsd?\b|\bsn\b|brush"), ("ride", r"ride|\brd\b|crash|cymbal|\bcc\b|\bcr\b"), ("hat", r"hat|\bhh?\b|\bch\b"), ("shaker", r"shak|tamb|maraca|cabasa"), ("tom", r"tom|\b[lmhf]t\b|conga|bongo|perc|taiko|djembe|timpani"),
         ("bass", r"bass|sub|808|\bcello"), ("keys", r"rhodes|piano|keys|epiano|\bep\b|organ|wurl|guitar|\bgtr\b|harp|chord|stab|pad|string|synth|marimba|vibes|brass|horn|lute|comp|clav")]
SOUND = {"kick": "kick drum", "open": "open hi-hat", "rim": "rimshot", "ghost": "soft ghost notes on the snare", "clap": "claps", "snare": "snare", "ride": "ride cymbal", "hat": "closed hi-hat", "shaker": "shaker", "tom": "percussion", "bass": "bass"}
NAMES = {"rhodes": "Rhodes electric piano", "ep": "electric piano", "wurli": "Wurlitzer electric piano", "gtr": "guitar", "keys": "keyboard", "chords": "chords", "comp": "comping chords"}
PACE = [(r"(?:very|really|extremely|super) slow|largo", 56), (r"(?:very|really|extremely|super) fast|presto|frantic", 170), (r"slow|adagio|ballad", 70), (r"mid[- ]?tempo|moderato|medium tempo", 96), (r"up[- ]?tempo|upbeat|allegro", 122), (r"fast|quick|vivace", 140), (r"andante|walking pace", 84)]
STYLES = [(r"drum (?:and|&|n|'n') bass|\bdnb\b|jungle", 174), (r"dub ?step", 140), (r"\btrap\b", 142), (r"techno", 130), (r"trance", 136), (r"house|disco", 122), (r"synth ?wave|retrowave", 100), (r"lo-?fi", 80), (r"neo[- ]?soul|r&b", 82), (r"hip[- ]?hop|boom ?bap", 90),
          (r"reggae", 76), (r"ambient", 66), (r"funk", 108), (r"metal|punk", 160), (r"bossa", 126), (r"salsa", 180), (r"rock", 118), (r"blues", 88), (r"epic|battle", 130), (r"\bfolk\b", 104), (r"\bpop\b", 112), (r"jazz", 116)]
NUMBER = {"one": 1, "two": 2, "three": 3, "four": 4}

def grid_line(line):
    """(name, steps) for a line like `Kick X - - - x - - -` or `HH|x-x-x-x-|`."""
    found = re.match(r"\s*([A-Za-z][A-Za-z0-9 ./&'()]*?)\s*[:|]?\s*((?:[xXoOgGfF*\-._·–—|]\s*)+)$", line)
    while found:
        name, cells = found.group(1).strip(), re.sub(r"[\s|]", "", found.group(2))
        # `Hat x - x`: the name must not swallow or lose steps
        lead = re.match(r"\s*([A-Za-z][A-Za-z0-9./&'()]*(?: [A-Za-z0-9./&'()]{2,})*)\s*[:|]?(?:\s+|(?=[|\-xXoO.]))", line)
        if lead and lead.end() < len(line):
            rest = re.sub(r"[\s|]", "", line[lead.end():])
            if rest and all(c in HIT or c in REST for c in rest): name, cells = lead.group(1), rest
        return (name, cells) if len(cells) >= 6 and any(c in REST for c in cells) else None
    return None

def chord_list(text):
    """The chords in a piece of text as `Gm9 | Cm9`, or None when it is something else."""
    text = re.sub(r"[()]", lambda m: m.group(), text).strip().rstrip(".;")
    bars = re.split(r"\s*(?:\||,|;|→|->|–|—|\s-\s)\s*", text) if re.search(r"[|,;→–—]|->|\s-\s", text) else text.split()
    bars = [b.strip().rstrip(".") for b in bars if b.strip()]
    if len(bars) < 2 or not all(re.match(r"[A-G]", b) for b in bars): return None
    try: chordbook.parse(" | ".join(bars))
    except chordbook.ChordError: return None
    return bars

def leading_chords(text):
    """`Gm9, Cm9, Ab13, two bars each, warm pads` gives its chords and the rest."""
    bits, found = re.split(r"\s*[,;|]\s*", text.strip()), []
    while bits:
        try: assert re.match(r"[A-G]", bits[0]); chordbook.parse(bits[0].rstrip("."))
        except (AssertionError, chordbook.ChordError): break
        found.append(bits.pop(0).rstrip("."))
    return (found, ", ".join(bits)) if len(found) > 1 else (None, text)

UNWANTED = r"\b(?:exclude|excluded|negative prompt|avoid|do not use|don't use|not in the main prompt)\b"

def read(text):
    """{tracks: [{name, role, steps}], per: steps in a bar, beats, bars, chords, bpm, key, swing, words}"""
    tracks, words, per, beats, harmony = {}, [], 0, 4, None
    unwanted, sections, excluding = [], [], False
    for line in text.replace("\t", " ").splitlines():
        if excluding and line.strip():      # The line after "Exclude:"
            unwanted += [w.strip(" .") for w in re.split(r"[,;]", line) if w.strip(" .")]
            excluding = False
            continue
        if re.search(UNWANTED, line, re.I) and len(line) < 400 and (":" in line or re.match(rf"\s*(?:please )?{UNWANTED}", line, re.I)):
            rest = line.split(":", 1)[1] if ":" in line else re.split(UNWANTED, line, maxsplit=1, flags=re.I)[1]
            if rest.strip(" ."): unwanted += [w.strip(" .") for w in re.split(r"[,;]", rest) if w.strip(" .")]
            else: excluding = True
            continue
        form = re.match(r"\s*(?:song )?(?:structure|arrangement|form)\s*:\s*(.+)", line, re.I)
        if form:
            sections = [x.strip(" .") for x in re.split(r"\s*(?:,|;|→|->|>)\s*(?:then )?", form.group(1)) if x.strip(" .")][:16]
            if len(sections) > 1: continue
            sections = []
        count = re.match(r"\s*(?:count|beat|step)?s?\s*[:|]?\s*((?:(?:\d+|e|&|\+|a|and|\||\.|-)\s*){6,})$", line, re.I)
        if count and "1" in count.group(1):
            marks = re.sub(r"\|", " ", count.group(1)).split()
            numbers = [int(m) for m in marks if m.isdigit()]
            again = next((i for i, m in enumerate(marks) if i and m == "1"), len(marks))
            if len(numbers) < len(marks): per, beats = again, max(numbers)
            else: per, beats = again, max(1, again // 4)
            continue
        found = grid_line(line)
        if found:
            name, cells = found
            tracks[name] = tracks.get(name, "") + cells
            continue
        # Chords: `Harmony: ... : Gm9, Cm9` or a line with nothing else
        tail = re.split(r":\s*", line)[-1]
        bars, over = chord_list(tail), ""
        if not bars:
            bars, over = leading_chords(tail)
            if bars and len(bars) < 3 and not re.match(r"\s*(?:harmony|chords?|progression)", line, re.I): bars = None
            if bars: over = re.sub(r"\b(?:one|two|three|four|[1-4]) (?:bar|chord)s? (?:per \w+|each)\s*,?\s*", "", over)
        if bars:
            each = re.search(r"\b(one|two|three|four|[1-4]) (bar|chord)s? (?:per|each|for)", line, re.I)
            if each:
                n = NUMBER.get(each.group(1).lower()) or int(each.group(1))
                if each.group(2).lower() == "bar": bars = [b for b in bars for _ in range(n)]
                elif n > 1: bars = [" ".join(bars[i:i + n]) for i in range(0, len(bars), n)]
            harmony = (harmony or []) + bars
            if over: words.append(over)
            continue
        words.append(line.strip())
    rest = "\n".join(w for w in words if w)
    key = re.search(r"(?:\b(?:key(?: of)?\s*[:=]?|in)\s*|(?:^|[,(])\s*)([A-G])\s?(#|b|♯|♭|-?sharp|-?flat)?\s*(major|minor|maj|min|m)\b", rest, re.M)
    swing = re.search(r"\bswing\b\D{0,12}(\d{2})\s*%?|(\d{2})\s*%\s*swing", rest, re.I)
    late = 0.5
    if swing: late = max(0.5, min(0.75, int(swing.group(1) or swing.group(2)) / 100))
    elif re.search(r"\b(swung|swing|shuffled|shuffle (?:feel|beat|groove|rhythm))\b", rest, re.I): late = 0.6
    if tracks:
        longest = max(map(len, tracks.values()))
        per = per or next((n for n in (16, 12, 8, 6) if longest % n == 0), 16)
        if per == 6: beats = 3
        bars = max(1, math.ceil(longest / per - 0.2))
        size = per * bars
        # A shorter line repeats; an odd one is filled up with rests
        tracks = {n: ((c + "-" * (-len(c) % per)) * bars)[:size] for n, c in tracks.items()}
    out = [{"name": n, "role": next((role for role, looks in ROLES if re.search(looks, n, re.I)), "keys"), "steps": "".join(c if c in HIT else "-" for c in cells)} for n, cells in list(tracks.items())[:24]]
    tune = None
    if key:
        name = key.group(1) + {"#": "#", "♯": "#", "sharp": "#", "b": "b", "♭": "b", "flat": "b"}.get((key.group(2) or "").lstrip("-"), "")
        name = {"Db": "C#", "D#": "Eb", "Gb": "F#", "G#": "Ab", "A#": "Bb", "Cb": "B", "B#": "C", "E#": "F", "Fb": "E"}.get(name, name)
        tune = f"{name} {'major' if key.group(3).startswith('maj') else 'minor'}"
    return {"tracks": out, "per": per or 16, "beats": beats, "bars": bars if tracks else 1, "chords": " | ".join(harmony[:32]) if harmony else "", 
            "key": tune, "sections": sections, "unwanted": unwanted, "swing": late, "modulate": bool(re.search(r"\bmodulat|\bkey changes?\b|\bchang\w* key", rest, re.I)) and not re.search(r"\b(no|without|never)\b[^.,]{0,20}\b(key chang|modulat|chang\w* key)", rest, re.I), "drag": bool(re.search(r"behind the beat|\bdrag|laid[- ]back", rest, re.I)), "words": rest}

def tempo(words, now, by_hand=False):
    """The BPM that words ask for: a number, faster or slower than now, a pace, or what suits the style (not when it was set by hand). None when they say nothing."""
    said = re.search(r"\b(\d{2,3})(?:\.\d+)?\s*-?\s*bpm\b|\b(?:tempo|bpm)\s*[:=]?\s*(\d{2,3})\b", words, re.I)
    if said: return int(said.group(1) or said.group(2))
    if re.search(r"\bdouble[- ]time\b|\btwice as fast\b", words, re.I): return now * 2 if now < 110 else now
    if re.search(r"\bhalf[- ]time\b|\bhalf as fast\b", words, re.I): return now // 2 if now > 90 else now
    more = re.search(r"\b(?:(a (?:bit|little)|slightly|much|a lot|way)\s+)?(faster|quicker|slower)\b|\b(speed|slow) (?:it |this )?(?:up|down)\b", words, re.I)
    if more:
        size = {"m": 0.3, "w": 0.3}.get((more.group(1) or "x")[0].lower(), 0.3 if (more.group(1) or "").lower() == "a lot" else 0.08 if more.group(1) else 0.16)
        return round(now * (1 - size if "slow" in more.group(0).lower() else 1 + size))
    for looks, bpm in PACE:     # "slow pads" is about the pads, so a style can still win from a plain word further on
        if re.search(rf"\b(?:{looks})\b(?! (?:attack|release|evolving|pads?|swells?|strings|decay|fade|build))", words, re.I): return bpm
    if not by_hand:
        for looks, bpm in STYLES:
            if re.search(looks, words, re.I): return bpm
    return None

def moved(name, by):
    """A chord or key name, `by` half steps higher."""
    flat, sharp = ["C", "Db", "D", "Eb", "E", "F", "F#", "G", "Ab", "A", "Bb", "B"], ["C", "C#", "D", "Eb", "E", "F", "F#", "G", "Ab", "A", "Bb", "B"]
    return re.sub(r"^[A-G][#b]?", lambda m: (sharp if " " in name else flat)[(chordbook.pitch(m.group()) + by) % 12], name)

def describe(score, most=500):
    """(the words for the model, whether some had to be left out). The model reads 900 characters, but beyond 500 its music gets noisier. What is already played exactly isn't told twice."""
    lines = []
    for line in score["words"].splitlines():
        if score["tracks"]:
            if re.search(r"\b(grid|DAW|drum machine|pattern|notation)\b", line, re.I) and len(line) < 70: continue
            line = " ".join(p for p in re.split(r"(?<=[.!?])\s+", line) if not re.search(r"\bon (?:beats? )?\d|\bbeats? \d|[\"“”']and[\"“”'] of", p))
        line = re.sub(r"\s*\b(?:at )?\d{2,3}\s*-?\s*bpm\b,?|\s*\b[2-9]/[48]\b,?|\s*(?:\bin |(?<=, )|^)[A-G][#b♯♭]?[ -]?(?:sharp|flat)? ?(?:major|minor)\b", "", line, flags=re.I)
        line = re.sub(r"(?:^|(?<=[.!]))\s*(?:instrumental(?: only)?|no (?:vocals|singing))(?:,? ?(?:instrumental(?: only)?|no (?:vocals|singing)))*[.,]?\s*", " ", line, flags=re.I)
        # The model has no list of things to leave out: naming them brings them in
        line = re.sub(r"(?:^|(?<=[,.;]))\s*(?:and |with )?(?:no|without)\s+[\w' /-]+(?=[,.;]|$)[,.;]?", "", line, flags=re.I)
        if re.fullmatch(r"[^.!?]{2,60}:\s*", line): continue
        line = re.sub(r"\binstrumental\b\s*,?", "", line, flags=re.I).strip(" ,")
        if line: lines.append(line)
    said = re.sub(r"([.!?;:,]),", r"\1", ", ".join(lines))
    band = []
    for t in score["tracks"]:
        name = SOUND.get(t["role"]) or NAMES.get(t["name"].lower(), t["name"].lower())
        if name not in band and name.split()[0].rstrip("s").lower() not in said.lower(): band.append(name)
    room = most - len(", ".join(band))
    cut = len(said) > room
    if cut and len(lines) > 2:      # Shorten the longest lines first, so every subject keeps its beginning
        most_each = max(map(len, lines))
        while len(said) > room and most_each > 30:
            most_each -= 10
            said = re.sub(r"([.!?;:,]),", r"\1", ", ".join(l if len(l) <= most_each else re.sub(r"[,.;]?[^,.;]*$", "", l[:most_each]) or l[:most_each] for l in lines))
    if len(said) > room: said = re.sub(r"[^,.;]*$", "", said[:room]).rstrip(" ,.;") or said[:room]
    return ", ".join(p for p in (said.rstrip(" ."), ", ".join(band)) if p), cut

def title(score):
    """A short name for what was asked."""
    said = describe({**score, "tracks": score["tracks"] and [score["tracks"][0]]})[0] if score["words"] else ""
    first = re.split(r"(?<=\w)[.!?](?:\s|$)|\n", said)[0]
    if len(first) > 90: first = re.sub(r"[ ,]+\S*$", "", first[:90])
    return first if score["words"] and first else "Your beat" if score["tracks"] else ""

def length(score, chords):
    """(seconds-free) how many beats until beat and chords come round together."""
    bars = score["bars"] if score["tracks"] else 1
    if chords: bars = math.lcm(bars, max(1, round(sum(c[4] for c in chords) / 4)))
    return bars * score["beats"]

# ---- The guide track
def drum(role, power, rng):
    def tone(f, decay, long=0.4): t = np.arange(int(long * RATE)) / RATE; return np.sin(2 * np.pi * f * t) * np.exp(-t / decay)
    def hiss(decay, long, sharp=True):
        t = np.arange(int(long * RATE)) / RATE; n = rng.standard_normal(len(t))
        if sharp: n = np.diff(np.diff(n, prepend=0), prepend=0) / 2.4
        return n * np.exp(-t / decay)
    if role == "kick":
        t = np.arange(int(0.35 * RATE)) / RATE
        return power * 3.6 * np.sin(2 * np.pi * (48 * t + 90 * 0.03 * (1 - np.exp(-t / 0.03)))) * np.exp(-t / 0.13)
    if role in ("snare", "ghost", "clap"):
        n = hiss(0.07, 0.3, False) * 0.7
        if role != "clap": n = n + tone(190, 0.06, 0.3) * 1.1
        return n * power * (1.0 if role == "ghost" else 1.7)
    if role == "rim": return power * 1.9 * (tone(1720, 0.014, 0.12) + 0.6 * tone(520, 0.02, 0.12))
    if role == "tom": return power * 2 * tone(130, 0.12)
    decay, long, loud = {"hat": (0.025, 0.12, 0.75), "open": (0.16, 0.5, 0.7), "ride": (0.25, 0.9, 0.45), "shaker": (0.04, 0.15, 0.45)}[role]
    return power * loud * hiss(decay, long)

role_rests = lambda role: role != "keys"

def guide(score, chords, bpm, seconds, bare=()):
    """Everything that was written out, played plainly, starting on the first beat. Drums and bass rest in the `bare` stretches of [(from, to)] seconds."""
    beat, rng = 60 / bpm, np.random.default_rng(1)
    if not chords:      # Drums alone turn into noise, so give them something to stand on
        minor = not (score["key"] or "minor").endswith("major")
        root = (score["key"] or "A minor").split()[0]
        chords = chordbook.parse(" | ".join([root + ("m7" if minor else "maj7")] * 2 + [moved(root, 8 if minor else 5) + "maj7"] * 2))
    if not score["tracks"]: return chordbook.guide(chords, bpm, seconds)
    out = np.zeros(int(seconds * RATE) + 3 * RATE, np.float32)
    bar, step = score["beats"] * beat, score["beats"] * beat / score["per"]
    def when(n):    # Swing moves every second step
        even = score["per"] % (score["beats"] * 2) == 0
        return n * step + ((score["swing"] - 0.5) * 2 * step if n % 2 and even else 0)
    timeline = []   # [(from, to, tones, bass)]
    at = 0.0
    if chords:
        i = 0
        while at < seconds:
            _, _, tones, low, beats = chords[i % len(chords)]
            timeline.append((at, at + beats / 4 * bar, tones, low))
            at += beats / 4 * bar
            i += 1
    chord_at = lambda t: next((c for c in timeline if c[0] <= t + 1e-3 < c[1]), None)
    def put(sound, t):
        a = int(t * RATE)
        if a < len(out): out[a:a + len(sound)] += sound[:len(out) - a].astype(np.float32)
    keyed, low = (any(t["role"] == role for t in score["tracks"]) for role in ("keys", "bass"))
    def hum(t, hold, note, power):
        s = np.arange(int(hold * RATE)) / RATE
        f = 440 * 2 ** ((36 + (note - 36) % 12 - 69) / 12)
        put(power * 2.0 * (np.sin(2 * np.pi * f * s) + 0.4 * np.sin(4 * np.pi * f * s)) * np.minimum(1, s / 0.006) * np.minimum(1, np.maximum(0, hold - s) / 0.03) * (0.4 + 0.6 * np.exp(-s / 0.4)), t)
    size, total = score["per"] * score["bars"], int(seconds / step) + 1
    top = [64, 67, 71]
    def play(t, hold, tones, power):
        nonlocal top
        top = sorted({min((n for n in range(55, 77) if n % 12 == x), key=lambda n: min(abs(n - p) for p in top)) for x in tones})
        s = np.arange(int(hold * RATE)) / RATE
        shape = np.minimum(1, s / 0.004) * np.minimum(1, np.maximum(0, hold - s) / 0.04) * (0.25 + 0.75 * np.exp(-s / 0.7))
        put(power * 0.55 * shape * sum(sum(np.sin(2 * np.pi * 440 * 2 ** ((n - 69) / 12) * h * s) / h ** 1.7 for h in (1, 2, 3)) for n in top), t)
    for track in score["tracks"]:
        hits = [n for n in range(total) if track["steps"][n % size] != "-"]
        for i, n in enumerate(hits):
            t, power, mark = when(n), HIT[track["steps"][n % size]], track["steps"][n % size]
            if score["drag"] and track["role"] in ("snare", "rim", "clap"): t += 0.014      # Just behind the beat
            if role_rests(track["role"]) and any(a <= t + 0.01 < b for a, b in bare): continue
            role = "open" if track["role"] == "hat" and mark in "oO" else track["role"]
            if role not in ("bass", "keys"): put(drum(role, power, rng), t); continue
            chord = chord_at(t)
            if not chord: continue
            until = when(hits[i + 1]) if i + 1 < len(hits) else t + bar
            hold = max(0.08, min(until - t, chord[1] - t, (1.5 if role == "bass" else 4) * beat))
            if role == "keys": play(t, hold, chord[2], power); continue
            hum(t, hold, chord[3], power)
    for a, b, tones, root in timeline:
        if not keyed: play(a, b - a, tones, 0.6)
        if not low: hum(a, b - a, root, 0.5)
    out = out[:int(seconds * RATE)]
    return np.repeat((np.tanh(out / max(np.abs(out).max(), 1e-6) * 1.6) * 0.65)[:, None], 2, 1)
