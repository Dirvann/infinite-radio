"""Infinite radio: keeps making music a set time ahead, and turns wherever you steer it while it plays.

A part is a FLAC file: `pre` seconds that repeat the end of the part before it, `length` seconds to hear, and a second to spare.
Part B starts `at` seconds into part A (normally A's length; earlier when you changed direction while A was playing)."""
import asyncio, copy, json, os, random, re, shutil, subprocess, tempfile, time, urllib.error, urllib.request, uuid
from contextlib import asynccontextmanager
from pathlib import Path

import numpy as np
import soundfile as sf
from fastapi import FastAPI, File, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.background import BackgroundTask

import chords as chordbook
import ear, local
import lyrics
import score

HERE = Path(__file__).resolve().parent
DATA = Path(os.environ.get("RADIO_DATA", HERE / "data"))
PARTS, SONGS = DATA / "parts", DATA / "songs"
for folder in (PARTS, SONGS): folder.mkdir(parents=True, exist_ok=True)
RATE = 48000
CONTEXT = 10.0          # Seconds of what came before that the model hears when it goes on
IDLE = float(os.environ.get("RADIO_IDLE", 600))     # Seconds without a listener before the graphics card is freed
KEEP_FREE = 5 * 2**30   # Never fill the disk past this
HOLD = 0.2              # How tightly a written beat is followed: 0 is loose, 1 copies the guide
LOUD = 0.14             # Every part plays at about this level (RMS)
WORDS = {
    "energy": ["very calm, sparse, no drums", "calm, gentle rhythm", "", "energetic, driving rhythm", "intense, powerful, fast drums"],
    "mood": ["dark, brooding", "melancholic, wistful", "", "warm, hopeful", "bright, joyful, uplifting"],
    "fullness": ["solo instrument, minimal", "few instruments, intimate", "", "rich arrangement", "huge layered full arrangement"],
}
SECTIONS = ["", "with a new melody", "stripped back breakdown", "building up", "full and developed", "with a different lead instrument"]
KEYS = [f"{n} {k}" for n in ("C", "C#", "D", "Eb", "E", "F", "F#", "G", "Ab", "A", "Bb", "B") for k in ("major", "minor")]

START = "warm lo-fi hip hop, soft electric piano, mellow bass, relaxed drums"
direction = {"text": START, "energy": 2, "mood": 2, "fullness": 2, "bpm": 84, "key": "",
             "chords": "", "written": False, "song": None, "use": "sound", "wander": 1, "modulate": 0, "paced": False, "sing": False, "about": "", "language": "en", "voice": "", "styled": False, "loopkey": ""}
sheet = score.read(direction["text"])      # What the text says: beats, chords, tempo, and words
songs: list[dict] = []          # The song being sung, and the next one
sung: list[str] = []            # Titles so far
favorites: list[dict] = []      # Saved settings: {id, name, direction, words}
recipes: dict[str, dict] = {}   # What every version was made with, for as long as its parts are here
wish = 0                        # Counts the songs that were asked for, so an answer to an old wish is dropped
writing = None                  # The task that writes the next song
LOOP = None
settings = {"ahead": 180, "save": 60, "part": 120, "whole": False}
parts: list[dict] = []          # In the order they play
version = 1                     # Goes up with every change of direction
spot = {"chords": 0.0, "song": 0.0, "shift": 0, "stay": 0, "line": 0, "section": 0}     # How far into the progression and the song the next part starts
now = {"client": None, "playing": False, "id": None, "pos": 0.0, "at": 0.0, "seen": 0.0}
status = {"engine": "off", "making": False, "writing": False, "hearing": False, "error": ""}
squeeze = 360                   # Longest part to ask for; less when the graphics card is nearly full
speed = 3.0                     # Seconds the last parts took to make
wake = asyncio.Event()
lent = 0.0                      # When a test last used the model of this radio

def remember():
    keep = {"direction": direction, "settings": settings, "parts": parts, "version": version, "spot": spot, "songs": songs, "sung": sung[-8:], "recipes": recipes}
    temp = DATA / "state.tmp"
    temp.write_text(json.dumps(keep))
    temp.replace(DATA / "state.json")

def keep_favorites():
    temp = DATA / "favorites.tmp"
    temp.write_text(json.dumps(favorites, indent=1))
    temp.replace(DATA / "favorites.json")

def recipe(): return {"direction": copy.deepcopy(direction), "words": copy.deepcopy(songs[0]) if direction["sing"] and songs else None}

def recall():
    global version, parts, sheet
    try: favorites[:] = json.loads((DATA / "favorites.json").read_text())
    except (OSError, ValueError): pass
    try: old = json.loads((DATA / "state.json").read_text())
    except (OSError, ValueError): return
    direction.update({k: v for k, v in old["direction"].items() if k in direction})
    sheet = score.read(direction["text"])
    settings.update({k: v for k, v in old["settings"].items() if k in settings})
    spot.update(old["spot"])
    if "modulate" not in old["direction"]: direction["paced"] = True
    version = old["version"]
    songs[:], sung[:] = old.get("songs", []), old.get("sung", [])
    recipes.update(old.get("recipes", {}))
    parts = [p for p in old["parts"] if file_of(p).exists()]
    if direction["song"] and not (SONGS / f"{direction['song']['id']}.flac").exists(): direction["song"] = None

file_of = lambda part: PARTS / f"{part['id']}.flac"
find = lambda id: next((i for i, p in enumerate(parts) if p["id"] == id), None)
present = lambda: time.time() - now["seen"] < 25

def position():
    """The index of the part playing, and how many seconds of it have been heard."""
    i = find(now["id"])
    if i is None: return None, 0.0
    return i, now["pos"] + (min(3, time.time() - now["at"]) if now["playing"] else 0)

def ahead():
    i, pos = position()
    if i is None: return sum(p["end"] for p in parts if not p["heard"])
    return max(0.0, parts[i]["end"] - pos) + sum(p["end"] for p in parts[i + 1:])

busy: set[Path] = set()         # Windows can't delete a file that is still being sent: those go the next time
def drop(gone):
    for file in busy | {file_of(part) for part in gone}:
        try: file.unlink(missing_ok=True); busy.discard(file)
        except PermissionError: busy.add(file)

def tidy():
    """Keeps as much of what was played as the settings say. Parts marked Keep stay until they are unmarked."""
    i, _ = position()
    past = [p for p in (parts[:i] if i is not None else [p for p in parts if p["heard"]]) if not p["kept"]]
    room, gone = settings["save"] * 60, []
    for part in reversed(past):
        room -= part["end"]
        if room < 0: gone.append(part)
    if gone:
        ids = {p["id"] for p in gone}
        parts[:] = [p for p in parts if p["id"] not in ids]
        drop(gone)
        remember()

def turn(changed):
    """A new direction: cut the plan a few seconds from now, and make the rest again from there."""
    global version
    version += 1
    if changed & {"chords", "bpm", "text"}: spot["chords"] = 0.0
    if changed & {"chords", "key", "modulate"}: spot.update(shift=0, stay=0)
    if "text" in changed: spot["section"] = 0
    if changed & {"song", "use"}: spot["song"] = 0.0
    i, pos = position()
    if i is None:
        gone = [p for p in parts if not p["heard"]]
        parts[:] = [p for p in parts if p["heard"]]
    else:
        lead = pos + min(12.0, speed + 3.0) if now["playing"] else pos + 0.5
        while i < len(parts) - 1 and lead > parts[i]["end"] - 1.5:
            lead = max(1.0, lead - parts[i]["end"])
            i += 1
        gone = [p for p in parts[i + 1:] if not p["heard"] and not p["kept"]]
        heard = [p for p in parts[i + 1:] if p["heard"] or p["kept"]]
        parts[:] = parts[:i] + heard + [parts[i]]
        i = len(parts) - 1
        parts[i]["end"] = round(min(parts[i]["end"], max(1.0, lead)), 3)
    # Sing on from where the music is cut, not from where the thrown away parts were
    cut = next((p for p in gone if p.get("song")), None)
    here = parts[-1] if parts else None
    if here and here.get("song") and here["end"] < here["length"] * 0.5 and not (cut and cut["song"]["n"] == 0): cut = here
    if changed & {"sing", "about", "language"}: spot["line"] = 0
    elif cut and songs and cut["song"]["title"] == songs[0]["title"]: spot["line"] = cut["song"]["n"]
    elif cut: spot["line"] = 0
    drop(gone)
    remember()
    wake.set()

# ---- The model, in a process of its own
LEND = os.environ.get("RADIO_LEND") == "1"          # Lets tests use the model of this radio. Off, because such a job may write files anywhere
BORROW = os.environ.get("RADIO_BORROW", "")      # Tests use the model of the radio that is already running, at this address
class Engine:
    def borrow(self, job):
        status["engine"] = "on"
        for _ in range(60):
            try:
                with urllib.request.urlopen(urllib.request.Request(BORROW + "/api/try", json.dumps(job).encode(), {"Origin": BORROW}), timeout=120) as answer: return json.load(answer)
            except urllib.error.HTTPError as error:
                if error.code != 503: raise
                time.sleep(1)
        return {"error": "The radio is too busy to lend its model"}
    def __init__(self): self.process, self.lock = None, asyncio.Lock()
    async def start(self):
        status["engine"] = "starting"
        env = {**os.environ, "PYTORCH_ALLOC_CONF": "expandable_segments:True", "TOKENIZERS_PARALLELISM": "false", "PYTHONUTF8": "1"}
        log = open(DATA / "engine.log", "w")
        self.process = await asyncio.create_subprocess_exec(str(Path(os.environ["ACE_STEP"]) / ".venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")), str(HERE / "worker.py"),
            stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE, stderr=log, env=env, limit=2**20)
        answer = await self.answer(180)
        if "ready" not in answer: 
            said = answer.get("error", "The music model didn't start")
            raise RuntimeError("The graphics card is full, so the music model can't start. Close other programs that use it. I keep trying" if "out of memory" in said.lower() else said)
        self.patience = 120 if answer.get("device") == "cuda" else 1200      # Without an NVIDIA card it can take much longer
        status["engine"] = "on"
    async def answer(self, seconds):
        async with asyncio.timeout(seconds):
            while line := await self.process.stdout.readline():
                if line.startswith(b"@@"): return json.loads(line[2:])
        raise RuntimeError("the music model stopped")
    async def make(self, job):
        if BORROW: return await asyncio.to_thread(self.borrow, job)
        async with self.lock:
            if self.process is None or self.process.returncode is not None: await self.start()
            self.process.stdin.write(json.dumps(job).encode() + b"\n")
            await self.process.stdin.drain()
            return await self.answer(self.patience)
    async def stop(self):
        if self.process and self.process.returncode is None:
            self.process.kill()
            await self.process.wait()
        self.process = None
        status["engine"] = "off"
engine = Engine()

def caption():
    said = [score.describe(sheet)[0]] + [WORDS[k][direction[k]] for k in WORDS]
    if direction["wander"] and not sheet["sections"] and random.random() < direction["wander"] * 0.33: said.append(random.choice(SECTIONS))
    return ", ".join(s for s in said if s) + ", instrumental"

def next_key(after):
    """Moves to a neighbouring key after a few parts, and sometimes home again."""
    old = spot["shift"]
    if not direction["modulate"]: return 0, old
    after["stay"] = spot["stay"] + 1
    if after["stay"] <= (4 if direction["modulate"] == 1 else 2): return old, old
    new = random.choice([s for s in (0, 0, 1, 2, 3, 5, -2, -3, -4) if s != old])
    after.update(stay=1, shift=new)
    return new, old

async def compose():
    """Writes the next song, when it is time for one."""
    own = lyrics.own(direction["about"])
    song = own or await asyncio.to_thread(lyrics.write, like(), direction["about"], direction["language"], list(sung))
    sung.append(song["title"])
    del sung[:-8]
    return song

def like():
    """How the music sounds in words, for the writer."""
    said = score.describe({**sheet, "tracks": []})[0]
    return ", ".join(x for x in (said, direction["song"].get("style") if direction["song"] and not direction["styled"] else "", direction["song"].get("voice") if direction["song"] else "") if x)

async def new_song():
    """Writes what was just asked for. The music plays on, and turns when the words are there."""
    global wish
    wish += 1
    mine = wish
    status["writing"] = True
    try:
        song = await compose()
        if mine == wish and direction["sing"]:
            songs[:] = [song]
            turn({"about"})
    except lyrics.LyricsError as error: status["error"] = str(error)
    finally:
        if mine == wish: status["writing"] = False

async def hear_song(song):
    """Puts the sound of a song into words. They become the style, unless you wrote your own."""
    global sheet
    status["hearing"] = True
    try: style, voice = await asyncio.to_thread(ear.describe, SONGS / f"{song['id']}.flac", song["name"], song["bpm"])
    except local.LocalError as error:
        status["error"] = str(error)
        return
    finally: status["hearing"] = False
    if not direction["song"] or direction["song"]["id"] != song["id"]: return
    direction["song"] |= {"style": style, "voice": voice}
    if not direction["text"] or direction["styled"]:
        direction.update(text=style, styled=True)
        sheet = score.read(style)
        turn({"text"})
        if direction["sing"] and not lyrics.own(direction["about"]): await new_song()       # Words that suit it
    remember()

async def write_ahead():
    asked = (direction["about"], direction["language"])
    try:
        song = await compose()
        if direction["sing"] and asked == (direction["about"], direction["language"]): songs.append(song); remember(); wake.set()
    except lyrics.LyricsError as error:
        status["error"] = str(error)
        await asyncio.sleep(30)

def sung_like():
    """The voice of the song, when no other voice was chosen."""
    said = (direction["song"] or {}).get("voice", "")
    return f"vocals: {said}" if said and not direction["voice"] and "instrumental" not in said.lower() else ""

def words_for(seconds, before, after):
    """What this part sings: about one block of four lines every 20 seconds, then a part without words between two songs."""
    global writing
    if not direction["sing"]: return None
    if songs and spot["line"] > len(songs[0]["parts"]) - (seconds >= 80):      # A long part has room of its own to breathe, so the next song follows at once
        songs.pop(0)
        spot["line"] = after["line"] = 0
    if len(songs) < 2 and (writing is None or writing.done()):
        writing = asyncio.run_coroutine_threadsafe(write_ahead(), LOOP)
    if not songs: return None
    n, many = spot["line"], max(1, round(seconds / 20))
    if settings["whole"]: n, many = 0, 99
    if n >= len(songs[0]["parts"]): after["line"] = n + 1; return None
    take = songs[0]["parts"][n:n + many]
    after["line"] = n + len(take)
    return {"title": songs[0]["title"], "n": n, "parts": take}

def tail_words(part):
    """The lines sung in the last ten seconds of a part: the model needs them to sing on."""
    if not part or not part.get("song"): return []
    lines = [l for p in part["song"]["parts"] for l in p["lines"]]
    each = part["length"] / len(lines)
    return [l for i, l in enumerate(lines) if part["end"] - CONTEXT - 1 < (i + 0.5) * each < part["end"] + 1]

def plan(folder):
    """What to ask the model for next."""
    before = parts[-1] if parts and not (parts[-1]["heard"] and now["id"] is None) else None
    whole = settings["whole"]
    length = float(min(squeeze, settings["part"] if before or whole else 20))
    if whole: length = round(length * random.uniform(0.85, 1.1))        # Songs aren't all equally long
    job = {"id": uuid.uuid4().hex[:12], "caption": caption(), "bpm": direction["bpm"], "key": direction["key"], "seed": random.randrange(2**31),
           "mode": "fresh", "src": None, "ref": None, "pre": 0.0, "seconds": length, "follow": 0.7, "hold": 0.1, "whole": whole}
    if whole: job["caption"] = job["caption"].removesuffix(", instrumental") + ", complete song with an intro and a clear ending, instrumental"
    song = SONGS / f"{direction['song']['id']}.flac" if direction["song"] else None
    if song and direction["use"] == "sound": job["ref"] = str(song)
    after = dict(spot)
    shift, was = next_key(after)
    section, bare = "", []
    if sheet["sections"]:       # The structure you wrote, a part for each piece; then round again without the intro
        many, n = sheet["sections"], spot["section"]
        if n >= len(many): n = next((i for i, x in enumerate(many) if not re.search(r"intro|outro", x, re.I)), 0)
        if whole: n = 0
        now_playing = many if whole else many[n:n + max(1, round(length / 40))]
        section = ", then ".join(now_playing)
        after["section"] = n + len(now_playing)
        job["caption"] = f"{section}. " + job["caption"]
        bare = [(i / len(now_playing), (i + 1) / len(now_playing)) for i, x in enumerate(now_playing) if re.search(r"drumless|no drums|without drums|atmospheric|ambient|breakdown", x, re.I)]
    elif length >= 80 and direction["wander"]: bare = [(0.6, 0.72)]        # A breakdown, so a long part isn't the same all the way
    job["section"] = section
    if shift and direction["key"]: job["key"] = score.moved(direction["key"], shift)
    elif shift: job["key"] = score.moved("A minor", shift)
    if shift != was: job["caption"] += ", key change"
    if song and direction["use"] == "tune":
        info = sf.info(str(song))
        start = spot["song"] if spot["song"] < info.duration - 8 else 0.0
        job["seconds"] = min(length, max(6.0, info.duration - start - 5))
        pre = min(2.0, start)
        sound, _ = sf.read(str(song), start=int((start - pre) * RATE), frames=int((pre + job["seconds"] + 5) * RATE), dtype="float32", always_2d=True)
        job |= {"mode": "tune", "pre": pre, "src": f"{folder}/tune.wav", "hold": 0.05}
        sf.write(job["src"], sound, RATE)
        after["song"] = start + job["seconds"]
    elif direction["chords"] or sheet["tracks"]:
        book, bpm = chordbook.parse(direction["chords"]) if direction["chords"] else [], direction["bpm"]
        bar, cycle, pre = sheet["beats"] * 60 / bpm, score.length(sheet, book) * 60 / bpm, 2.0
        if book: job["key"] = score.moved(direction["loopkey"] or chordbook.key_of(book), shift)     # The chords decide
        if direction["modulate"] and book and cycle <= 60: length = max(1, round(length / cycle)) * cycle      # Whole rounds, so the key changes at the start of one
        higher = lambda by: [(c[0], (c[1] + by) % 12, [(t + by) % 12 for t in c[2]], (c[3] + by) % 12, c[4]) for c in book]
        if sheet["tracks"]: job["hold"] = HOLD
        if direction["sing"]: job |= {"follow": 0.3, "hold": 0.0}       # Any tighter and the voice disappears, because the guide has none
        job["seconds"] = max(1, round(length / bar)) * bar
        start = spot["chords"] % cycle
        if whole: job["pre"] = pre = 0.0
        sound = score.guide(sheet, higher(shift), bpm, start + cycle + job["seconds"] + 5, [(start + cycle + a * job["seconds"], start + cycle + b * job["seconds"]) for a, b in bare])
        a = int((start + cycle - pre) * RATE)
        if shift != was and book: sound[a:a + int(pre * RATE)] = score.guide(sheet, higher(was), bpm, start + cycle + 1)[a:a + int(pre * RATE)]
        job |= {"mode": "chords", "pre": pre, "src": f"{folder}/guide.wav"}
        if whole:       # Let the last bar ring out
            end = a + int(job["seconds"] * RATE)
            sound[end - 3 * RATE:end - RATE] *= np.linspace(1, 0, 2 * RATE, dtype=np.float32)[:, None]
            sound[end - RATE:] = 0
        sf.write(job["src"], sound[a:a + int((pre + job["seconds"] + 5) * RATE)], RATE)
        after["chords"] = (start + job["seconds"]) % cycle
        if before and not job["ref"] and before["version"] == version: job["ref"] = str(file_of(before))   # Same sound as the part before
    elif before and not whole and not (song and before.get("after") != direction["song"]["id"]):      # A new song to sound like: a clean start, or the old sound lives on
        pre = min(CONTEXT, before["pre"] + before["end"])
        begin = before["pre"] + before["end"] - pre
        sound, _ = sf.read(str(file_of(before)), start=int(begin * RATE), frames=int(pre * RATE), dtype="float32", always_2d=True)
        job |= {"mode": "continue", "pre": len(sound) / RATE, "src": f"{folder}/before.wav"}
        sf.write(job["src"], sound * before["gain"], RATE, subtype="FLOAT")
    song = words_for(job["seconds"], before, after)
    if song:
        words = lyrics.sheet(song["parts"])
        old = tail_words(before) if job["mode"] == "continue" else []
        if old: words = f"[{before['song']['parts'][-1]['name']}]\n" + "\n".join(old) + "\n\n" + words
        job |= {"lyrics": words, "language": direction["language"], "caption": job["caption"].removesuffix(", instrumental") + ", " + (sung_like() or lyrics.VOICES[direction["voice"]])}
    if job["ref"]:      # Its own copy: the part may be thrown away while this one is made
        os.link(job["ref"], f"{folder}/ref.flac") if os.stat(folder).st_dev == os.stat(job["ref"]).st_dev else shutil.copy(job["ref"], f"{folder}/ref.flac")
        job["ref"] = f"{folder}/ref.flac"
    job["song"] = song
    job["out"] = str(PARTS / f"{job['id']}.flac")
    return job, after, before

async def keep_making():
    global speed, squeeze
    wait = 1.0
    while True:
        try: await asyncio.wait_for(wake.wait(), wait)
        except TimeoutError: pass
        wake.clear()
        wait = 1.0
        try:
            tidy()
            if not present():
                if status["engine"] == "on" and time.time() - max(now["seen"], lent) > IDLE:
                    await engine.stop()
                    squeeze = 360
                continue
            if ahead() >= settings["ahead"]: continue
            if shutil.disk_usage(DATA).free < KEEP_FREE:
                status["error"] = "Less than 5 GB of disk space is left, so I stopped making music. Save less, or free some space"
                wait = 10
                continue
            if direction["sing"] and not songs and not status["writing"] and writing and not writing.done() and ahead() > 60: continue      # The words are nearly there
            status["making"], mine = True, version
            with tempfile.TemporaryDirectory() as folder:
                job, after, before = await asyncio.to_thread(plan, folder)
                made = await engine.make(job)
            stale = mine != version or job["whole"] != settings["whole"] or (before is not None and (not parts or parts[-1] is not before))
            if stale:
                Path(job["out"]).unlink(missing_ok=True)
                wake.set()
                continue
            if made.get("full") and squeeze > 20:      # Try again with something smaller
                squeeze = max(20, int(job["seconds"] / 2))
                wake.set()
                continue
            if "error" in made:
                status["error"], wait = made["error"], 8
                continue
            status["error"], speed = "", speed * 0.6 + made["took"] * 0.4
            spot.update(after)
            gain = min(3.0, LOUD / made["rms"], 0.98 / max(made["peak"], 0.01))
            parts.append({"id": job["id"], "pre": round(job["pre"], 4), "length": made.get("seconds", job["seconds"]), "end": made.get("seconds", job["seconds"]), "gain": round(gain, 4), "seamless": job["mode"] == "continue",
                          "version": mine, "peaks": made["peaks"], "says": (f"{job['section']}: " if job["section"] else "") + label() + (f", moved to {job['key']}" if job["key"] and after["shift"] else f", moved {after['shift']:+d} half steps" if after["shift"] else ""), "song": job["song"], "after": direction["song"]["id"] if direction["song"] else None, "kept": False, "heard": False, "born": time.time()})
            recipes[str(mine)] = recipe()
            for old in recipes.keys() - {str(p["version"]) for p in parts}: del recipes[old]
            remember()
            wait = 0.05
        except Exception as error:
            status["error"], wait = f"{error}"[:300] or type(error).__name__, 8
            await engine.stop()
        finally: status["making"] = False

def label():
    name = score.title(sheet) or direction["text"][:90]
    if direction["song"] and direction["use"] == "tune": return f"The tune of {direction['song']['name']}" + (f", as {name}" if name else "")
    if direction["song"]: return (f"{name}, " if name else "New music ") + f"with the sound of {direction['song']['name']}"
    return name + (f" ({direction['chords'].strip()})" if direction["chords"] and not direction["written"] and len(direction["chords"]) < 60 else "")

def summary(favorite):
    d = favorite["direction"]
    extra = [x for x in (d["chords"] and "chords", score.read(d["text"])["tracks"] and "beat", d["sing"] and "lyrics", d["song"] and d["song"]["name"]) if x]
    return {"id": favorite["id"], "name": favorite["name"], "about": ", ".join([f"{d['bpm']} BPM"] + extra), "on": all(d.get(k, v) == v for k, v in direction.items() if k not in ("song", "styled", "paced", "written")) and (d["song"] or {}).get("id") == (direction["song"] or {}).get("id")}

def state():
    i, pos = position()
    saved = sum(file_of(p).stat().st_size for p in parts if file_of(p).exists())
    return {"direction": direction, "settings": settings, "version": version, "parts": [{k: v for k, v in p.items() if k != "peaks"} for p in parts], "now": {**now, "index": i, "pos": pos},
            "status": {**status, "ahead": round(ahead()), "bytes": saved, "free": shutil.disk_usage(DATA).free}, "keys": KEYS, "favorites": [summary(f) for f in favorites], "languages": lyrics.LANGUAGES, "lyrics": songs[0] if direction["sing"] and songs else None,
            "sheet": {**{k: sheet[k] for k in ("tracks", "per", "beats", "bars")}, "cut": score.describe(sheet)[1], "unwanted": sheet["unwanted"], "sections": sheet["sections"], "style": score.describe(sheet)[0] if sheet["words"] else ""}}

@asynccontextmanager
async def life(app):
    global LOOP
    LOOP = asyncio.get_running_loop()
    recall()
    if direction["song"] and "bpm" not in direction["song"]:      # A song from before the radio could listen
        direction["song"]["bpm"], direction["song"]["key"] = await asyncio.to_thread(ear.measure, SONGS / f"{direction['song']['id']}.flac")
        asyncio.create_task(hear_song(dict(direction["song"])))
    task = asyncio.create_task(keep_making())
    yield
    task.cancel()
    await engine.stop()
app = FastAPI(lifespan=life, docs_url=None, redoc_url=None, openapi_url=None)

@app.middleware("http")
async def guard(request: Request, go):
    # Other sites can't press buttons here
    origin = request.headers.get("origin")
    if request.method not in ("GET", "HEAD") and (not origin or origin.split("://")[-1] != request.headers.get("x-forwarded-host", request.headers.get("host"))):
        return JSONResponse({"detail": "Not allowed from another site"}, 403)
    answer = await go(request)
    answer.headers["X-Content-Type-Options"] = "nosniff"
    answer.headers["Content-Security-Policy"] = "default-src 'self'; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'"
    if not request.url.path.startswith("/audio/"): answer.headers["Cache-Control"] = "no-cache"
    return answer

@app.get("/api/peaks")
async def peaks(ids: str):
    asked = set(ids.split(",")[:200])
    return {p["id"]: p["peaks"] for p in parts if p["id"] in asked}

@app.get("/api/state")
async def get_state(): return state()

@app.post("/api/listen")
async def listen(request: Request):
    """The page calls this every second: who is listening, and where they are."""
    said = await request.json()
    client = str(said.get("client", ""))[:40]
    if said.get("take") or now["client"] in (None, client) or not present():
        now.update(client=client, playing=bool(said.get("playing")), seen=time.time(), at=time.time())
        i = find(said.get("id"))
        if i is not None:
            now.update(id=parts[i]["id"], pos=max(0.0, float(said.get("pos") or 0)))
            for part in parts[:i + 1]: part["heard"] = True
        if ahead() < settings["ahead"]: wake.set()
    return state()

@app.post("/api/direction")
async def steer(request: Request):
    global sheet
    said, fresh = await request.json(), {}
    if said.get("beat") is False: said["text"] = sheet["words"] or "steady groove"
    if said.get("text") == "" and direction["song"]:       # Only the song
        fresh["text"], sheet = "", score.read("")
    if "text" in said and str(said["text"]).strip():
        fresh |= {"text": str(said["text"]).strip()[:6000], "styled": False}
        sheet = score.read(fresh["text"])
        if sheet["chords"]: fresh |= {"chords": sheet["chords"], "written": True}
        elif direction["written"] and "beat" not in said: fresh |= {"chords": "", "written": False}
        pace = score.tempo(sheet["words"], direction["bpm"], direction["paced"])
        if pace: fresh |= {"bpm": max(40, min(200, pace)), "paced": False}
        if sheet["modulate"] and not direction["modulate"]: fresh["modulate"] = 1
        if sheet["key"]: fresh["key"] = sheet["key"]
    for k in WORDS:
        if k in said: fresh[k] = max(0, min(4, int(said[k])))
    if said.get("from_song") and direction["song"]:
        if said["from_song"] == "tempo": fresh |= {"bpm": max(40, min(200, direction["song"]["bpm"])), "paced": True}
        if said["from_song"] == "key": fresh["key"] = direction["song"]["key"]
        if said["from_song"] == "style" and direction["song"].get("style"):
            fresh |= {"text": direction["song"]["style"], "styled": True}
            sheet = score.read(fresh["text"])
    if "wander" in said: fresh["wander"] = max(0, min(3, int(said["wander"])))
    if "bpm" in said: fresh |= {"bpm": max(40, min(200, int(said["bpm"]))), "paced": True}
    if "modulate" in said: fresh["modulate"] = max(0, min(2, int(said["modulate"])))
    if "key" in said: fresh["key"] = said["key"] if said["key"] in KEYS else ""
    if "use" in said: fresh["use"] = "tune" if said["use"] == "tune" else "sound"
    if "sing" in said: fresh["sing"] = bool(said["sing"])
    if "about" in said: fresh["about"] = str(said["about"]).strip()[:3000]
    if said.get("language") in lyrics.LANGUAGES: fresh["language"] = said["language"]
    if said.get("voice") in lyrics.VOICES: fresh["voice"] = said["voice"]
    if "song" in said and said["song"] is None:
        fresh["song"] = None
        if not direction["text"]: fresh["text"], sheet = START, score.read(START)
    if "chords" in said:
        fresh |= {"chords": str(said["chords"]).strip()[:600], "written": False}
        try: fresh["chords"] and chordbook.parse(fresh["chords"])
        except chordbook.ChordError as error: raise HTTPException(422, str(error))
    if fresh.get("chords", direction["chords"]) != direction["chords"]: fresh["loopkey"] = said["loopkey"] if said.get("loopkey") in KEYS else ""
    changed = {k for k, v in fresh.items() if direction[k] != v}
    if said.get("again"): changed.add("about")
    direction.update(fresh)
    if direction["sing"] and changed & {"sing", "about", "language"}:       # The music turns when the words are written
        asyncio.get_running_loop().create_task(new_song())
        changed -= {"sing", "about", "language"}
    if "text" in said: changed.add("text")      # The same words again: another take
    if changed: turn(changed)
    return state()

@app.post("/api/settings")
async def set_settings(request: Request):
    said = await request.json()
    for k, low, high in (("ahead", 30, 1800), ("save", 0, 1440), ("part", 20, 360)):
        if k in said: settings[k] = max(low, min(high, int(said[k])))
    i, pos = position()
    whole = bool(said.get("whole", settings["whole"]))
    if whole != settings["whole"] or "part" in said:       # What plays now may finish; what comes after is made the new way
        settings["whole"] = whole
        coming = [p for p in (parts[i + 1:] if i is not None else parts) if not p["heard"] and not p["kept"]]
        if i is not None and parts[i]["end"] - pos < 25: coming = coming[1:]
        if coming:
            if coming[0].get("song") and songs and coming[0]["song"]["title"] == songs[0]["title"]: spot["line"] = coming[0]["song"]["n"]
            parts[:] = [p for p in parts if p not in coming]
            drop(coming)
        i, pos = position()
    if i is not None:       # Fewer minutes ahead: let go of what is over
        while len(parts) > i + 2 and ahead() - parts[-1]["end"] >= settings["ahead"]:
            drop([parts.pop()])
    remember()
    wake.set()
    return state()

async def run(*command, seconds):
    process = await asyncio.create_subprocess_exec(*command, stdin=asyncio.subprocess.DEVNULL, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE)
    try:
        async with asyncio.timeout(seconds): out, err = await process.communicate()
    except TimeoutError:
        process.kill()
        raise HTTPException(504, "That took too long. Try again")
    return process.returncode, out.decode(errors="replace"), err.decode(errors="replace")

async def take_song(path, name):
    id = uuid.uuid4().hex[:12]
    code, _, _ = await run("ffmpeg", "-v", "error", "-y", "-protocol_whitelist", "file,pipe", "-i", str(path), "-map", "0:a:0", "-t", "900", "-ar", str(RATE), "-ac", "2", str(SONGS / f"{id}.flac"), seconds=90)
    if code or sf.info(str(SONGS / f"{id}.flac")).duration < 10:
        (SONGS / f"{id}.flac").unlink(missing_ok=True)
        raise HTTPException(422, "I can't use that file. Give me a song of at least 10 seconds, for example an mp3")
    bpm, key = await asyncio.to_thread(ear.measure, SONGS / f"{id}.flac")
    direction["song"] = {"id": id, "name": name[:120], "bpm": bpm, "key": key}
    asyncio.get_running_loop().create_task(hear_song(dict(direction["song"])))
    needed = {id} | {r["direction"]["song"]["id"] for r in [*favorites, *recipes.values()] if r["direction"]["song"]}
    for old in sorted(SONGS.glob("*.flac"), key=lambda f: f.stat().st_mtime)[:-6]:
        if old.stem not in needed: old.unlink()
    turn({"song"})
    return state()

@app.post("/api/song/file")
async def song_file(file: UploadFile = File(...)):
    with tempfile.TemporaryDirectory() as folder:
        size = 0
        with open(f"{folder}/in", "wb") as out:
            while piece := await file.read(2**20):
                size += len(piece)
                if size > 80 * 2**20: raise HTTPException(413, "That file is over 80 MB. Use an mp3")
                out.write(piece)
        return await take_song(f"{folder}/in", re.sub(r"[_\s]+", " ", Path(file.filename or "Your song").stem).strip())

@app.post("/api/song/name")
async def song_name(request: Request):
    name = re.sub(r"\s+", " ", str((await request.json()).get("name", ""))).strip()[:150]
    if len(name) < 2: raise HTTPException(422, "Type the name of a song")
    with tempfile.TemporaryDirectory() as folder:
        code, out, err = await run(os.environ.get("UVX", "uvx"), "--from", "yt-dlp[default]", "yt-dlp", "--js-runtimes", "node", "--no-playlist", "-q", "--no-warnings", "--match-filters", "duration<900",
                                   "-f", "ba/b", "-o", f"{folder}/in.%(ext)s", "--no-simulate", "--print", "title", "--", f"ytsearch1:{name}", seconds=100)
        found = [f for f in Path(folder).iterdir() if f.name.startswith("in.")]
        if code or not found: raise HTTPException(404, f"I couldn't get “{name}”. Try the artist and title, or add an mp3")
        return await take_song(found[0], out.strip().splitlines()[0] if out.strip() else name)

@app.post("/api/favorites")
async def save_favorite(request: Request):
    """Saves the settings of now, or those that made a part."""
    said = await request.json()
    made = recipe()
    if said.get("part"):
        i = find(said["part"])
        if i is None or str(parts[i]["version"]) not in recipes: raise HTTPException(404, "The settings of that part are gone")
        made = copy.deepcopy(recipes[str(parts[i]["version"])])
    if len(favorites) >= 60: raise HTTPException(422, "You have 60 saved already. Delete one first")
    text = made["direction"]["text"]
    name = re.sub(r"\s+", " ", str(said.get("name") or "")).strip() or (score.title(score.read(text)) if text else "") or (made["direction"]["song"] or {}).get("name", "") or "My settings"
    favorites.insert(0, {"id": uuid.uuid4().hex[:10], "name": name[:60], **made})
    keep_favorites()
    return state()

@app.post("/api/favorites/{id}")
async def use_favorite(id: str, request: Request):
    """Plays saved settings, gives them another name, puts the settings of now in them, or deletes them."""
    global sheet, wish
    said = await request.json()
    favorite = next((f for f in favorites if f["id"] == id), None)
    if not favorite: raise HTTPException(404, "Those settings are gone")
    if said.get("do") == "delete": favorites.remove(favorite)
    elif said.get("do") == "replace": favorite.update(recipe())
    elif said.get("do") == "name": favorite["name"] = re.sub(r"\s+", " ", str(said.get("name") or "")).strip()[:60] or favorite["name"]
    else:
        made = copy.deepcopy(favorite)
        direction.update({"loopkey": ""} | {k: v for k, v in made["direction"].items() if k in direction})
        if direction["song"] and not (SONGS / f"{direction['song']['id']}.flac").exists(): direction["song"] = None
        sheet = score.read(direction["text"])
        wish += 1       # Words that are still being written belong to the old settings
        status["writing"] = False
        songs[:] = [made["words"]] if made["words"] else []
        turn({"text", "chords", "key", "song", "about", "sing"})
        return state()
    keep_favorites()
    return state()

@app.post("/api/keep/{id}")
async def keep(id: str):
    i = find(id)
    if i is None: raise HTTPException(404, "That part is gone")
    parts[i]["kept"] = not parts[i]["kept"]
    remember()
    return state()

@app.post("/api/try")
async def try_out(request: Request):
    """For tests on this computer: makes something with the model that is already loaded, so no second one is needed."""
    global lent
    if not LEND or request.client.host != request.scope["server"][0]: raise HTTPException(404)
    if ahead() < min(100, settings["ahead"] * 0.6) and present(): raise HTTPException(503, "The radio needs the model now")
    lent = time.time()
    try: return await engine.make(await request.json())
    finally: lent = time.time()

@app.get("/audio/{id}.flac")
async def audio(id: str):
    i = find(id)
    if i is None: raise HTTPException(404)
    return FileResponse(file_of(parts[i]), media_type="audio/flac", headers={"Cache-Control": "private, max-age=86400"})

def stitch(chosen):
    """What was heard, blended the way the player does it, in pieces so that hours of it fit in memory."""
    hold, over = np.zeros((0, 2), np.float32), None     # The last second so far, and how the last part would have gone on
    for part in chosen:
        try: data, _ = sf.read(str(file_of(part)), dtype="float32", always_2d=True)
        except (OSError, sf.SoundFileError): continue
        data *= part["gain"]
        start, end = int(part["pre"] * RATE), int((part["pre"] + part["end"]) * RATE)
        lap = min(RATE, start, len(hold))
        up = np.linspace(0, 1, lap or RATE, dtype=np.float32)[:, None]
        piece = data[start - lap:end].copy()
        if lap:
            down = 1 - up
            if not part["seamless"]: up, down = np.sqrt(up), np.sqrt(down)
            piece[:lap] = piece[:lap] * up + hold[-lap:] * down
            hold = hold[:-lap]
        elif over is not None:
            n = min(len(over), len(piece))
            piece[:n] += over[:n] * (1 - up[:n])
        out = np.concatenate([hold, piece])
        yield out[:-RATE]
        hold, over = out[-RATE:], data[end:end + RATE].copy()
    if over is not None and len(over): hold = np.concatenate([hold, over * np.linspace(1, 0, len(over), dtype=np.float32)[:, None]])      # Don't stop dead
    yield hold

def as_mp3(chosen, out):
    process = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "f32le", "-ar", str(RATE), "-ac", "2", "-i", "-", "-b:a", "256k", out], stdin=subprocess.PIPE)
    for piece in stitch(chosen): process.stdin.write(np.clip(piece, -1, 1).astype("<f4").tobytes())
    process.stdin.close()
    if process.wait(): raise RuntimeError("the mp3 couldn't be made")

@app.get("/api/recording.mp3")
async def recording(id: str | None = None, first: str | None = None, last: str | None = None):
    """One part, everything from the first to the last part, or all that was heard."""
    i, pos = position()
    chosen = [dict(p) for p in parts if p["heard"] or p["id"] in (id, first, last)]
    if id: chosen = [p for p in chosen if p["id"] == id]
    elif first or last:
        at = [n for n, p in enumerate(chosen) if p["id"] in (first, last)]
        if len(at) < (1 if first == last else 2): raise HTTPException(404, "Those parts are gone")
        chosen = chosen[min(at):max(at) + 1]
    elif chosen and i is not None and chosen[-1]["id"] == parts[i]["id"]: chosen[-1]["end"] = max(1.0, min(chosen[-1]["end"], pos))
    if not chosen: raise HTTPException(404, "Nothing has played yet")
    if sum(p["end"] for p in chosen) > 6 * 3600: raise HTTPException(422, "That is over 6 hours. Choose a shorter stretch")
    folder = tempfile.mkdtemp(dir=DATA)
    try: await asyncio.to_thread(as_mp3, chosen, f"{folder}/radio.mp3")
    except BaseException:
        shutil.rmtree(folder, True)
        raise
    name = re.sub(r"[^\w ,&'-]", "", chosen[0]["says"]).strip()[:50] or "radio"
    return FileResponse(f"{folder}/radio.mp3", filename=f"{name} {time.strftime('%Y-%m-%d %H.%M')}.mp3", background=BackgroundTask(shutil.rmtree, folder, True))

app.mount("/", StaticFiles(directory=HERE / "static", html=True))
