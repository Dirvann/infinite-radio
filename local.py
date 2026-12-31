"""Asks a language model: DeepSeek at OpenRouter when OPENROUTER_API_KEY is set, otherwise the one on this computer (Ollama).
Only words go to OpenRouter. Listening to a song always happens here."""
import json, os, subprocess, urllib.error, urllib.request
KEY = os.environ.get("OPENROUTER_API_KEY", "").strip()
ROUTER = os.environ.get("RADIO_OPENROUTER", "https://openrouter.ai/api/v1")
ROUTER_MODEL = os.environ.get("RADIO_OPENROUTER_MODEL", "deepseek/deepseek-v4-flash")
URL = os.environ.get("RADIO_OLLAMA", "http://127.0.0.1:11434")
MODEL = os.environ.get("RADIO_WRITER_MODEL", "gemma4:e4b")

class LocalError(RuntimeError): pass

def room():
    """Whether the graphics card has space to spare, next to the music model."""
    try: return int(subprocess.run(["nvidia-smi", "--query-gpu=memory.free", "--format=csv,noheader,nounits"], capture_output=True, text=True, timeout=5).stdout.split()[0]) > 11000
    except (OSError, ValueError, IndexError, subprocess.TimeoutExpired): return False

def ask(rules, question, shape, words=500, wild=0.8, sound=None):
    """An answer in the given shape (a JSON schema)."""
    return ask_router(rules, question, shape, words, wild) if KEY and not sound else ask_here(rules, question, shape, words, wild, sound)

def ask_router(rules, question, shape, words, wild):
    body = {"model": ROUTER_MODEL, "max_tokens": words * 3, "temperature": wild, "reasoning": {"enabled": False}, "provider": {"require_parameters": True},
            "response_format": {"type": "json_schema", "json_schema": {"name": "answer", "strict": True, "schema": {**shape, "additionalProperties": False}}},
            "messages": [{"role": "system", "content": f"{rules}\nAnswer only with JSON in this shape: {json.dumps(shape)}"}, {"role": "user", "content": question}]}
    request = urllib.request.Request(ROUTER + "/chat/completions", json.dumps(body).encode(), {"Authorization": f"Bearer {KEY}", "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(request, timeout=60) as answer: said = json.loads(json.load(answer)["choices"][0]["message"]["content"])
        if not isinstance(said, dict): raise ValueError
        return said
    except urllib.error.HTTPError as error:
        why = {401: "doesn't accept the API key", 402: "has no credit left", 429: "is too busy"}.get(error.code, f"gave error {error.code}")
        raise LocalError(f"OpenRouter {why}") from error
    except (urllib.error.URLError, TimeoutError, OSError) as error: raise LocalError("OpenRouter doesn't answer") from error
    except (ValueError, KeyError, IndexError, TypeError) as error: raise LocalError("The writer gave no usable answer. Try again") from error

def ask_here(rules, question, shape, words, wild, sound):
    """It is only in memory while it works, and leaves the graphics card to the music."""
    options = {"num_ctx": 4096, "num_predict": words, "temperature": wild, "num_thread": min(8, os.cpu_count() or 4)} | ({} if room() else {"num_gpu": 0})
    message = {"role": "user", "content": question} | ({"images": [sound]} if sound else {})
    body = {"model": MODEL, "stream": False, "think": False, "format": shape, "keep_alive": "20s", "options": options, "messages": [{"role": "system", "content": rules}, message]}
    try:
        with urllib.request.urlopen(urllib.request.Request(URL + "/api/chat", json.dumps(body).encode()), timeout=170) as answer: return json.loads(json.load(answer)["message"]["content"])
    except (urllib.error.URLError, TimeoutError, OSError) as error:
        raise LocalError(f"{'Describing the sound of a song needs' if sound else 'Writing lyrics needs an OpenRouter key, or'} {MODEL} in Ollama, which doesn't answer") from error
    except (ValueError, KeyError) as error: raise LocalError("The writer gave no usable answer. Try again") from error
