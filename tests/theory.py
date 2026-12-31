"""Does the picker play the same notes as the radio? node tests/theory.mjs | python tests/theory.py"""
import json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import chords
bad, offered = 0, json.load(sys.stdin)
for name, heard in offered.items():
    try: _, _, tones, bass, _ = chords.parse(name)[0]
    except chords.ChordError as error: print("FAIL", error); bad += 1; continue
    if heard["tones"] != tones or heard["bass"] != bass: print("FAIL", name, heard, tones, bass); bad += 1
print("FAIL" if bad else "ok  ", f"{len(offered)} chords sound the same in the picker and the radio")
sys.exit(bool(bad))
