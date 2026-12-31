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

## System requirements

| | Needed | Good |
|---|---|---|
| **System** | Linux, Windows 10 or 11, or a Mac with Apple Silicon (M1 or newer) | Linux. It is **tested on Linux only** (Ubuntu 26.04). ACE-Step supports all three and the radio is written for them, but nobody has run it on Windows or a Mac yet: please [say how it went](https://github.com/Dirvann/infinite-radio/issues) |
| **Graphics card** | None, but then it can't keep up: on a processor the first 20 seconds of music took 90 seconds | NVIDIA with 12 GB or more. The music model uses 7 to 9 GB while it plays. With less than 9 GB free it moves parts to normal memory, which is slower. On an RTX 3090, 3 minutes of music take about 6 seconds |
| **Memory** | 16 GB. The music model takes up to 5 GB while it loads | 32 GB if Ollama writes the lyrics, because its model takes about 7 GB more |
| **Disk** | 25 GB free: 8 GB for ACE-Step's packages, 10 GB for its models, and room for music. It stops making music when less than 5 GB is free | More, if you keep a lot of music |
| **Programs** | [git](https://git-scm.com), [uv](https://docs.astral.sh/uv/) and [ffmpeg](https://ffmpeg.org). Python comes with uv | [Node.js](https://nodejs.org), to find songs by name |
| **For lyrics** | Nothing, for instrumental music or your own words | An [OpenRouter](https://openrouter.ai) key or [Ollama](https://ollama.com), to have songs invented |

The memory and card sizes under "Good" are estimates from what it uses on that one computer.

## Install and run it on your computer

### All at once

This gets the radio, ACE-Step 1.5, the music models and the programs it needs, about 18 GB. The radio goes in the folder `infinite-radio` in your user folder.

Linux and Mac (a Mac needs [Homebrew](https://brew.sh)):

```bash
curl -LsSf https://github.com/Dirvann/infinite-radio/releases/latest/download/install.sh | sh
```

Windows, in PowerShell:

```powershell
irm https://github.com/Dirvann/infinite-radio/releases/latest/download/install.ps1 | iex
```

Then go to step 3. You can read the scripts first: [install.sh](install.sh), [install.ps1](install.ps1).

### Step by step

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

Open the file `.env` in the radio's folder (setup made it), put your key in it, and start the radio again:

```
OPENROUTER_API_KEY=your-key
```

`.env` stays on your computer: git ignores it.

**Ollama**, free and entirely on your computer, but slower (10 to 45 seconds a song):

```bash
ollama pull gemma4:e4b
```

Ollama also describes how a song you add sounds, because DeepSeek can't listen. Without it, you can still add songs: tempo and key are measured without a language model.

## Settings

These go in `.env` too, except `ACE_STEP`, which you set in the terminal. Restart the radio after a change.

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

## Versions and updates

Versions are numbered like 1.2.3: the first number changes when something you rely on stops working the same way, the second when there is something new, the third for repairs. [CHANGELOG.md](CHANGELOG.md) says what changed, and every version is under [Releases](https://github.com/Dirvann/infinite-radio/releases).

To update, run the install command again. Your music, your settings and `.env` stay. For a certain version, use `RADIO_VERSION`:

```bash
curl -LsSf https://github.com/Dirvann/infinite-radio/releases/latest/download/install.sh | RADIO_VERSION=v1.0.0 sh
```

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

## Licence

Infinite radio is free to use, change and share under the [MIT licence](LICENSE). The font keeps its own licence, in [static/bricolage-OFL.txt](static/bricolage-OFL.txt), and so do the programs and models that setup downloads.
