"""Listens to a song: its tempo and key are measured, its style and voice described."""
import base64, subprocess
import numpy as np
import soundfile as sf
import local
NAMES = ["C", "C#", "D", "Eb", "E", "F", "F#", "G", "Ab", "A", "Bb", "B"]
MAJOR = np.array([6.35, 2.23, 3.48, 2.33, 4.38, 4.09, 2.52, 5.19, 2.39, 3.66, 2.29, 2.88])      # Krumhansl: how much each note belongs
MINOR = np.array([6.33, 2.68, 3.52, 5.38, 2.60, 3.53, 2.54, 4.75, 3.98, 2.69, 3.34, 3.17])

def measure(path, most=150):
    """(BPM, key) of up to `most` seconds from the middle of a song."""
    info = sf.info(str(path))
    start = max(0, (info.duration - most) / 2)
    y, rate = sf.read(str(path), start=int(start * info.samplerate), frames=int(most * info.samplerate), dtype="float32", always_2d=True)
    y = y.mean(1)
    size, hop = 2048, 480
    frames = np.lib.stride_tricks.sliding_window_view(y, size)[::hop]
    window, freq, per = np.hanning(size).astype(np.float32), np.fft.rfftfreq(size, 1 / rate), rate / hop
    edges = np.geomspace(40, 12000, 25)
    bands = [(freq >= a) & (freq < b) for a, b in zip(edges, edges[1:])]
    bands = [b for b in bands if b.any()]
    rise, before = [], None
    for i in range(0, len(frames), 2000):
        power = np.abs(np.fft.rfft(frames[i:i + 2000] * window, axis=1))
        level = np.log1p(np.stack([power[:, b].sum(1) for b in bands], 1) * 10)
        rise.append(np.maximum(0, np.diff(level, axis=0, prepend=level[:1] if before is None else before)).sum(1))
        before = level[-1:]
    onset = np.concatenate(rise)
    onset -= np.convolve(onset, np.ones(int(per)) / int(per), "same")
    n = 2 ** int(np.ceil(np.log2(len(onset) * 2)))
    echo = np.fft.irfft(np.abs(np.fft.rfft(onset, n)) ** 2)[:int(per * 9)]
    echo /= echo[0]
    at = lambda lag: np.interp(lag, np.arange(len(echo)), echo)
    tempos = np.arange(60, 200, 0.25)
    beat = 60 * per / tempos
    points = (at(beat) + at(2 * beat) + 1.2 * at(4 * beat) + 0.8 * at(8 * beat)) * np.exp(-0.5 * (np.log2(tempos / 118) / 0.75) ** 2)
    bpm = tempos[points.argmax()]
    big = 8192
    pieces = np.lib.stride_tricks.sliding_window_view(y, big)[::big]
    power = np.abs(np.fft.rfft(pieces * np.hanning(big), axis=1))
    freq = np.fft.rfftfreq(big, 1 / rate)
    use = (freq > 65) & (freq < 2000)
    note = np.round(12 * np.log2(freq[use] / 440) + 69).astype(int) % 12
    total = np.array([np.sqrt(power[:, use][:, note == k]).sum() / max(1, (note == k).sum()) for k in range(12)])
    fits = {(k, mode): np.corrcoef(np.roll(shape, k), total)[0, 1] for k in range(12) for mode, shape in (("major", MAJOR), ("minor", MINOR))}
    k, mode = max(fits, key=fits.get)
    return int(round(bpm)), f"{NAMES[k]} {mode}"

RULES = """You listen to three short pieces of a song, from its beginning, middle and end, and describe how it sounds, for a music generator that knows no artists or titles.
voice: who sings and how: male or female, rapped, sung, shouted, whispered or mumbled, the energy, effects on the voice such as distortion, autotune or reverb. "instrumental" when nobody sings.
style: genre and subgenre, drums, bass, main instruments, production and mood, and how the parts differ, for example "soft intro, explosive chorus". 25 to 45 words, only phrases with commas between them.
Trust your ears about the voice and the instruments; use the title for the genre if you know the song. Never name an artist, song or label."""
SHAPE = {"type": "object", "properties": {"voice": {"type": "string", "maxLength": 160}, "style": {"type": "string", "maxLength": 420}}, "required": ["voice", "style"]}

def describe(path, name, bpm):
    """(style, voice) in words. Takes 10 to 40 seconds."""
    length = sf.info(str(path)).duration
    pieces = [x for at in (0.08, 0.42, 0.74) for x in ("-ss", f"{at * length:.1f}", "-t", "9", "-i", str(path))] if length > 45 else ["-t", "27", "-i", str(path)]
    join = ["-filter_complex", "[0:a][1:a][2:a]concat=n=3:v=0:a=1"] if length > 45 else []
    clip = subprocess.run(["ffmpeg", "-v", "error", *pieces, *join, "-ac", "1", "-ar", "16000", "-f", "wav", "-"], capture_output=True).stdout
    said = local.ask(RULES, f"Title: {name}. Measured tempo: {bpm} BPM.", SHAPE, 210, 0.2, base64.b64encode(clip).decode())
    return said["style"].strip(" ."), said["voice"].strip(" .")
