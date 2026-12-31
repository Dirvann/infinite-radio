// Building a chord loop by tapping: see it, hear it, change it.
import { palette, follows, notes, keyOf, moveTo } from "./theory.js";
const $ = id => document.getElementById(id);

/** `typed` runs when the loop changes; `duck(seconds)` makes the radio softer while chords sound; `tempo()` gives the BPM. */
export function picker({ typed, duck, tempo }) {
    let bars = [], chosen = -1, sound = null, playing = [], timers = [];
    const kept = JSON.parse(localStorage.radioPicker ?? "{}");
    let key = kept.key ?? "C", mode = kept.mode ?? "minor", colour = kept.colour ?? 1, picked = !!kept.key;

    // ---- Hearing it
    function hush() { if (!sound) return; for (const t of timers) clearTimeout(t); timers = []; for (const g of playing) { g.gain.cancelScheduledValues(0); g.gain.setTargetAtTime(0, sound.currentTime, 0.03); } playing = []; for (const c of $("loop").children) c.classList.remove("now"); $("hear").textContent = "Listen"; }
    function strike(name, at, long) {
        const chord = notes(name);
        if (!chord) return;
        const out = sound.createGain(), soft = sound.createBiquadFilter(), loud = 0.17 * Number($("vol").value) ** 1.2;
        soft.type = "lowpass"; soft.frequency.setValueAtTime(2600, at); soft.frequency.setTargetAtTime(900, at, 0.5);
        out.gain.setValueAtTime(0, at); out.gain.linearRampToValueAtTime(loud, at + 0.012); out.gain.setTargetAtTime(loud * 0.45, at + 0.02, 0.5); out.gain.setTargetAtTime(0, at + long - 0.05, 0.06);
        soft.connect(out).connect(sound.destination);
        const all = [36 + chord.bass, ...chord.tones.map(t => t + (t < 4 ? 60 : 48))].map(n => 440 * 2 ** ((n - 69) / 12));
        all.forEach((f, i) => { const o = sound.createOscillator(); o.type = i ? "triangle" : "sine"; o.frequency.value = f; o.connect(soft); o.start(at); o.stop(at + long + 0.5); });
        playing.push(out);
    }
    function hear(list, long, loop) {
        sound ??= new AudioContext();
        void sound.resume();
        hush();
        duck(list.length * long + 0.3);
        const start = sound.currentTime + 0.04;
        list.forEach((bar, n) => {
            const chords = bar.split(/\s+/);
            chords.forEach((c, i) => strike(c, start + (n + i / chords.length) * long, long / chords.length));
            if (loop) timers.push(setTimeout(() => [...$("loop").children].forEach((e, i) => e.classList.toggle("now", i === n)), n * long * 1000));
        });
        if (loop) { $("hear").textContent = "Stop"; timers.push(setTimeout(hush, list.length * long * 1000)); }
    }

    // ---- Changing it
    function set(next, pick = -1) { bars = next.slice(0, 32); chosen = pick; $("chords").value = bars.join(" | "); typed(); draw(); }
    function add(name) {
        if (chosen >= 0) set(bars.map((b, i) => i === chosen ? name : b)); else set([...bars, name]);
    }
    const button = (text, act, kind = "") => { const b = document.createElement("button"); b.type = "button"; b.className = kind; b.textContent = text; b.onclick = act; return b; };
    function draw() {
        const focus = document.activeElement?.closest("#loop") ? [...$("loop").children].indexOf(document.activeElement) : -1;
        $("loop").replaceChildren(...bars.map((bar, i) => {
            const b = button(bar, () => { chosen = chosen === i ? -1 : i; if (chosen === i) hear([bar], 1.1); draw(); }, "bar");
            b.ariaPressed = i === chosen;
            b.onkeydown = e => { if (e.key === "Delete" || e.key === "Backspace") { e.preventDefault(); set(bars.filter((_, n) => n !== i)); } };
            return b;
        }));
        if (focus >= 0) $("loop").children[Math.min(focus, bars.length - 1)]?.focus();
        $("loopempty").hidden = bars.length > 0;
        $("hear").hidden = $("clear").hidden = !bars.length;
        $("edit").hidden = chosen < 0;
        const is = keyOf(bars), want = `${{ Db: "C#" }[key] ?? key} ${mode}`;
        $("moveloop").hidden = !is || is === want;
        $("moveloop").textContent = `Move my loop to ${want}`;
        $("moveloop").onclick = () => { set(moveTo(bars, is, want)); hear(bars, 1.1, true); };
        $("earlier").disabled = chosen < 1;
        $("later").disabled = chosen >= bars.length - 1;
        const all = palette(key, mode, colour), last = (chosen >= 0 ? bars[chosen - 1] : bars.at(-1))?.split(" ").at(-1), next = follows(key, mode, last);
        for (const group of ["rest", "move", "pull", "special"]) $(`p-${group}`).replaceChildren(...all[group].map(c => {
            // Tap the name to hear it, the plus to put it in the loop
            const both = document.createElement("span"), b = button(c.name, () => hear([c.name], 1.4), "chord"), plus = button(chosen >= 0 ? "⇄" : "+", () => add(c.name), "add");
            both.className = "tile";
            b.title = "Tap to hear";
            plus.title = plus.ariaLabel = chosen >= 0 ? `Swap in ${c.name}` : `Add ${c.name}`;
            if (c.feel) { const feel = document.createElement("small"); feel.textContent = c.feel; b.append(feel); }
            else if (next.includes(c.half)) { both.classList.add("next"); b.title = "Goes well next. Tap to hear"; }
            both.append(b, plus);
            return both;
        }));
        $("ready").replaceChildren(...all.loops.map(l => {
            const both = document.createElement("span"), b = button(l.name, () => hear(l.chords, 1.1), "chord"), use = button("Use", () => { hush(); set(l.chords); }, "add"), what = document.createElement("small");
            both.className = "tile";
            what.textContent = l.chords.join(" ");
            b.append(what);
            b.title = "Tap to hear";
            use.ariaLabel = `Use the loop ${l.name}`;
            both.append(b, use);
            return both;
        }));
        $("pickkey").value = key; $("pickmode").value = mode;
        for (const b of $("colour").children) b.ariaPressed = Number(b.value) === colour;
    }
    const move = by => { const next = [...bars]; [next[chosen], next[chosen + by]] = [next[chosen + by], next[chosen]]; set(next, chosen + by); };
    const letGo = () => { if (chosen >= 0) { chosen = -1; draw(); } };
    $("done").onclick = letGo;
    $("chordform").addEventListener("keydown", e => { if (e.key === "Escape") letGo(); });
    // Tapping anywhere that isn't a button lets go of the chord too
    $("chordform").addEventListener("click", e => { if (!e.target.closest("button, select, input, label")) letGo(); });
    $("earlier").onclick = () => move(-1);
    $("later").onclick = () => move(1);
    $("dropbar").onclick = () => set(bars.filter((_, i) => i !== chosen));
    $("clear").onclick = () => { if (sound) hush(); set([]); };
    $("hear").onclick = () => $("hear").textContent === "Stop" ? hush() : hear(bars, Math.min(2.4, 240 / tempo()), true);
    const keep = () => { picked = true; localStorage.radioPicker = JSON.stringify({ key, mode, colour }); draw(); };
    for (const name of ["C", "Db", "D", "Eb", "E", "F", "F#", "G", "Ab", "A", "Bb", "B"]) $("pickkey").add(new Option(name, name));
    $("pickkey").onchange = () => { key = $("pickkey").value; keep(); };
    $("pickmode").onchange = () => { mode = $("pickmode").value; keep(); };
    for (const b of $("colour").children) b.onclick = () => { colour = Number(b.value); keep(); };
    draw();
    return {
        /** Takes over what is in the text field; the key of the music is where to start, until another one is picked here. */
        read(musicKey) {
            const next = $("chords").value.split(/[|\n]/).map(b => b.trim().replace(/\s+/g, " ")).filter(Boolean);
            const found = !picked && musicKey?.match(/^(\S+) (major|minor)$/);
            if (found) { key = { "C#": "Db" }[found[1]] ?? found[1]; mode = found[2]; }
            if (next.join() !== bars.join()) { bars = next; chosen = -1; }
            draw();
        },
    };
}
