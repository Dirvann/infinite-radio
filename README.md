# Infinite radio

Music that never ends, made on your own computer, and steered while it plays: with words, chords, lyrics or a song.

![Steering the radio from house to a jazz trio, and then to chosen chords](docs/steering.gif)

The music comes from [ACE-Step 1.5](https://github.com/ACE-Step/ACE-Step-1.5), which runs on your graphics card. The radio keeps a few minutes ready ahead of you. When you change something, it makes new music and moves over without stopping.

**Listen to an example:** [Sun Stain On The Stairs](https://github.com/Dirvann/infinite-radio/raw/main/examples/sun-stain-on-the-stairs.mp3) (4 minutes). It was made with [these settings](examples/README.md).

## What it can do

- **Style:** type a few words, or paste a whole brief with tempo, key, chords and even a beat grid.
- **Chords:** build a loop by tapping chords that fit the key. You can hear each one before you add it.
- **Lyrics:** give a subject and it invents songs about it, or paste your own words. Nine languages.
- **A song:** add an mp3 or type a name, and use its sound or its tune.
- **Feel:** energy, mood, tempo (also by tapping), key and key changes.
- **Whole songs** of up to six minutes with a real ending, or one endless stream.
- Go back, skip ahead, keep what you like, save your settings, and download any stretch as an mp3.

| Chords | Lyrics |
|---|---|
| ![Building a loop of chords](docs/chords.png) | ![A song the radio invented](docs/lyrics.png) |

## What you need

| | |
|---|---|
| System | Linux, Windows, or a Mac with Apple Silicon (M1 or newer). **Tested on Linux only** (Ubuntu 26.04). ACE-Step supports all three, and the radio is written for them, but nobody has run it on Windows or a Mac yet: please [say how it went](https://github.com/Dirvann/infinite-radio/issues) |
| Graphics card | On Linux and Windows an NVIDIA card. The music model takes about 9 GB of its memory. With less free it moves parts of the model to normal memory, which is slower. On an RTX 3090, 3 minutes of music take about 6 seconds. A Mac uses its own graphics; without either, the processor makes the music, much slower than it plays (in a test, the first 20 seconds took 90 seconds) |
| Disk | 25 GB free: 8 GB for ACE-Step's packages, 10 GB for its models, and room for music. It stops making music when less than 5 GB is free |
| Programs | [git](https://git-scm.com), [uv](https://docs.astral.sh/uv/) and [ffmpeg](https://ffmpeg.org). [Node.js](https://nodejs.org) only to find a song by name |
| For lyrics | An [OpenRouter](https://openrouter.ai) key, **or** [Ollama](https://ollama.com) on the same computer. Not needed for instrumental music or your own lyrics |

## Install and run it on your computer

**1. Install the programs it needs.**

| Linux (Ubuntu, Debian) | Mac, with [Homebrew](https://brew.sh) | Windows |
|---|---|---|
| `sudo apt install git ffmpeg nodejs`<br>`curl -LsSf https://astral.sh/uv/install.sh \| sh` | `brew install git ffmpeg node uv` | `winget install Git.Git`<br>`winget install Gyan.FFmpeg`<br>`winget install OpenJS.NodeJS`<br>`winget install astral-sh.uv` |

Then open a new terminal, so it finds them.

**2. Get the radio and run its setup.** This checks your computer, then gets ACE-Step 1.5 and the music models into a folder next to the radio. It downloads well over 10 GB. If it stops halfway, run it again: it goes on where it was.

Linux and Mac:

```bash
git clone https://github.com/Dirvann/infinite-radio.git
cd infinite-radio
./setup
```

Windows:

```bat
git clone https://github.com/Dirvann/infinite-radio.git
cd infinite-radio
.\setup.cmd
```

![Running the setup](docs/install-1.png)

**3. Start it** with `./start` on Linux and Mac, or `.\start.cmd` on Windows.

![Starting the radio](docs/install-2.png)

**4. Open <http://127.0.0.1:10201> and press play.** The first music takes about half a minute, because the model has to load.

![The radio, playing](docs/page.png)

To stop it, press Ctrl+C in the terminal. Do you have ACE-Step already? Set `ACE_STEP` to its folder before you run setup or start.

## Lyrics: OpenRouter or Ollama

Choose one. With a key it uses OpenRouter, without one it uses Ollama.

**OpenRouter**, with DeepSeek V4 Flash. A song costs far less than a cent. The style and the subject you typed are sent to OpenRouter; music and sound never are.

```bash
OPENROUTER_API_KEY=your-key ./start
```

On Windows, in PowerShell:

```powershell
$env:OPENROUTER_API_KEY = "your-key"; .\start.cmd
```

**Ollama**, free and entirely on your computer, but slower (10 to 45 seconds a song):

```bash
ollama pull gemma4:e4b
```

Ollama also describes how a song you add sounds, because DeepSeek can't listen. Without it, you can still add songs: tempo and key are measured without a language model.

## Settings

| Variable | Normally | |
|---|---|---|
| `RADIO_HOST`, `RADIO_PORT` | `127.0.0.1`, `10201` | Address of the page |
| `ACE_STEP` | `../ACE-Step-1.5` | Folder of ACE-Step |
| `RADIO_DATA` | `data` | Music and settings |
| `RADIO_IDLE` | `600` | Seconds without a listener before the graphics card is freed |
| `OPENROUTER_API_KEY` | | Has OpenRouter write the lyrics |
| `RADIO_OPENROUTER_MODEL` | `deepseek/deepseek-v4-flash` | Another OpenRouter model |
| `RADIO_WRITER_MODEL`, `RADIO_OLLAMA` | `gemma4:e4b`, `http://127.0.0.1:11434` | Model and address of Ollama |

To keep it running on Linux, see [`infinite-radio.service`](infinite-radio.service).

**The radio has no login.** Anyone who can open the page can steer it and download what it made. Put it behind a login or a VPN before you open it to others.

## When something doesn't work

- **Something is missing:** `./setup --check` (Windows: `.\setup.cmd --check`) shows what.
- **"The graphics card is full":** close other programs that use it. The radio keeps trying.
- **The music model doesn't start:** the reason is in `data/engine.log`.
- **It stays instrumental:** the writer doesn't answer. The page says why; check your key, or that Ollama runs.

## How it works

- `server.py` plans the parts, keeps the supply filled and deletes what need not be saved. `worker.py` holds the music model, only while someone listens.
- `score.py` reads pasted text. Beat grids, chords, tempo, key and swing are played as written through a guide track (`chords.py`); the rest describes the music.
- `lyrics.py` has songs written, through `local.py`. `ear.py` measures the tempo and key of a song.
- `static/` is the page. `radio.js` joins the parts so you can't hear it, `theory.js` knows which chords fit a key.
- `tests/all.sh` runs the tests; its first lines say what it needs. `docs/film.mjs` makes the pictures on this page.

## Credits

[ACE-Step 1.5](https://github.com/ACE-Step/ACE-Step-1.5) makes the music. The letters are [Bricolage Grotesque](https://github.com/ateliertriay/bricolage) (SIL Open Font License). Finding songs by name uses [yt-dlp](https://github.com/yt-dlp/yt-dlp). Only use songs you have the rights to.
