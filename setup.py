"""Gets everything the radio needs, on Linux, macOS and Windows. ./setup and setup.cmd run this. Safe to run again: it skips what is there.
--check only looks at what is missing."""
import os, platform, shutil, subprocess, sys
from pathlib import Path
SYSTEM = {"Darwin": "mac", "Windows": "windows"}.get(platform.system(), "linux")
ACE = Path(os.environ.get("ACE_STEP") or Path(__file__).resolve().parent.parent / "ACE-Step-1.5").resolve()
TESTED = "2e59c9d00d62c86ddb3d3b779203a20663f001f7"      # The version of ACE-Step the radio was tested with
GET = {"git": {"mac": "brew install git", "windows": "winget install Git.Git", "linux": "sudo apt install git"},
       "ffmpeg": {"mac": "brew install ffmpeg", "windows": "winget install Gyan.FFmpeg", "linux": "sudo apt install ffmpeg"},
       "node": {"mac": "brew install node", "windows": "winget install OpenJS.NodeJS", "linux": "sudo apt install nodejs"}}
ENV = {k: v for k, v in os.environ.items() if k != "VIRTUAL_ENV"}

def line(mark, what): print(f"  {mark:<8}{what}", flush=True)
def step(what, *command, folder=None):
    print(f"\n{what}", flush=True)
    if subprocess.run(command, cwd=folder, env=ENV).returncode: sys.exit(f"\nThat didn't work: {' '.join(map(str, command))}\nFix what it says above and run setup again. It goes on where it stopped.")

def look():
    """Shows what is there. Returns whether the radio can be installed."""
    print("Checking this computer")
    good = True
    for name in ("uv", "git", "ffmpeg"):
        there = shutil.which(name)
        line("ok" if there else "MISSING", name if there else f"{name}: {GET.get(name, {}).get(SYSTEM, 'https://docs.astral.sh/uv/')}")
        good &= bool(there)
    line(*(("ok", "node") if shutil.which("node") else ("skip", f"node is only needed to find songs by name: {GET['node'][SYSTEM]}")))
    if SYSTEM == "mac":
        apple = platform.machine() == "arm64"
        line("ok" if apple else "MISSING", "Apple Silicon" if apple else "a Mac with Apple Silicon (M1 or newer): ACE-Step doesn't support Intel Macs")
        good &= apple
    else:
        try: card = subprocess.run(["nvidia-smi", "--query-gpu=name,memory.total", "--format=csv,noheader"], capture_output=True, text=True, timeout=10).stdout.strip().splitlines()
        except (OSError, subprocess.TimeoutExpired): card = []
        line(*(("ok", card[0]) if card else ("slow", "no NVIDIA graphics card found: music will be made on the processor, much slower than it plays")))
    if not (ACE / "checkpoints" / "acestep-v15-turbo").exists():
        free = shutil.disk_usage(ACE.parent).free / 1e9
        line("ok" if free > 25 else "MISSING", f"{free:.0f} GB of disk space free" + ("" if free > 25 else ", and it needs 25"))
        good &= free > 25
    return good

good = look()
if not good: sys.exit("\nInstall what is missing, open a new terminal, and run setup again.")
if "--check" in sys.argv: sys.exit()
if not (ACE / "pyproject.toml").exists():
    step(f"Getting ACE-Step 1.5, in {ACE}", "git", "clone", "https://github.com/ACE-Step/ACE-Step-1.5.git", str(ACE))
    step("Choosing the version the radio was tested with", "git", "-c", "advice.detachedHead=false", "checkout", TESTED, folder=ACE)
step("Installing its packages (several GB the first time)", "uv", "sync", "--inexact", folder=ACE)
step("Getting the music models (10 GB the first time)", "uv", "run", "--no-sync", "acestep-download", folder=ACE)
mine = Path(__file__).resolve().parent / ".env"
if not mine.exists():
    shutil.copyfile(mine.with_name("env.example"), mine)
    mine.chmod(0o600)       # Only you can read it: it may hold a key
start = "start.cmd" if SYSTEM == "windows" else "./start"
print(f"""
Ready. Start the radio with:  {start}
Then open http://127.0.0.1:10201

For invented lyrics, choose one (see README.md):
  OpenRouter: put your key in the file .env, after OPENROUTER_API_KEY=
  Ollama:     ollama pull gemma4:e4b""")
