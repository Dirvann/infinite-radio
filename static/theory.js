// Which chords belong to a key, what they do, and which notes are in them.
const NOTE = { C: 0, D: 2, E: 4, F: 5, G: 7, A: 9, B: 11 }, LETTERS = "CDEFGAB";
export const pitch = name => (NOTE[name[0]] + (name.match(/#/g)?.length ?? 0) - (name.slice(1).match(/b/g)?.length ?? 0) + 12) % 12;

/** Each chord: half steps above the key, letters above the key, its kind when simple, with a 7th, and rich. */
const HOME = {
    major: { rest: [[0, 0, "", "maj7", "maj9"], [9, 5, "m", "m7", "m9"], [4, 2, "m", "m7", "m7"]], move: [[5, 3, "", "maj7", "maj9"], [2, 1, "m", "m7", "m9"]], pull: [[7, 4, "", "7", "9"], [11, 6, "dim", "m7b5", "m7b5"]] },
    minor: { rest: [[0, 0, "m", "m7", "m9"], [3, 2, "", "maj7", "maj9"], [8, 5, "", "maj7", "maj9"]], move: [[5, 3, "m", "m7", "m9"], [10, 6, "", "7", "9"], [2, 1, "dim", "m7b5", "m7b5"]], pull: [[7, 4, "", "7", "7b9"], [11, 6, "dim", "dim7", "dim7"]] },
};
const SPECIAL = {
    major: [["Bittersweet", 5, 3, "m", "m7", "m9"], ["Epic", 8, 5, "", "maj7", "maj9"], ["Rock lift", 10, 6, "", "7", "9"], ["Longing", 4, 2, "7", "7", "7b9"], ["Bright push", 2, 1, "7", "7", "9"], ["Floating", 7, 4, "sus4", "7sus4", "9sus4"], ["Smoky", 1, 1, "7", "7", "13"], ["Spicy", 7, 4, "7#9", "7#9", "7#9b13"], ["Bluesy", 0, 0, "7", "7", "13"], ["Sliding", 6, 3, "dim", "dim7", "dim7"]],
    minor: [["Smoky", 1, 1, "", "7", "13"], ["Spicy", 7, 4, "7#9", "7#9", "7#9b13"], ["Soft", 7, 4, "m", "m7", "m9"], ["Glow", 5, 3, "", "7", "9"], ["Floating", 7, 4, "sus4", "7sus4", "9sus4"], ["Mystery", 0, 0, "mmaj7", "mmaj7", "mmaj7"], ["Noir", 0, 0, "m6", "m6", "m6/9"], ["Lush", 8, 5, "6", "7", "13"], ["Sunrise", 0, 0, "", "maj7", "maj9"], ["Sliding", 6, 3, "dim", "dim7", "dim7"]],
};
const LOOPS = {
    major: [["Pop", 0, 7, 9, 5], ["Jazz turn", 2, 7, 0, 9], ["Dreamy", 0, 4, 5, "Bittersweet"], ["Hopeful", 5, 0, 7, 9], ["Epic end", "Epic", "Rock lift", 0, 0], ["Soulful", 0, "Longing", 9, "Bittersweet"]],
    minor: [["Neo-soul", 0, 5, "Smoky", "Spicy"], ["Film", 0, 8, 3, 10], ["Sad ballad", 0, 5, 8, 7], ["Spanish", 0, 10, 8, 7], ["Night drive", 8, 10, 0, 0], ["Late jazz", 2, "Spicy", 0, "Noir"]],
};
/** What often comes after a chord, as half steps above the key. */
const NEXT = { major: { 0: [5, 7, 9, 2], 2: [7], 4: [9, 5], 5: [7, 0, 2], 7: [0, 9], 9: [5, 2], 11: [0], 1: [0], 8: [10, 0], 10: [0, 5], 6: [7] }, minor: { 0: [5, 8, 10, 3], 2: [7], 3: [8, 10], 5: [7, 0, 10], 7: [0, 8], 8: [10, 2, 3], 10: [3, 0], 11: [0], 1: [7, 0], 6: [7] } };

function spell(key, half, letters) {
    const letter = LETTERS[(LETTERS.indexOf(key[0]) + letters) % 7], want = (pitch(key) + half) % 12;
    const off = (want - NOTE[letter] + 18) % 12 - 6;
    return Math.abs(off) < 2 ? letter + ["b", "", "#"][off + 1] : ["C", "Db", "D", "Eb", "E", "F", "F#", "G", "Ab", "A", "Bb", "B"][want];
}
/** Everything to choose from: { rest, move, pull, special: [{ name, half, feel }], loops: [{ name, chords }] } */
export function palette(key, mode, colour) {
    const make = ([half, letters, ...kinds], feel) => ({ name: spell(key, half, letters) + kinds[colour], half, feel });
    const out = Object.fromEntries(Object.entries(HOME[mode]).map(([group, list]) => [group, list.map(c => make(c))]));
    out.special = SPECIAL[mode].map(([feel, ...c]) => make(c, feel));
    const home = [...out.rest, ...out.move, ...out.pull];
    out.loops = LOOPS[mode].map(([name, ...steps]) => ({ name, chords: steps.map(s => (typeof s === "string" ? out.special.find(c => c.feel === s) : home.find(c => c.half === s)).name) }));
    return out;
}
export const follows = (key, mode, chord) => { const root = chord?.match(/^[A-G][#b]?/)?.[0]; return root ? NEXT[mode][(pitch(root) - pitch(key) + 12) % 12] ?? [] : [0]; };

/** The notes of a chord as { root, bass, tones }, or null when the name makes no sense. */
export function notes(name) {
    const found = name.trim().match(/^([A-G][#b]?)(.*?)(?:\/([A-G][#b]?))?$/);
    if (!found) return null;
    const root = pitch(found[1]), kind = found[2].replace(/[()]/g, "").replace(/^(Maj|M|ma(?!j))(?=\d|$)/, "maj").replace(/^(min|mi|-)/, "m"), tones = new Set([0]), has = r => r.test(kind);
    const minor = has(/^m(?!aj)/), dim = has(/^dim/), major7 = has(/maj(7|9|11|13)/);
    if (has(/sus2/)) tones.add(2); else if (has(/sus/)) tones.add(5); else if (kind !== "5") tones.add(minor || dim ? 3 : 4);
    if (has(/b5/) || dim) tones.add(6); else if (has(/#5|aug|^\+/)) tones.add(8); else tones.add(7);
    if (major7) tones.add(11); else if (has(/dim7/) || has(/6/)) tones.add(9); else if (has(/^m?(7|9|11|13)/)) tones.add(10);
    if (has(/(^|[^#b])9|11$|\/9/) && !has(/#11$/)) tones.add(2);
    if (has(/b9/)) tones.add(1);
    if (has(/#9/)) tones.add(3);
    if (has(/#11/)) tones.add(6); else if (has(/11/)) tones.add(5);
    if (has(/b13/)) tones.add(8); else if (has(/13/)) tones.add(9);
    return { root, bass: found[3] ? pitch(found[3]) : root, tones: [...tones].map(t => (t + root) % 12).sort((a, b) => a - b) };
}

const KEYNAMES = ["C", "C#", "D", "Eb", "E", "F", "F#", "G", "Ab", "A", "Bb", "B"], SCALE = { major: [0, 2, 4, 5, 7, 9, 11], minor: [0, 2, 3, 5, 7, 8, 10, 11] };
/** The key a loop is in, like "G minor": where most notes fit, and where it starts or is pulled to. */
export function keyOf(bars) {
    const chords = bars.flatMap(b => b.split(/\s+/)).map(notes).filter(Boolean);
    let best = null, most = -1;
    if (chords.length) for (let root = 0; root < 12; root++) for (const mode of ["major", "minor"]) {
        const inside = t => SCALE[mode].includes((t - root + 12) % 12);
        let score = chords.reduce((s, c) => s + c.tones.filter(inside).length / c.tones.length, 0) / chords.length * 12;
        const third = (root + (mode === "major" ? 4 : 3)) % 12, home = c => c.root === root && c.tones.includes(third);
        if (home(chords[0])) score += 0.7;
        if (home(chords.at(-1))) score += 0.3;
        if (chords.some(home)) score += 0.4;
        if (chords.some(c => c.root === (root + 7) % 12 && c.tones.includes((root + 11) % 12))) score += 0.6;
        if (score > most) { most = score; best = `${KEYNAMES[root]} ${mode}`; }
    }
    return best;
}
/** The same loop in another key. From minor to major, or back, every chord of the key becomes its counterpart; chords from outside the key only move along. */
export function moveTo(bars, from, to) {
    const [oldKey, oldMode] = from.split(" "), [newKey, newMode] = to.split(" ");
    if (oldMode !== newMode) {
        const all = mode => Object.values(HOME[mode]).flat(), name = { "C#": "Db" }[newKey] ?? newKey;
        return bars.map(b => b.split(/\s+/).map(c => {
            const root = c.match(/^[A-G][#b]?/)?.[0];
            if (!root) return c;
            const half = (pitch(root) - pitch(oldKey) + 12) % 12, was = all(oldMode).find(h => h[0] === half), now = was && all(newMode).find(h => h[1] === was[1] && !(oldMode === "minor" && half === 10));
            if (!now) {
                const [, over] = c.slice(root.length).match(/\/([A-G][#b]?)$/) ?? [];
                const kind = over ? c.slice(root.length, -over.length - 1) : c.slice(root.length), at = h => spell(name, h, was && h === half ? was[1] : [0, 1, 1, 2, 2, 3, 3, 4, 5, 5, 6, 6][h]);
                return at(half) + kind + (over ? "/" + at((pitch(over) - pitch(oldKey) + 12) % 12) : "");
            }
            const rich = /9|11|13/.test(c.replace("add9", "")) ? 2 : /7/.test(c) ? 1 : 0;
            return spell(name, now[0], now[1]) + now[2 + rich];
        }).join(" "));
    }
    const by = pitch(to.split(" ")[0]) - pitch(from.split(" ")[0]) + 12, sharp = /^([GDAEB]|F#) major|^([EB]|F#|C#) minor/.test(to);
    const names = sharp ? ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"] : ["C", "Db", "D", "Eb", "E", "F", "Gb", "G", "Ab", "A", "Bb", "B"];
    return bars.map(b => b.replace(/(^|\s|\/)([A-G][#b]?)/g, (_, before, root) => before + names[(pitch(root) + by) % 12]));
}
