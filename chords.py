"""Chord names to notes, and a plain guide track of them for the model to play over."""
import re
import numpy as np
RATE = 48000
NOTE = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}
KINDS = {"": (0, 4, 7), "maj": (0, 4, 7), "m": (0, 3, 7), "5": (0, 7), "6": (0, 4, 7, 9), "m6": (0, 3, 7, 9), "7": (0, 4, 7, 10), "maj7": (0, 4, 7, 11),
         "m7": (0, 3, 7, 10), "mmaj7": (0, 3, 7, 11), "9": (0, 4, 7, 10, 2), "maj9": (0, 4, 7, 11, 2), "m9": (0, 3, 7, 10, 2), "6/9": (0, 4, 7, 9, 2), "m6/9": (0, 3, 7, 9, 2),
         "add9": (0, 4, 7, 2), "madd9": (0, 3, 7, 2), "11": (0, 7, 10, 2, 5), "m11": (0, 3, 7, 10, 2, 5), "13": (0, 4, 7, 10, 9), "maj13": (0, 4, 7, 11, 9), "sus2": (0, 2, 7), "sus4": (0, 5, 7),
         "sus": (0, 5, 7), "7sus4": (0, 5, 7, 10), "9sus4": (0, 5, 7, 10, 2), "dim": (0, 3, 6), "dim7": (0, 3, 6, 9), "m7b5": (0, 3, 6, 10), "aug": (0, 4, 8), "+": (0, 4, 8),
         "maj7#11": (0, 4, 7, 11, 6), "7b9": (0, 4, 7, 10, 1), "7#9": (0, 4, 7, 10, 3), "7#5": (0, 4, 8, 10), "7b5": (0, 4, 6, 10)}

EXTRA = {"b5": 6, "#5": 8, "b9": 1, "#9": 3, "#11": 6, "b13": 8, "add9": 2, "add11": 5, "add13": 9, "9": 2, "11": 5, "13": 9}

class ChordError(ValueError): pass

def tones_of(kind):
    """The tones of any chord kind, also ones with changes like 7#9b13. None when it isn't one."""
    extra, gone = [], set()
    kind = kind.replace("7alt", "7b9#9b13").replace("alt", "7b9#9b13")
    while kind not in KINDS:
        found = re.fullmatch(r"(.*?)(?:(no|omit)([35])|(b5|#5|b9|#9|#11|b13|add9|add11|add13)|(?<=[#b]\d)(9|11|13)|(?<=1[13])(9|11|13))", kind)
        if not found: return None
        kind = found.group(1)
        if found.group(2): gone |= {3, 4} if found.group(3) == "3" else {7}
        else: extra.append(next(g for g in found.groups()[3:] if g))
    tones = set(KINDS[kind]) - gone
    if {"b5", "#5"} & set(extra): tones -= {7}
    return tones | {EXTRA[e] for e in extra}

def pitch(name):
    return (NOTE[name[0].upper()] + name.count("#") - name[1:].count("b")) % 12

def parse(text):
    """[(name, root, tones, bass, beats)]. Bars are split by | or new lines, and the chords in a bar share it. With no |, each chord gets a bar."""
    text = text.replace("♯", "#").replace("♭", "b").replace("Δ", "maj7").replace("ø", "m7b5").replace("°", "dim")
    barred = "|" in text or "\n" in text.strip()
    bars = [b.replace(",", " ").replace(" - ", " ").split() for b in re.split(r"[|\n]", text)] if barred else [[c] for c in re.split(r"[\s,]+|\s-\s", text) if c not in ("", "-")]
    out = []
    for bar in bars:
        bar = [c for c in bar if c != "-"]
        if len(bar) > 4: raise ChordError(f"At most 4 chords fit in one bar: {' '.join(bar)}")
        for c in bar:
            found = re.fullmatch(r"([A-Ga-g][#b]?)(.*)", c)
            if not found: raise ChordError(f"“{c}” isn't a chord name I know")
            root, kind = found.groups()
            bass = None
            slash = re.fullmatch(r"(.*)/([A-Ga-g][#b]?)", kind)
            if slash: kind, bass = slash.group(1), pitch(slash.group(2))
            kind = kind.replace("(", "").replace(")", "")
            kind = re.sub(r"^(Maj|MAJ|M|ma(?!j))(?=\d|$)", "maj", kind)
            kind = re.sub(r"^(min|mi|-)", "m", kind)
            tones = tones_of(kind)
            if tones is None: raise ChordError(f"I don't know the chord “{c}”")
            r = pitch(root)
            out.append((c, r, sorted({(r + t) % 12 for t in tones}), r if bass is None else bass, 4 / len(bar)))
    if not out: raise ChordError("Type at least one chord, for example Em | C | G | D")
    if sum(c[4] for c in out) > 128: raise ChordError("That's more than 32 bars. Use a shorter progression")
    return out

def key_of(book):
    """The key a loop is in, like "G minor". The page does the same in theory.js."""
    names, best, most = ["C", "C#", "D", "Eb", "E", "F", "F#", "G", "Ab", "A", "Bb", "B"], "", -1
    for root in range(12):
        for mode, scale, third in (("major", (0, 2, 4, 5, 7, 9, 11), 4), ("minor", (0, 2, 3, 5, 7, 8, 10, 11), 3)):
            home = lambda c: c[1] == root and (root + third) % 12 in c[2]
            points = sum(sum((t - root) % 12 in scale for t in c[2]) / len(c[2]) for c in book) / len(book) * 12
            points += 0.7 * home(book[0]) + 0.3 * home(book[-1]) + 0.4 * any(map(home, book)) + 0.6 * any(c[1] == (root + 7) % 12 and (root + 11) % 12 in c[2] for c in book)
            if points > most + 1e-9: most, best = points, f"{names[root]} {mode}"
    return best

def guide(chords, bpm, seconds):
    """Soft held chords, a bass and a light pulse on every beat, stereo, `seconds` long, starting on the first chord."""
    out, beat, at, i = np.zeros(int(seconds * RATE) + RATE * 2, np.float32), 60 / bpm, 0.0, 0
    top = [64, 67, 71]
    while at < seconds:
        _, _, tones, bass, beats = chords[i % len(chords)]
        hold = beats * beat
        # Each voice moves to the nearest tone, so the guide glides instead of jumping
        notes = sorted({min((n for n in range(55, 77) if n % 12 == t), key=lambda n: min(abs(n - p) for p in top)) for t in tones})
        top = notes
        t = np.arange(int(hold * RATE)) / RATE
        shape = np.minimum(1, t / 0.02) * np.minimum(1, np.maximum(0, hold - t) / 0.06)
        sound = np.zeros_like(t)
        for n in notes:
            f = 440 * 2 ** ((n - 69) / 12)
            sound += sum(np.sin(2 * np.pi * f * h * t) / h ** 1.6 for h in (1, 2, 3, 4)) * (0.55 + 0.45 * np.exp(-(t % beat) * 4))
        f = 440 * 2 ** ((36 + (bass - 36) % 12 - 69) / 12)
        sound += 2.2 * (np.sin(2 * np.pi * f * t) + 0.4 * np.sin(4 * np.pi * f * t)) * (0.5 + 0.5 * np.exp(-(t % (2 * beat)) * 2))
        a = int(at * RATE)
        part = (sound * shape)[:len(out) - a]
        out[a:a + len(part)] += part
        at += hold
        i += 1
    out = out[:int(seconds * RATE)]
    return np.repeat((out / np.abs(out).max() * 0.6)[:, None], 2, 1)
