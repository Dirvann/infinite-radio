"""Checks what is understood from pasted text. Run with ACE-Step's Python."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import chords, score
def same(what, got, want):
    print("ok  " if got == want else "FAIL", what, "" if got == want else f"{got!r}, not {want!r}")
    if got != want: same.bad = True
same.bad = False
a = score.read("""Neo-soul, 84 bpm, dusty and laid back, swing 58%
Count  1 e & a 2 e & a 3 e & a 4 e & a
Hat    x - x x x - x - x - x x x - x -
Rim    - - - - X - - - - - - - X - - -
Ghost  - - - - - - - g - g - - - - - g
Rhodes X - - - - - x - - - - - - - - -

Harmony: four-chord loop, one chord per bar: Gm9, Cm9, Ab13, D7#9b13.
Mix: warm tape, no reverb""")
same("lines", [(t["name"], t["role"], t["steps"]) for t in a["tracks"]], [("Hat", "hat", "x-xxx-x-x-xxx-x-"), ("Rim", "rim", "----X-------X---"), ("Ghost", "ghost", "-------g-g-----g"), ("Rhodes", "keys", "X-----x---------")])
same("chords", a["chords"], "Gm9 | Cm9 | Ab13 | D7#9b13")
same("tempo, swing, bar", (score.tempo(a["words"], 100), a["swing"], a["per"], a["beats"], a["bars"]), (84, 0.58, 16, 4, 1))
same("words", a["words"], "Neo-soul, 84 bpm, dusty and laid back, swing 58%\nMix: warm tape, no reverb")
b = score.read("BD|x---x---x---x---|x---x---x---x-x-|\nHH: x.x.x.x.x.x.x.x.\nOpen Hat x - - - x - - - \nSD ----o-------o---\nin C# minor")
same("tabs", [(t["role"], t["steps"]) for t in b["tracks"]], [("kick", "x---x---x---x---x---x---x---x-x-"), ("hat", "x-x-x-x-x-x-x-x-" * 2), ("open", ("x---x---" + "-" * 8) * 2), ("snare", "----o-------o---" * 2)])
same("two bars and a key", (b["bars"], b["key"]), (2, "C# minor"))
w = score.read("Count 1 e & a 2 e & a 3 e & a\nKick x - - - - - - - - - - -\n")
same("three beats", (w["per"], w["beats"]), (12, 3))
for plain in ("warm lo-fi hip hop, soft electric piano", "A sad song - for my cat", "Epic battle\nbig drums\nchoir", "Add a harp. Go slower!"):
    p = score.read(plain); same(f"plain text: {plain[:20]!r}", (p["tracks"], p["chords"], p["words"]), ([], "", plain))
same("chord line", score.read("Am F C G").get("chords"), "Am | F | C | G")
same("two bars each", score.read("Chords, two bars each: Am, F").get("chords"), "Am | Am | F | F")
same("D7#9b13", chords.parse("D7#9b13")[0][2], sorted({2, 6, 9, 0, 5, 10}))
same("Cmaj7(#11)", chords.parse("Cmaj7(#11)")[0][2], [0, 4, 6, 7, 11])
same("long text is cut at a comma", (len(score.describe(score.read("warm soft piano, " * 90))[0]) <= 900, score.describe(score.read("warm soft piano, " * 90))[1]), (True, True))
for words, now, hand, want in (("tense strings, a bit faster", 100, True, 108), ("slower please", 100, True, 84), ("slow sad piano", 100, True, 70), ("dark drum and bass", 100, False, 174), ("dark drum and bass", 100, True, None),
                                ("slow evolving pads, ambient", 100, False, 66), ("warm piano", 100, False, None), ("fast techno, 135 BPM", 90, False, 135), ("half-time drums", 140, True, 70)):
    same(f"tempo of {words!r}", score.tempo(words, now, hand), want)
same("moving chords and keys", [score.moved("Gm9", 2), score.moved("F# minor", 3), score.moved("Bb major", -1)], ["Am9", "A minor", "A major"])
same("asks for key changes", [score.read(w)["modulate"] for w in ("pop with a key change", "no key changes", "keys and bass")], [True, False, False])
import os, tempfile
os.environ["RADIO_DATA"] = tempfile.mkdtemp()
import server, soundfile
server.direction.update(chords="Gm9 | Cm9 | Ab13 | D7#9b13", bpm=80, modulate=2)
seen, lengths = [], set()
for _ in range(12):
    with tempfile.TemporaryDirectory() as folder:
        job, after, _ = server.plan(folder)
        lengths.add(round(job["seconds"], 3))
        assert soundfile.info(job["src"]).duration >= job["pre"] + job["seconds"]
    server.spot.update(after); seen.append(after["shift"])
same("the loop changes key every other part", (seen[:2], len(set(seen)) > 2, all(seen[i] == seen[i + 1] for i in range(0, 12, 2))), ([0, 0], True, True))
same("parts are whole rounds of the loop", all(abs(s / 12 - round(s / 12)) < 1e-6 for s in lengths), True)
d = score.read((Path(__file__).parent / "example2.txt").read_text())
said = score.describe(d)[0]
same("a long brief", (d["chords"], d["key"], len(d["sections"]), d["swing"], len(d["unwanted"])), ("Gm9 | Gm9 | Cm9 | Cm9 | Ab13 | Ab13 | D7#9b13 | D7#9b13", "G minor", 7, 0.5, 7))
same("what you don't want isn't named, every subject is", ([w for w in ("house", "techno", "vocal", "exclude", " no ") if w in said.lower()], [w for w in ("Hats", "Bass", "Rhodes", "Mix") if w not in said], len(said) <= 900), ([], [], True))
same("exclude on one line", score.read("sad piano\nExclude: drums, bass")["unwanted"], ["drums", "bass"])
# Singing: a song goes on over the parts, and carries on where the music was cut
import asyncio, lyrics
same("own lyrics", [p["name"] for p in lyrics.own("[Verse]\na b\nc d\n\nChorus:\ne\nf")["parts"]], ["Verse", "Chorus"])
same("a subject isn't lyrics", (lyrics.own("missing the last train"), lyrics.own("a cat\non a boat")), (None, None))
song = {"title": "T", "parts": [{"name": n, "lines": [f"{n} {i}" for i in range(4)]} for n in ("Verse 1", "Chorus", "Verse 2", "Chorus", "Bridge", "Chorus")], "own": False}
server.write_ahead = lambda: asyncio.sleep(0)
async def singing():
    server.LOOP = asyncio.get_running_loop()
    server.direction.update(sing=True, chords="", modulate=0)
    server.songs[:] = [song, {**song, "title": "U"}]
    server.spot.update(line=0)
    got, before = [], None
    for _ in range(5):
        after = dict(server.spot)
        words = server.words_for(40, before, after)
        server.spot.update(after)
        got.append((words or {}).get("title", "-") + str((words or {}).get("n", "")))
    same("two blocks a part, a rest, the next song", got, ["T0", "T2", "T4", "-", "U0"])
    server.songs[:], got = [song, {**song, "title": "U"}], []
    server.spot.update(line=0)
    for _ in range(2):
        after = dict(server.spot); words = server.words_for(120, None, after); server.spot.update(after); got.append((words["title"], len(words["parts"])))
    same("a long part sings a whole song, then the next", got, [("T", 6), ("U", 6)])
    part = {"song": {"title": "T", "n": 0, "parts": song["parts"][:2]}, "length": 40, "end": 40}
    same("the model hears the last lines again", server.tail_words(part), ["Chorus 2", "Chorus 3"])
    server.songs[:] = [song]
    make = lambda i, n, heard: {"id": str(i), "pre": 0, "length": 40.0, "end": 40.0, "heard": heard, "kept": False, "version": 1, "song": {"title": "T", "n": n, "parts": song["parts"][n:n + 2]}}
    server.parts[:] = [make(1, 0, True), make(2, 2, False), make(3, 4, False)]
    server.now.update(id="1", pos=30.0, playing=False); server.spot["line"] = 6
    server.turn({"energy"}); same("a change late in a part sings on", server.spot["line"], 2)
    server.parts[:] = [make(1, 0, True), make(2, 2, False)]; server.now["pos"] = 5.0; server.spot["line"] = 4
    server.turn({"energy"}); same("a change early in a song starts it again", server.spot["line"], 0)
asyncio.run(singing())
import ear, numpy, chords as book
# Joining parts: a steady tone must stay steady over every kind of join
tone = lambda a, b: numpy.repeat(numpy.sin(2 * numpy.pi * 200 * numpy.arange(int(a * 48000), int(b * 48000)) / 48000)[:, None] * 0.3, 2, 1)
made, at = [], 0.0
for i, (pre, end, long, seamless) in enumerate(((0, 6, 8, False), (2, 5, 9, True), (0, 4, 7, False), (2, 6, 6, True))):
    soundfile.write(server.PARTS / f"j{i}.flac", tone(at - pre, at + long + 1), 48000)
    made.append({"id": f"j{i}", "pre": pre, "end": end, "gain": 1.0, "seamless": seamless}); at += end
whole = numpy.concatenate(list(server.stitch(made)))
level = [float(numpy.sqrt((whole[int(t * 48000):int(t * 48000) + 4800] ** 2).mean())) for t in numpy.arange(0, 20.8, 0.1)]
same("a stretch is as long as its parts, with a second to fade", round(len(whole) / 48000, 2), 22.0)
same("no dips at the joins", min(level) > 0.2, True)
for bpm in (84, 120, 146):
    soundfile.write(folder := tempfile.mktemp(".wav"), score.guide(score.read("Kick X---X---X---X---\nHat --x---x---x---x-\nSnare ----X-------X---"), book.parse("Cm | Ab | Eb | Bb"), bpm, 40), 48000)
    got = ear.measure(folder)
    same(f"hears {bpm} BPM and the key", (abs(got[0] - bpm) <= 1, got[1] in ("C minor", "Eb major")), (True, True))
sys.exit(same.bad)
