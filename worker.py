"""Makes parts with ACE-Step. The server starts this when someone listens and stops it when nobody does, which frees the graphics card.
Reads one JSON job a line, answers with a line that starts with @@."""
import json, os, sys, tempfile, time
import numpy as np
import soundfile as sf
import torch

ACE = os.environ["ACE_STEP"]
sys.path.insert(0, ACE)
os.chdir(ACE)
from acestep.handler import AceStepHandler
from acestep.inference import GenerationConfig, GenerationParams, generate_music
from acestep.llm_inference import LLMHandler

RATE = 48000
SPARE = 3       # Made and thrown away: the model may fade out at the very end
say = lambda **what: print("@@" + json.dumps(what), flush=True)

cuda = torch.cuda.is_available()        # Otherwise ACE-Step chooses: Apple's graphics, or the processor
free = torch.cuda.mem_get_info()[0] / 2**30 if cuda else 0
dit, llm = AceStepHandler(), LLMHandler()
text, ok = dit.initialize_service(project_root=ACE, config_path="acestep-v15-turbo", device="cuda" if cuda else "auto", offload_to_cpu=cuda and free < 9)
if not ok:
    say(error=str(text)[:300])
    sys.exit(1)
say(ready=True, device="cuda" if cuda else "other")

def quiet_start(sound):
    """Seconds before anything can be heard."""
    level = np.abs(sound[:RATE * 8]).max(1)
    return (np.argmax(level > 0.02) if (level > 0.02).any() else len(level)) / RATE

def noisy(sound):
    """How much it is like plain noise: music is under 0.05, hiss above 0.3."""
    mono = sound.mean(1)
    block = mono[:len(mono) // 4096 * 4096].reshape(-1, 4096) * np.hanning(4096)
    power = np.abs(np.fft.rfft(block))[:, 17:512] ** 2 + 1e-12
    return float(np.median(np.exp(np.log(power).mean(1)) / power.mean(1)))

def make(job, tmp):
    pre, body, post = job["pre"], job["seconds"], 0.0 if job.get("whole") else 1.0       # A whole song keeps its own ending
    total = pre + body + post + (0 if job.get("whole") else SPARE)
    want = dict(caption=job["caption"], bpm=job["bpm"], keyscale=job["key"], duration=total)
    if job["src"]:
        src, _ = sf.read(job["src"], dtype="float32", always_2d=True)
        need = int(total * RATE)
        src = np.concatenate([src, np.zeros((max(0, need - len(src)), 2), np.float32)])[:need]
        want["src_audio"] = f"{tmp}/src.wav"
        sf.write(want["src_audio"], src, RATE)
        if job["mode"] == "continue": want |= dict(task_type="repaint", repainting_start=pre, repainting_end=total)
        else: want |= dict(task_type="cover", audio_cover_strength=job["follow"], cover_noise_strength=job["hold"])
    if job["ref"]: want["reference_audio"] = job["ref"]
    params = GenerationParams(lyrics=job.get("lyrics") or "[Instrumental]", instrumental=not job.get("lyrics"), vocal_language=job.get("language") or "unknown", thinking=False, use_cot_metas=False, use_cot_caption=False,
                              use_cot_language=False, shift=3.0, **want)
    if cuda: torch.cuda.empty_cache()
    result = generate_music(dit, llm, params, GenerationConfig(batch_size=1, use_random_seed=False, seeds=[job["seed"]]), save_dir=tmp)
    if not result.success: raise RuntimeError(result.error or "no sound came out")
    sound, _ = sf.read(result.audios[0]["path"], dtype="float32", always_2d=True)
    sound = sound[:int((pre + body + post) * RATE)]
    if len(sound) < (pre + body - 0.5) * RATE or not np.isfinite(sound).all(): raise RuntimeError("the part came out too short")
    if job["mode"] == "continue": sound[:int(pre * RATE)] = src[:int(pre * RATE)]    # The very same samples, so the join can't be heard
    if job.get("whole"):        # Leave out the silence after the ending
        loud = np.nonzero(np.abs(sound).max(1) > 0.004)[0]
        if len(loud): body = max(10.0, min(body, loud[-1] / RATE - pre + 0.8))
        sound = sound[:int((pre + body) * RATE)]
        body = len(sound) / RATE - pre
    heard = sound[int(pre * RATE):int((pre + body) * RATE)]
    rms = float(np.sqrt((heard ** 2).mean()))
    if rms < 0.003: raise RuntimeError("the part came out silent")
    sf.write(job["out"], np.clip(sound, -1, 1), RATE, subtype="PCM_16")
    step = RATE // 8
    peaks = np.abs(heard[:len(heard) // step * step]).max(1).reshape(-1, step).max(1)
    return dict(seconds=body, noise=round(noisy(heard), 3), hole=quiet_start(heard), rms=rms, peak=float(np.abs(heard).max()), peaks=[round(float(p), 2) for p in peaks], post=len(sound) / RATE - pre - body)

for line in sys.stdin:
    job, began = json.loads(line), time.time()
    try:
        for go in range(3):     # A part that opens with a hole is made again
            with tempfile.TemporaryDirectory() as tmp: got = make(job, tmp)
            hole, noise = got.pop("hole"), got["noise"]
            if hole < 0.4 and noise < 0.2: break
            job["seed"] += 1
            if noise >= 0.2: job |= {"follow": min(job["follow"], 0.4), "hold": 0.0}      # Let go of a guide that turns into noise
        say(id=job["id"], took=round(time.time() - began, 2), **got)
    except Exception as error:
        full = "out of memory" in str(error).lower()
        say(id=job["id"], error="The graphics card is full. Close other programs that use it" if full else str(error)[:300], full=full)
        if cuda: torch.cuda.empty_cache()
