// Plays the parts the server makes, joined so you can't hear where one ends. Parts and joins are explained in server.py.
import { picker } from "./picker.js";
import { keyOf, moveTo } from "./theory.js";
const $ = id => document.getElementById(id);
const client = sessionStorage.radio ??= Math.random().toString(36).slice(2);
const LAP = 1;
let state = null, audio = null, master = null, wanted = false, current = null, taking = false, offset = 0, joinedLate = 0;
const loaded = new Map(), queued = new Map();   // Sounds by part; parts given to the speakers: { part, source, gain, start }

async function ask(path, body, raw) {
    const answer = await fetch(path, body === undefined ? {} : { method: "POST", ...(raw ? { body } : { body: JSON.stringify(body), headers: { "Content-Type": "application/json" } }) });
    if (answer.redirected || (answer.ok && !answer.headers.get("content-type")?.includes("json"))) { location.reload(); throw new Error("Signed out"); }
    const said = await answer.json();
    if (!answer.ok) throw new Error(typeof said.detail === "string" ? said.detail : "Something went wrong. Try again");
    return said;
}

// ---- Sound
function load(part) {
    if (!loaded.has(part.id)) loaded.set(part.id, { buffer: null });
    const slot = loaded.get(part.id);
    slot.asked ??= fetch(`audio/${part.id}.flac`).then(a => { if (!a.ok) throw 0; return a.arrayBuffer(); }).then(b => audio.decodeAudioData(b))
        .then(b => { slot.buffer = b; schedule(); }).catch(() => { slot.asked = undefined; });
    return slot.buffer;
}
const time = () => audio.currentTime;
const curve = (from, to, even) => Float32Array.from({ length: 33 }, (_, i) => { const t = i / 32, up = to > from; return even ? from + (to - from) * t : (up ? to * Math.sin(t * Math.PI / 2) : from * Math.cos(t * Math.PI / 2)); });

/** Gives a part to the speakers so that its first own second falls at `start`. */
function begin(part, start, from = 0) {
    const buffer = loaded.get(part.id).buffer, source = audio.createBufferSource(), gain = audio.createGain();
    source.buffer = buffer;
    source.connect(gain).connect(master);
    const before = [...queued.values()].at(-1), t = time() + 0.05, lap = Math.min(LAP, part.pre);
    let on = start - lap, late = false;
    if (from || !before) { on = Math.max(t, start); gain.gain.setValueAtTime(part.gain, on); source.start(on, part.pre + from); start = on - from; }
    else {
        if (on < t) { late = true; on = t; joinedLate++; }
        const fade = late || !lap ? LAP : lap, inAt = part.pre + (on - start);
        source.start(on, Math.max(0, inAt));
        if (lap || late) gain.gain.setValueCurveAtTime(curve(0, part.gain, part.seamless && !late), on, fade);
        else gain.gain.setValueAtTime(part.gain, on);
        before.gain.gain.cancelScheduledValues(on);
        before.gain.gain.setValueCurveAtTime(curve(before.part.gain, 0, part.seamless && !late), on, fade);
        before.source.stop(on + fade + 0.05);
    }
    queued.set(part.id, { part, source, gain, start });
}
/** Takes back a part that isn't playing yet, and lets the one before it play on. */
function takeBack(id) {
    const gone = queued.get(id);
    gone.source.stop();
    gone.gain.disconnect();
    queued.delete(id);
    const last = [...queued.values()].at(-1);
    if (!last) return;
    // Its fade and its stop are booked, so put a fresh copy in its place
    const { part, start } = last, t = time() + 0.03;
    last.gain.gain.cancelScheduledValues(0);
    last.source.stop(t);
    const source = audio.createBufferSource(), gain = audio.createGain();
    source.buffer = loaded.get(part.id).buffer;
    source.connect(gain).connect(master);
    gain.gain.setValueAtTime(part.gain, t);
    source.start(t, Math.max(0, part.pre + t - start));
    queued.set(part.id, { part, source, gain, start });
}
const heard = () => current ? time() - queued.get(current).start : 0;

function schedule() {
    if (!audio || !state || !wanted) return;
    const parts = state.parts;
    if (!current) {
        const back = parts.findIndex(p => p.id === state.now.id), first = back >= 0 ? parts[back] : parts.find(p => !p.heard);
        if (!first || !load(first)) return;
        const from = back >= 0 && state.now.pos < first.end - 0.5 ? state.now.pos : 0;
        begin(first, time() + 0.05, from);
        current = first.id;
    }
    // What the server took out of the plan
    const spot = parts.findIndex(p => p.id === current), coming = parts.slice(spot + 1, spot + 3).map(p => p.id);
    for (const id of [...queued.keys()].reverse()) {
        if (id === current || (spot >= 0 ? coming.includes(id) : parts.some(p => p.id === id))) continue;
        const q = queued.get(id);
        if (q.start - LAP > time() + 0.02) takeBack(id);
    }
    // Move on to the part that has started
    for (const [id, q] of queued) if (id !== current && time() >= q.start && q.start >= queued.get(current).start) current = id;
    let i = parts.findIndex(p => p.id === current);
    if (i < 0) return;
    for (const [id, q] of [...queued]) if (id !== current && q.start < queued.get(current).start && time() > queued.get(current).start + 2) queued.delete(id);
    for (let step = 0; step < 2 && i < parts.length - 1; step++, i++) {
        const part = parts[i], next = parts[i + 1], q = queued.get(part.id);
        if (!q) break;
        q.part = { ...q.part, end: part.end };
        const ready = load(next);
        if (parts[i + 2]) load(parts[i + 2]);
        if (queued.has(next.id)) continue;
        let start = q.start + part.end;
        if (!ready || start - time() > 25) break;
        if (time() > q.start + q.source.buffer.duration - part.pre) { queued.clear(); current = null; begin(next, time() + 0.05, 0.001); current = next.id; break; }   // It ran dry: carry on from here
        begin(next, start);
    }
    for (const id of loaded.keys()) if (!parts.some(p => p.id === id)) loaded.delete(id);
    const at = parts.findIndex(p => p.id === current);
    parts.forEach((p, n) => { if (loaded.has(p.id) && (n < at - 1 || n > at + 3)) loaded.delete(p.id); });
}

/** Goes to any moment of any part: ahead to what is ready, or back to what was saved. */
let going = 0;
async function jump(id, at = 0) {
    const mine = ++going;
    if (!wanted) await press();
    const part = state.parts.find(p => p.id === id);
    if (!part) return;
    const slot = loaded.get(id) ?? (load(part), loaded.get(id));
    if (!slot.buffer) { $("play").dataset.state = "wait"; await slot.asked; }
    if (mine !== going || !slot.buffer) return;
    loaded.set(id, slot);
    const t = time();
    for (const q of queued.values()) { q.gain.gain.cancelScheduledValues(0); q.gain.gain.setTargetAtTime(0, t, 0.04); q.source.stop(t + 0.3); }
    queued.clear();
    current = null;
    begin(part, t + 0.06, Math.max(0, Math.min(at, part.end - 0.5)));
    current = id;
    schedule();
    show();
    void beat();
}
/** The start of the next piece that sounds different, or else the next part. */
function skip() {
    const parts = state.parts, i = parts.findIndex(p => p.id === current), next = parts.slice(i + 1).find(p => p.says !== parts[i]?.says) ?? parts[i + 1];
    if (next) void jump(next.id); else notice("The next part is still being made. Try again in a few seconds");
}
$("skip").onclick = skip;
/** The moment `by` seconds away from a moment, within what there is. */
function away({ id, at }, by) {
    const parts = state.parts;
    let i = Math.max(0, parts.findIndex(p => p.id === id)), pos = at + by;
    while (pos < 0 && i > 0) pos += parts[--i].end;
    while (i < parts.length - 1 && pos >= parts[i].end) pos -= parts[i++].end;
    return { i, id: parts[i]?.id, at: Math.max(0, Math.min(pos, (parts[i]?.end ?? 1) - 0.5)) };
}
// Dragging the tape under the needle: the music plays on until you let go. A click goes to that spot
let held = null;
const tape = $("tape");
tape.onpointerdown = event => {
    if (event.button || !state?.parts.length) return;
    const id = current ?? state.now.id ?? state.parts.find(p => !p.heard)?.id ?? state.parts.at(-1).id;
    held = { from: { id, at: current ? heard() : state.now.id === id ? state.now.pos : 0 }, x: event.clientX, spot: null };
    tape.setPointerCapture(event.pointerId);
};
tape.onpointermove = event => {
    if (!held) return;
    const by = (held.x - event.clientX) / (lanes[0]?.scale ?? 9);
    if (!held.spot && Math.abs(held.x - event.clientX) < 6) return;
    held.spot = away(held.from, by);
    tape.classList.add("held");
    const s = Math.round(by);
    $("hint").hidden = false;
    $("hint").textContent = s === 0 ? "Now" : `${Math.floor(Math.abs(s) / 60)}:${String(Math.abs(s) % 60).padStart(2, "0")} ${s > 0 ? "ahead" : "back"}`;
};
const drop = () => { held = null; $("hint").hidden = true; tape.classList.remove("held"); };
tape.onpointerup = event => {
    if (!held) return;
    const x = event.offsetX, to = held.spot ?? (() => { const l = lanes.find(l => x >= l.x && x < l.x + l.long); return l && { id: l.id, at: (x - l.x) / l.scale }; })();
    drop();
    if (to) void jump(to.id, to.at);
};
tape.onpointercancel = drop;

async function press() {
    if (!audio) {
        audio = new AudioContext({ sampleRate: 48000, latencyHint: "playback" });
        const soften = audio.createDynamicsCompressor();
        Object.assign(soften.threshold, { value: -3 }); soften.ratio.value = 12; soften.attack.value = 0.003; soften.release.value = 0.15;
        master = audio.createGain();
        master.gain.value = (+$("vol").value) ** 1.6;
        master.connect(soften).connect(audio.destination);
    }
    wanted = !wanted;
    if (wanted) { taking = true; await audio.resume(); } else await audio.suspend();
    navigator.mediaSession && (navigator.mediaSession.playbackState = wanted ? "playing" : "paused");
    show();
    void beat();
}
$("play").onclick = press;
$("vol").value = localStorage.radioVolume ?? 0.8;
$("vol").oninput = event => { localStorage.radioVolume = event.target.value; master?.gain.cancelScheduledValues(0); if (master) master.gain.value = event.target.value ** 1.6; };
if (navigator.mediaSession) for (const what of ["play", "pause"]) navigator.mediaSession.setActionHandler(what, press);
if (navigator.mediaSession) navigator.mediaSession.setActionHandler("nexttrack", () => skip());

// ---- Talking to the server
let busy = false;
async function beat() {
    if (busy) return;
    busy = true;
    try {
        const said = await ask("api/listen", { client, playing: wanted && !!current, id: current, pos: current ? Math.max(0, heard()) : 0, take: taking });
        if (wanted && !taking && said.now.client !== client) { wanted = false; await audio.suspend(); notice("The radio is playing on another device. Press Play to listen here."); }
        taking = false;
        take(said);
    } catch (error) { if (error.message !== "Signed out") $("status").textContent = "Can't reach the radio. Trying again"; }
    busy = false;
}
setInterval(beat, 1000);
setInterval(schedule, 200);
void beat();

const pictures = new Map();      // The shape of the sound of each part, fetched once
let fetching = false;
async function picture() {
    const missing = state.parts.filter(p => !pictures.has(p.id)).map(p => p.id).slice(-150);
    if (!missing.length || fetching) return;
    fetching = true;
    try { for (const [id, peaks] of Object.entries(await ask(`api/peaks?ids=${missing.join()}`))) pictures.set(id, peaks); drawn = ""; for (const p of state.parts) p.peaks = pictures.get(p.id) ?? []; fill(); } catch {}
    fetching = false;
}
function take(said) {
    state = said;
    for (const p of state.parts) p.peaks = pictures.get(p.id) ?? [];
    for (const id of pictures.keys()) if (!state.parts.some(p => p.id === id)) pictures.delete(id);
    void picture();
    schedule();
    show();
    fill();
}
let quiet = 0;
function notice(text) { $("notice").textContent = text; $("notice").hidden = !text; clearTimeout(quiet); if (text) quiet = setTimeout(() => { $("notice").hidden = true; }, 9000); }
async function change(path, body, raw) { const said = await ask(path, body, raw); take(said); return said; }

// ---- What it shows
const HUES = ["#ffa666", "#8ccbff", "#ff9fcb", "#c3dc68", "#c0adff", "#62d6bf"], INK = "#241b3d";
const hue = part => HUES[part.version % HUES.length];
const span = s => s >= 3600 ? `${+(s / 3600).toFixed(1)} hour${s === 3600 ? "" : "s"}` : s >= 60 ? `${s < 600 ? +(s / 60).toFixed(1) : Math.round(s / 60)} min` : `${Math.round(s)} s`;
function show() {
    if (!state) return;
    const { status, parts } = state, i = parts.findIndex(p => p.id === current);
    $("play").dataset.state = !wanted ? "off" : current ? "on" : "wait";
    $("play").ariaLabel = wanted ? "Pause" : "Play";
    const shown = parts[i] ?? parts.find(p => p.id === state.now.id);
    document.documentElement.style.setProperty("--now", hue(shown ?? state));
    document.querySelector("[name=theme-color]").content = hue(shown ?? state);
    $("keepnow").hidden = $("skip").hidden = i < 0;
    if (i >= 0) { $("keepnow").ariaPressed = parts[i].kept; $("keepnow").textContent = parts[i].kept ? "Kept" : "Keep this part"; }
    const next = i >= 0 ? parts[i + 1] : null;
    const turning = i >= 0 && parts[i].version !== state.version && (!next || next.version === state.version);
    $("says").textContent = i >= 0 ? (turning ? (next ? `Changing to: ${next.says}` : "Making your change") : parts[i].says) : wanted ? "Making the first part. The first time takes about 20 seconds" : state.direction.text;
    $("status").textContent = status.engine === "starting" ? "Warming up the music model" : `${status.ahead >= 60 ? Math.round(status.ahead / 60) + " min" : status.ahead + " s"} ready ahead${status.making ? ", making more" : ""}`;
    if (status.error) notice(status.error);
}
const canvas = $("tape"), pen = canvas.getContext("2d");
let beatNow = 0, lanes = [];       // lanes: where each part is on the tape now
function draw() {
    requestAnimationFrame(draw);
    const wide = canvas.clientWidth, high = canvas.clientHeight, ratio = devicePixelRatio;
    if (canvas.width !== Math.round(wide * ratio) || canvas.height !== Math.round(high * ratio)) { canvas.width = Math.round(wide * ratio); canvas.height = Math.round(high * ratio); }
    pen.setTransform(ratio, 0, 0, ratio, 0, 0);
    pen.clearRect(0, 0, wide, high);
    if (!state) return;
    const parts = state.parts, scale = wide < 700 ? 5 : 9, needle = $("needle").offsetLeft + 2, step = 6, middle = high / 2;
    let i = parts.findIndex(p => p.id === (current ?? state.now.id)), pos = current ? heard() : state.now.pos;
    if (i < 0) { i = parts.findIndex(p => !p.heard); pos = 0; if (i < 0) i = parts.length; }
    if (held?.spot) { i = Math.max(0, parts.findIndex(p => p.id === held.spot.id)); pos = held.spot.at; }
    const start = needle - pos * scale;
    let left = start, first = i, right = start;
    while (first > 0 && left > 0) left -= parts[--first].end * scale;
    // Music that is still to be made is a row of dots
    const dots = parts.slice(i).reduce((s, p) => s + p.end * scale, start);
    pen.fillStyle = INK;
    pen.globalAlpha = 0.35;
    for (let x = Math.max(dots, 0) + 12; x < wide; x += 18) { pen.beginPath(); pen.arc(x, middle, 2.5, 0, 7); pen.fill(); }
    pen.globalAlpha = 1;
    right = left;
    lanes = [];
    for (let n = first; n < parts.length && right < wide; n++) {
        const p = parts[n], x = right, long = p.end * scale, fresh = n === first || parts[n - 1].version !== p.version;
        right += long;
        lanes.push({ id: p.id, x, long, scale });
        pen.fillStyle = hue(p);
        pen.fillRect(x, 0, long + 1, high);
        pen.fillStyle = INK;
        for (let at = Math.ceil(Math.max(0, -x) / step) * step; at < long - 2 && x + at < wide; at += step) {
            const from = Math.floor(at / scale * 8), top = Math.max(...p.peaks.slice(from, from + Math.max(1, Math.round(step / scale * 8))), 0);
            const tall = Math.max(4, Math.min(1, top * p.gain * 1.35) ** 1.4 * (high - 78));
            pen.globalAlpha = x + at < needle ? 0.32 : 1;
            pen.beginPath(); pen.roundRect(x + at, middle + 14 - tall / 2, 3.5, tall, 2); pen.fill();
        }
        pen.globalAlpha = 1;
        if (fresh && x + long > 0) {
            let end = x + long;
            for (let m = n + 1; m < parts.length && parts[m].version === p.version; m++) end += parts[m].end * scale;
            const room = end - Math.max(x, 0) - 28;
            const playing = x <= needle && end > needle;    // Its name is already below, in big letters
            if (room > 60 && !playing) { pen.font = "650 15px Bricolage, sans-serif"; pen.save(); pen.beginPath(); pen.rect(Math.max(x, 0) + 14, 0, room, 40); pen.clip(); pen.fillText(p.says, Math.max(x, 0) + 14, 26); pen.restore(); }
        }
    }
    const loud = wanted && current && !held?.spot && parts[i] ? Math.min(1, (parts[i].peaks[Math.floor(pos * 8)] ?? 0) * parts[i].gain * 1.3) : 0;
    beatNow += (loud - beatNow) * 0.18;
    $("play").style.setProperty("--beat", beatNow.toFixed(2));
}
document.fonts?.load("650 15px Bricolage");
draw();

// ---- Steering
const editing = new Set();
const loop = picker({
    typed: () => { editing.add("chords"); $("chordwrong").textContent = ""; },
    tempo: () => state?.direction.bpm ?? 90,
    duck: seconds => {      // The radio steps back while you try chords
        if (!master || !wanted) return;
        const full = (+$("vol").value) ** 1.6, t = audio.currentTime;
        master.gain.cancelScheduledValues(t);
        master.gain.setTargetAtTime(full * 0.12, t, 0.05);
        master.gain.setTargetAtTime(full, t + seconds, 0.3);
    },
});
let drawn = "", lastDirection = "";
function fill() {
    const { direction: d, settings: s, status, parts } = state;
    const now = JSON.stringify([d, s]);
    if (now !== lastDirection) {
        lastDirection = now;
        if (!editing.has("text")) $("text").value = d.text;
        if (!editing.has("chords")) $("chords").value = d.chords;
        if (!editing.has("chords")) loop.read(d.key);
        $("text").classList.toggle("grid", gridded($("text").value));
        mix(d, state.sheet);
        if ($("language").options.length === 0) for (const [code, name] of Object.entries(state.languages ?? {})) $("language").add(new Option(name, code));
        if (!editing.has("about")) $("about").value = d.about ?? "";
        $("language").value = d.language; $("voice").value = d.voice;
        for (const one of document.getElementsByName("use")) one.checked = one.value === d.use;
        for (const dial of document.querySelectorAll("[data-dial]")) if (!editing.has(dial)) { dial.value = d[dial.dataset.dial]; tell(dial); }
        for (const set of document.querySelectorAll("[data-set]")) if (!editing.has(set)) { set.value = set.dataset.steps ? nearest(set.dataset.steps, s[set.dataset.set]) : s[set.dataset.set]; tell(set); }
        showKey(d);
        $("whole").value = Number(s.whole);
        $("partname").textContent = s.whole ? "Length of a song, about" : "Length of each part";
        $("wholehelp").textContent = s.whole ? "Every song has its own beginning and ending, then the next one starts." : "Parts blend into each other. Long parts have more shape: an intro, a build, a breakdown.";
        $("modulate").value = d.modulate ?? 0;
    }
    showWords();
    showSong();
    showSaved();
    $("disk").textContent = `Using ${(status.bytes / 1e6).toFixed(0)} MB. An hour of music takes about 450 MB, and ${(status.free / 1e9).toFixed(0)} GB is free.`;
    const past = parts.filter(p => p.heard).reverse(), key = past.map(p => p.id + p.kept + (p.end | 0)).join();
    $("empty").hidden = past.length > 0;
    $("choose").hidden = !past.length || !!range;
    showRange(past);
    if (key + !!range === drawn) return;
    drawn = key + !!range;
    $("list").replaceChildren(...past.slice(0, range ? 1e4 : 60).map(p => {
        const li = document.createElement("li"), words = document.createElement("p"), says = document.createElement("strong"), when = document.createElement("small"), get = document.createElement("a"), keep = document.createElement("button");
        const picture = document.createElementNS("http://www.w3.org/2000/svg", "svg"), line = document.createElementNS("http://www.w3.org/2000/svg", "path"), many = 24, size = Math.max(1, Math.min(p.peaks.length, p.end * 8) / many);
        picture.setAttribute("viewBox", "0 0 128 48"); picture.setAttribute("preserveAspectRatio", "none"); picture.setAttribute("aria-hidden", "true"); picture.style.background = hue(p);
        line.setAttribute("d", Array.from({ length: many }, (_, n) => { const top = Math.max(1, Math.min(1, Math.max(0, ...p.peaks.slice(Math.floor(n * size), Math.ceil((n + 1) * size))) * p.gain * 1.3) ** 1.4 * 17); return `M${6.5 + n * 5} ${24 - top}V${24 + top}`; }).join(""));
        line.setAttribute("stroke", INK); line.setAttribute("stroke-width", "2.6"); line.setAttribute("stroke-linecap", "round");
        picture.append(line);
        says.textContent = says.title = p.says;
        when.textContent = `${new Date(p.born * 1000).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", hour12: false })}, ${span(p.end)}`;
        words.append(says, when);
        get.href = `api/recording.mp3?id=${p.id}`; get.textContent = "Download"; get.setAttribute("download", "");
        keep.className = "soft"; keep.type = "button"; keep.textContent = p.kept ? "Kept" : "Keep"; keep.setAttribute("aria-pressed", p.kept);
        keep.onclick = () => change(`api/keep/${p.id}`, {}).catch(e => notice(e.message));
        const again = document.createElement("button");
        again.type = "button"; again.className = "again"; again.title = "Play this again"; again.ariaLabel = `Play again: ${p.says}`;
        again.onclick = () => jump(p.id);
        again.append(picture);
        const like = document.createElement("button");
        like.className = "soft"; like.type = "button"; like.textContent = "Like"; like.title = "Save the settings that made this";
        like.onclick = async () => { try { await change("api/favorites", { part: p.id }); notice("Saved. You find it under Saved, at the top right"); } catch (e) { notice(e.message); } };
        li.append(again, words, get, like, keep);
        li.dataset.id = p.id;
        if (range) {
            li.className = "pick"; li.tabIndex = 0; li.role = "button";
            li.onclick = () => { range = range.length === 1 ? [range[0], p.id] : [p.id]; fill(); };
            li.onkeydown = e => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); li.click(); } };
        }
        return li;
    }));
}
const barsOf = d => d.chords.split(/\s*[|\n]\s*/).filter(Boolean);
/** With a chord loop on, the key is the loop's own, and choosing another moves the loop. */
const loopKey = d => d.chords && !(d.song && d.use === "tune") ? d.loopkey || keyOf(barsOf(d)) : null;
function showKey(d) {
    const own = loopKey(d), choices = own ? state.keys : ["", ...state.keys];
    if ([...$("key").options].map(o => o.value).sort().join() !== [...choices].sort().join()) $("key").replaceChildren(...(own ? [] : [new Option("Any key", "")]), ...["major", "minor"].map(mode => {
        const group = document.createElement("optgroup");
        group.label = mode === "major" ? "Major, brighter" : "Minor, darker";
        group.append(...state.keys.filter(k => k.endsWith(mode)).map(k => new Option(k, k)));
        return group;
    }));
    $("key").value = own ?? d.key;
    $("keyhelp").textContent = own ? "The key of your chords. Choose another and the whole loop moves there, also from minor to major." : "";
}
// Choosing a stretch to download: tap its first and its last part
let range = null;
function showRange(past) {
    $("range").hidden = !range;
    if (!range) return;
    const at = range.map(id => past.findIndex(p => p.id === id)).filter(n => n >= 0), from = Math.min(...at), to = Math.max(...at), inside = at.length ? past.slice(from, to + 1) : [];
    for (const li of $("list").children) { const on = inside.some(p => p.id === li.dataset.id); li.classList.toggle("in", on); li.ariaPressed = on; }
    const long = Math.round(inside.reduce((s, p) => s + p.end, 0));
    $("rangetext").textContent = !inside.length ? "Tap the first and the last part you want" : `${Math.floor(long / 60)}:${String(long % 60).padStart(2, "0")} in ${inside.length} part${inside.length === 1 ? "" : "s"}${range.length === 1 ? ". Tap another part to take everything in between" : ""}`;
    $("getrange").hidden = !inside.length;
    if (inside.length) $("getrange").href = `api/recording.mp3?first=${inside.at(-1).id}&last=${inside[0].id}`;
}
const pastParts = () => state.parts.filter(p => p.heard);
$("choose").onclick = () => { range = []; drawn = ""; fill(); };
$("stoprange").onclick = () => { range = null; drawn = ""; fill(); };
$("everything").onclick = () => { const all = pastParts(); range = [all[0].id, all.at(-1).id]; fill(); };
$("lastten").onclick = () => { const all = pastParts(); let i = all.length - 1, s = all[i].end; while (i > 0 && s < 600) s += all[--i].end; range = [all[i].id, all.at(-1).id]; fill(); };
let shownSaved = "", editingSaved = null;
function showSaved() {
    const all = state.favorites ?? [], key = JSON.stringify([all, editingSaved]);
    if (key === shownSaved) return;
    shownSaved = key;
    $("nosaved").hidden = all.length > 0;
    $("favorites").replaceChildren(...all.map(f => {
        const both = document.createElement("span"), play = document.createElement("button"), more = document.createElement("button"), name = document.createElement("b"), about = document.createElement("small");
        both.className = f.on ? "tile on" : "tile";
        play.type = more.type = "button"; play.className = "chord"; more.className = "add";
        name.textContent = f.name; about.textContent = f.about; play.title = `Play ${f.name}`;
        play.append(name, about);
        play.onclick = () => { for (const e of ["text", "chords", "about"]) editing.delete(e); change(`api/favorites/${f.id}`, {}).then(() => { if (!wanted) void press(); }).catch(e => notice(e.message)); };
        more.textContent = "…"; more.ariaLabel = `Change ${f.name}`; more.ariaExpanded = editingSaved === f.id;
        more.onclick = () => { editingSaved = editingSaved === f.id ? null : f.id; showSaved(); };
        both.append(play, more);
        if (editingSaved === f.id) both.append(changer(f));
        return both;
    }));
    $("opensaved").textContent = all.length ? `Saved (${all.length})` : "Saved";
}
/** Renaming, replacing or deleting one of the saved settings. */
function changer(f) {
    const form = document.createElement("form"), name = document.createElement("input"), button = (text, kind, act) => { const b = document.createElement("button"); b.type = act ? "button" : "submit"; b.textContent = text; b.className = kind; if (act) b.onclick = act; return b; };
    const send = async body => { try { await change(`api/favorites/${f.id}`, body); editingSaved = null; showSaved(); } catch (e) { notice(e.message); } };
    form.className = "inline"; name.value = f.name; name.maxLength = 60; name.ariaLabel = "New name";
    const forget = button("Delete", "soft forget", () => { if (forget.textContent === "Delete") forget.textContent = "Really delete?"; else void send({ do: "delete" }); });
    form.onsubmit = event => { event.preventDefault(); void send({ do: "name", name: name.value }); };
    form.append(name, button("Rename", ""), button("Replace with the settings of now", "soft", () => send({ do: "replace" })), forget);
    return form;
}
$("save").onclick = () => { $("saveform").hidden = false; $("savename").value = (state.direction.text || state.direction.song?.name || "").split(/[,.\n]/)[0].slice(0, 60); $("savename").select(); };
$("savecancel").onclick = () => { $("saveform").hidden = true; };
$("saveform").onsubmit = async event => { event.preventDefault(); try { await change("api/favorites", { name: $("savename").value }); $("saveform").hidden = true; } catch (e) { notice(e.message); } };
function showSong() {
    const song = state.direction.song;
    $("heard").textContent = !song ? "" : state.status.hearing && !song.style ? "Listening to it, to describe its style and voice" : song.voice ? `Voice: ${song.voice}` : "";
}
for (const b of document.querySelectorAll("[data-take]")) b.onclick = () => { if (b.dataset.take === "style") editing.delete("text"); change("api/direction", { from_song: b.dataset.take }).catch(e => notice(e.message)); };
for (const [id, by] of [["half", 0.5], ["double", 2]]) $(id).onclick = () => {
    const bpm = Math.round(state.direction.bpm * by);
    if (bpm < 40 || bpm > 200) notice(`${bpm} BPM is outside what the music can do (40 to 200)`); else change("api/direction", { bpm }).catch(e => notice(e.message));
};
/** The song that is being sung, with the lines of the part that plays in bold. */
let shownWords = "";
function showWords() {
    const part = state.parts.find(p => p.id === current), song = state.lyrics, on = state.direction.sing;
    document.querySelector("[data-of=words]").hidden = !on;
    if (!on) return;
    const now = part?.song, same = song && now?.title === song.title, parts = same || !now ? song?.parts ?? [] : now.parts;
    const at = same ? [now.n, now.n + now.parts.length] : now ? [0, 99] : [-1, -1], busy = state.status.writing, key = JSON.stringify([now?.title ?? song?.title, at, parts.length, busy]);
    if (key === shownWords) return;
    shownWords = key;
    $("wordtitle").textContent = [now?.title ?? song?.title, busy || !song ? "Writing a new song. The music changes when it is ready" : ""].filter(Boolean).join(". ");
    $("lines").replaceChildren(...parts.map((p, i) => { const e = document.createElement("p"); e.textContent = p.lines.join("\n"); if (i >= at[0] && i < at[1]) e.className = "now"; return e; }));
}
const gridded = text => /^.*[A-Za-z].*?((?:[xXoOg.\-]\s*){8,})$/m.test(text);
/** Everything the music is made from now, and what gives way to what. */
function mix(d, sheet) {
    const row = name => document.querySelector(`[data-of=${name}]`), tune = d.song && d.use === "tune";
    $("mixstyle").textContent = state.sheet.style || "None. The song decides";
    if (sheet.cut) $("mixstyle").textContent += " (shortened, because long descriptions make the music noisy)";
    $("mixstyle").title = $("mixstyle").textContent;
    $("nostyle").hidden = !d.song || !state.sheet.style;
    row("beat").hidden = !sheet.tracks.length;
    row("chords").hidden = !d.chords;
    row("song").hidden = !d.song;
    $("mixchords").textContent = d.chords.replace(/\s*[|\n]\s*/g, " | ");
    $("songname").textContent = d.song?.name ?? "";
    for (const b of document.querySelectorAll("[data-take]")) {
        const what = b.dataset.take, has = d.song?.[{ tempo: "bpm", key: "key", style: "style" }[what]];
        b.hidden = !has;
        if (has && what !== "style") b.textContent = what === "tempo" ? `tempo, ${has} BPM` : `key, ${has}`;
        b.ariaPressed = what === "tempo" ? d.bpm === has : what === "key" ? d.key === has && !d.chords : !!d.styled;
    }
    $("take").hidden = !d.song?.bpm;
    for (const name of ["beat", "chords"]) { row(name).classList.toggle("unused", !!tune); row(name).querySelector(".over").textContent = tune ? "Not used while the song's tune plays" : ""; }
    $("beat").ariaLabel = `Your beat: ${sheet.tracks.map(t => t.name).join(", ")}`;
    $("beat").replaceChildren(...sheet.tracks.map(t => {
        const line = document.createElement("div"), name = document.createElement("span"), svg = document.createElementNS("http://www.w3.org/2000/svg", "svg"), many = t.steps.length;
        name.textContent = t.name;
        svg.setAttribute("viewBox", `0 0 ${many * 10} 10`); svg.setAttribute("preserveAspectRatio", "none");
        [...t.steps].forEach((step, n) => {
            const cell = document.createElementNS("http://www.w3.org/2000/svg", "rect"), hit = step !== "-";
            for (const [k, v] of Object.entries({ x: n * 10 + (n % (sheet.per / sheet.beats) ? 0.6 : 1.6), y: 0, width: n % (sheet.per / sheet.beats) ? 8.8 : 7.8, height: 10, fill: INK, opacity: hit ? (/[XO]/.test(step) ? 1 : /[gG]/.test(step) ? 0.4 : 0.7) : 0.1 })) cell.setAttribute(k, v);
            svg.append(cell);
        });
        line.append(name, svg);
        return line;
    }));
}
const nearest = (steps, value) => { const all = steps.split(",").map(Number); return all.reduce((best, s, i) => Math.abs(s - value) < Math.abs(all[best] - value) ? i : best, 0); };
const valueOf = e => e.dataset.steps ? Number(e.dataset.steps.split(",")[e.value]) : Number(e.value);
const paint = e => e.style.setProperty("--fill", `${(e.value - e.min) / (e.max - e.min) * 100}%`);
paint($("vol"));
$("vol").addEventListener("input", () => paint($("vol")));
function tell(e) {
    paint(e);
    const v = valueOf(e), out = e.parentElement.querySelector("output");
    out.textContent = e.dataset.words ? e.dataset.words.split(",")[v] : e.dataset.unit ? v + e.dataset.unit : e.dataset.set === "save" ? (v ? span(v * 60) : "Nothing") : span(v);
    e.setAttribute("aria-valuetext", out.textContent);
}
for (const e of document.querySelectorAll("[data-dial], [data-set]")) {
    e.oninput = () => { editing.add(e); tell(e); };
    e.onchange = async () => {
        try { await change(e.dataset.dial ? "api/direction" : "api/settings", { [e.dataset.dial ?? e.dataset.set]: valueOf(e) }); } catch (error) { notice(error.message); }
        editing.delete(e);
    };
}
// Tapping the tempo: it is set once you stop, so the music changes only once
let taps = [], tapped = 0;
function tapBeat(at) {
    const dial = document.querySelector("[data-dial=bpm]"), hint = $("taphint");
    if (at - taps.at(-1) > 2000) taps = [];
    taps = [...taps, at].slice(-9);
    clearTimeout(tapped);
    if (taps.length < 4) {
        hint.textContent = `${4 - taps.length} more`;
        tapped = setTimeout(() => { taps = []; hint.textContent = "Tap at least 4 times"; }, 2000);
        return;
    }
    const gaps = taps.slice(1).map((t, i) => t - taps[i]).sort((a, b) => a - b), middle = gaps[gaps.length >> 1], steady = gaps.filter(g => Math.abs(g - middle) < middle * 0.25);
    let bpm = 60000 / (steady.reduce((a, b) => a + b) / steady.length);
    while (bpm > 200) bpm /= 2;
    while (bpm < 40) bpm *= 2;
    editing.add(dial);
    dial.value = Math.round(bpm);
    tell(dial);
    hint.textContent = `${dial.value} BPM. Stop tapping to use it`;
    tapped = setTimeout(() => { taps = []; hint.textContent = `Set to ${dial.value} BPM`; void dial.onchange(); }, 1500);
}
$("tap").onpointerdown = event => { if (event.button === 0) tapBeat(event.timeStamp); };
$("tap").onclick = event => { if (event.detail === 0) tapBeat(event.timeStamp); };     // The space bar and Enter
$("whole").onchange = () => change("api/settings", { whole: $("whole").value === "1" }).catch(e => notice(e.message));
$("modulate").onchange = () => change("api/direction", { modulate: Number($("modulate").value) }).catch(e => notice(e.message));
$("key").onchange = () => {
    const d = state.direction, own = loopKey(d), to = $("key").value;
    if (own) editing.delete("chords");
    change("api/direction", own ? { chords: moveTo(barsOf(d), own, to).join(" | "), loopkey: to } : { key: to }).catch(e => { notice(e.message); showKey(state.direction); });
};
$("keepnow").onclick = () => change(`api/keep/${current}`, {}).catch(e => notice(e.message));
$("chords").addEventListener("input", () => loop.read());
const tabs = [...document.querySelectorAll("[role=tab]")];
function open(tab, focus) {
    for (const one of tabs) { const on = one === tab; one.ariaSelected = on; one.tabIndex = on ? 0 : -1; $(one.getAttribute("aria-controls")).hidden = !on; }
    if (focus) tab.focus();
}
tabs.forEach((tab, n) => {
    tab.onclick = () => open(tab);
    tab.onkeydown = event => { const by = { ArrowRight: 1, ArrowLeft: -1 }[event.key]; if (by) open(tabs[(n + by + tabs.length) % tabs.length], true); };
});
open(tabs[0]);
for (const [name, words] of [["Rainy café", "slow jazz trio, brushed drums, upright bass, soft piano, rainy evening"], ["Night drive", "synthwave, pulsing analog bass, wide pads, gated drums, night drive"], ["Tavern", "medieval folk, lute, fiddle, hand drum, lively tavern"], ["Deep focus", "ambient, slow evolving pads, soft felt piano, no drums"], ["Epic battle", "epic orchestral battle music, big drums, brass, choir"], ["Summer funk", "funk, slap bass, clean guitar, horns, tight drums, sunny"]]) {
    const idea = document.createElement("button");
    idea.type = "button"; idea.className = "soft"; idea.textContent = name;
    idea.onclick = () => { $("text").value = words; $("textform").requestSubmit(); };
    $("ideas").append(idea);
}
for (const id of ["text", "chords", "about"]) $(id).oninput = () => editing.add(id);
async function submit(form, work, wrong) {
    const button = form.querySelector("button[type=submit]");
    button.disabled = true;
    if (wrong) wrong.textContent = "";
    try { await work(); } catch (error) { wrong ? wrong.textContent = error.message : notice(error.message); }
    button.disabled = false;
}
$("textform").onsubmit = event => { event.preventDefault(); void submit(event.target, async () => { editing.delete("text"); await change("api/direction", { text: $("text").value }); }); };
$("text").onkeydown = event => { if (event.key === "Enter" && !event.shiftKey && !event.target.value.includes("\n")) { event.preventDefault(); $("textform").requestSubmit(); } };
$("chordform").onsubmit = event => { event.preventDefault(); void submit(event.target, async () => { await change("api/direction", { chords: $("chords").value }); editing.delete("chords"); }, $("chordwrong")); };
$("text").addEventListener("input", () => $("text").classList.toggle("grid", gridded($("text").value)));
$("nobeat").onclick = () => { editing.delete("text"); change("api/direction", { beat: false }).catch(e => notice(e.message)); };
$("nostyle").onclick = () => { editing.delete("text"); change("api/direction", { text: "" }).catch(e => notice(e.message)); };
const sing = more => submit($("wordform"), async () => {
    const other = $("another");
    other.disabled = true;
    try { await change("api/direction", { sing: true, again: true, ...more }); editing.delete("about"); } finally { other.disabled = false; }
}, $("wordwrong"));
$("wordform").onsubmit = event => { event.preventDefault(); void sing({ about: $("about").value, language: $("language").value, voice: $("voice").value }); };
$("another").onclick = () => sing({});
$("voice").onchange = () => { if (state.direction.sing) change("api/direction", { voice: $("voice").value }).catch(e => notice(e.message)); };
$("nowords").onclick = () => change("api/direction", { sing: false }).catch(e => notice(e.message));
$("nochords").onclick = () => { editing.delete("chords"); $("chordwrong").textContent = ""; change("api/direction", { chords: "" }).catch(e => notice(e.message)); };
$("songform").onsubmit = event => {
    event.preventDefault();
    const button = event.submitter;
    void submit(event.target, async () => { button.textContent = "Looking"; try { await change("api/song/name", { name: $("song").value }); $("song").value = ""; } finally { button.textContent = "Find it"; } }, $("songwrong"));
};
const send = file => submit($("songform"), async () => { const form = new FormData(); form.append("file", file); await change("api/song/file", form, true); }, $("songwrong"));
$("file").onchange = event => { if (event.target.files[0]) void send(event.target.files[0]); event.target.value = ""; };
$("nosong").onclick = () => change("api/direction", { song: null }).catch(e => notice(e.message));
for (const one of document.getElementsByName("use")) one.onchange = () => change("api/direction", { use: one.value }).catch(e => notice(e.message));
addEventListener("dragover", event => { event.preventDefault(); open($("tab-song")); $("songform").classList.add("over"); });
addEventListener("dragleave", event => { if (!event.relatedTarget) $("songform").classList.remove("over"); });
addEventListener("drop", event => { event.preventDefault(); $("songform").classList.remove("over"); const file = event.dataTransfer?.files[0]; if (file) void send(file); });
globalThis.radio = { queued, loaded, get audio() { return audio; }, get master() { return master; }, get state() { return state; }, get current() { return current; }, get late() { return joinedLate; }, heard };  // For the tests
