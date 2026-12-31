"""Checks saving, downloading, stopping and starting, on a radio of its own. Run with ACE-Step's Python."""
import json, os, subprocess, sys, tempfile, time, urllib.error, urllib.request
from pathlib import Path
PORT = 10292
BASE = f"http://127.0.0.1:{PORT}"
here = Path(__file__).resolve().parent.parent
folder = tempfile.mkdtemp()
def ask(path, body=None, raw=False):
    request = urllib.request.Request(BASE + path, None if body is None else json.dumps(body).encode(), {"Origin": BASE})
    with urllib.request.urlopen(request, timeout=60) as answer: got = answer.read()
    return got if raw else json.loads(got)
def start():
    process = subprocess.Popen([here / "start"], env={**os.environ, "RADIO_DATA": folder, "RADIO_PORT": str(PORT), "RADIO_IDLE": "5", "RADIO_BORROW": os.environ.get("RADIO_BORROW", "")}, stdout=open(f"{folder}/log", "a"), stderr=subprocess.STDOUT)
    for _ in range(60):
        try: ask("/api/state"); return process
        except (urllib.error.URLError, ConnectionError): time.sleep(0.25)
    raise SystemExit("the server didn't start")
def check(ok, what):
    print("ok  " if ok else "FAIL", what, flush=True)
    global bad
    bad |= not ok
hear = lambda id=None, pos=0, playing=True: ask("/api/listen", {"client": "test", "playing": playing, "id": id, "pos": pos, "take": True})
def until(good, seconds=60, **where):
    end = time.time() + seconds
    while time.time() < end:
        state = hear(**where)
        if good(state): return state
        time.sleep(0.5)
    raise SystemExit(f"waited too long: {state['status']}")
bad, server = False, start()
try:
    ask("/api/settings", {"part": 60, "ahead": 120, "save": 0})
    state = until(lambda s: s["status"]["ahead"] >= 120)
    a, b = state["parts"][:2]
    check(True, f"made {[p['length'] for p in state['parts']]} s, error: {state['status']['error'] or 'none'}")
    time.sleep(4)
    check(len(hear()["parts"]) == len(state["parts"]), "stops when enough is ready")
    hear(a["id"], 5); ask(f"/api/keep/{a['id']}", {})
    c = until(lambda s: len(s["parts"]) > 3, id=b["id"], pos=b["end"] - 1)["parts"][2]
    ids = [p["id"] for p in until(lambda s: b["id"] not in [p["id"] for p in s["parts"]], id=c["id"], pos=3)["parts"]]
    check(a["id"] in ids and not (Path(folder) / "parts" / f"{b['id']}.flac").exists(), "with saving off, a played part goes away and a kept one stays")
    check(len(ask("/api/recording.mp3", raw=True)) > 200_000 and len(ask(f"/api/recording.mp3?id={a['id']}", raw=True)) > 200_000, "downloads work")
    heard = [p for p in ask("/api/state")["parts"] if p["heard"]]
    mp3 = ask(f"/api/recording.mp3?first={heard[0]['id']}&last={heard[-1]['id']}", raw=True)
    (Path(folder) / "range.mp3").write_bytes(mp3)
    long = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", f"{folder}/range.mp3"], capture_output=True, text=True).stdout)
    check(len(heard) > 1 and abs(long - sum(p["end"] for p in heard) - 1) < 0.5, f"a stretch of {len(heard)} parts is one mp3 of {long:.0f} s")
    gone = {p.name for p in (Path(folder) / "parts").iterdir()} - {f"{p['id']}.flac" for p in ask("/api/state")["parts"]}
    check(len(gone) <= 1, "no forgotten files")
    ask("/api/direction", {"text": "loud punk", "bpm": 160})
    liked = ask("/api/favorites", {"part": c["id"]})["favorites"][0]
    back = ask(f"/api/favorites/{liked['id']}", {})["direction"]
    check(back["text"] != "loud punk" and back["bpm"] != 160, f"liking a part brings its settings back ({liked['name']})")
    at = ask("/api/state")["parts"][-1]["id"]
    hear(at, 1)
    ask("/api/settings", {"whole": True, "part": 90, "ahead": 120})
    for what, said in (("free", {"text": "gentle folk guitar", "chords": ""}), ("with chords", {"text": "gentle folk guitar", "chords": "Am | F | C | G"})):
        ask("/api/direction", said)
        p = until(lambda s: s["parts"][-1]["version"] == s["version"], id=at, pos=1)["parts"][-1]
        peaks = ask(f"/api/peaks?ids={p['id']}")[p["id"]]
        shape = [round(max(peaks[max(0, len(peaks) - 8 * k - 8):len(peaks) - 8 * k]), 2) for k in range(5, -1, -1)]
        check(p["pre"] == 0 and 40 < p["length"] < 101 and shape[-1] < 0.5 * max(peaks), f"a whole song ({what}) of {p['length']:.0f} s ends by itself: {shape}")
    before = [p["id"] for p in ask("/api/state")["parts"]]
    server.terminate(); server.wait(20); server = start()
    check(len(ask("/api/state")["favorites"]) == 1, "saved settings survive a restart")
    check([p["id"] for p in ask("/api/state")["parts"]][:3] == before[:3], "a restart keeps the music")
    ask("/api/settings", {"ahead": 300})
    until(lambda s: s["status"]["engine"] == "on")
    end = time.time() + 50
    while (state := ask("/api/state"))["status"]["engine"] != "off" and time.time() < end: time.sleep(1)
    check(state["status"]["engine"] == "off", "frees the graphics card when nobody listens")
finally:
    server.terminate()
sys.exit(bad)
