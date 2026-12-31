"""Starts the radio with the settings from .env. ./start and start.cmd run this with ACE-Step's Python."""
import os
from pathlib import Path
HERE = Path(__file__).resolve().parent

def settings(file):
    """NAME=value lines. What is already set outside the file wins."""
    try: lines = file.read_text("utf-8-sig").splitlines()
    except FileNotFoundError: return
    for line in lines:
        name, equals, value = line.strip().removeprefix("export ").partition("=")
        if equals and not name.startswith("#"): os.environ.setdefault(name.strip(), value.strip().strip("\"'"))

if __name__ == "__main__":
    os.chdir(HERE)
    settings(HERE / ".env")
    print("Infinite radio", (HERE / "VERSION").read_text().strip(), flush=True)
    import uvicorn
    uvicorn.run("server:app", host=os.environ.get("RADIO_HOST") or "127.0.0.1", port=int(os.environ.get("RADIO_PORT") or 10201), access_log=False)
