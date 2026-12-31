// Prints every chord the picker can offer, with its notes, for tests/score.py's neighbour below: node tests/theory.mjs | python tests/theory.py
import { palette, notes, keyOf } from "../static/theory.js";
const all = {};
for (const key of ["C", "Db", "D", "Eb", "E", "F", "F#", "G", "Ab", "A", "Bb", "B"]) for (const mode of ["major", "minor"]) for (const colour of [0, 1, 2]) {
    const p = palette(key, mode, colour);
    for (const c of [...p.rest, ...p.move, ...p.pull, ...p.special]) all[c.name] = notes(c.name);
    for (const l of p.loops) for (const c of l.chords) all[c] = notes(c);
}
for (const typed of ["Gadd9", "C6/9", "Bb/D", "Cmaj7(#11)", "F#m7b5", "Am11", "E+", "D5", "C-7", "CM7"]) all[typed] = notes(typed);
console.log(JSON.stringify(all));
for (const [loop, want] of [["Cm9 | Abmaj9 | Bb9 | Gm9 | G7#9b13", "C minor"], ["Gm9 | Cm9 | Ab13 | D7#9b13", "G minor"], ["C | G | Am | F", "C major"], ["Am | F | C | G", "A minor"], ["Dm7 | G7 | Cmaj7 | Am7", "C major"], ["Em | Cmaj7 | Gadd9 | D", "E minor"], ["F | C | G | Am", "C major"], ["Fmaj7 | Em7 | Dm7 | Cmaj7", "C major"]])
    if (keyOf(loop.split(" | ")) !== want) { console.error("FAIL", loop, "is not in", keyOf(loop.split(" | "))); process.exitCode = 1; }
let wrong = [];
for (const key of ["C", "Eb", "F#", "A"]) for (const mode of ["major", "minor"]) for (const l of palette(key, mode, 1).loops) { const got = keyOf(l.chords); if (got !== `${key} ${mode}`) wrong.push(`${l.name} in ${key} ${mode}: ${got}`); }
console.error("ready-made loops heard in another key:", wrong.length ? wrong.slice(0, 12) : "none");
