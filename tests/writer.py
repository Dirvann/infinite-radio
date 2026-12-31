"""Does a key send the lyrics to OpenRouter, and only those? Talks to stand-ins for OpenRouter and Ollama, so it needs neither."""
import json, sys, threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import local, lyrics
SONG = {"title": "Oranges"} | {k: ["one line", "two line", "three line", "four line"] for k in ("verse1", "chorus", "verse2", "bridge")}
seen, code = [], 200
class StandIn(BaseHTTPRequestHandler):
    def do_POST(self):
        seen.append((self.path, self.headers.get("Authorization"), json.loads(self.rfile.read(int(self.headers["Content-Length"])))))
        self.send_response(code); self.end_headers()
        said = {"content": json.dumps(SONG)}
        self.wfile.write(json.dumps({"choices": [{"message": said}]} if "completions" in self.path else {"message": said}).encode())
    def log_message(self, *_): pass
server = HTTPServer(("127.0.0.1", 0), StandIn)
threading.Thread(target=server.serve_forever, daemon=True).start()
local.ROUTER = local.URL = f"http://127.0.0.1:{server.server_port}"
bad = False
def check(ok, what):
    global bad
    print("ok  " if ok else "FAIL", what); bad |= not ok
local.KEY = "test"
song = lyrics.write("jazz", "fruit", "en")
path, key, body = seen.pop()
check(song["title"] == "Oranges" and len(song["parts"]) == 6 and path == "/chat/completions" and key == "Bearer test" and body["model"] == "deepseek/deepseek-v4-flash", "with a key, DeepSeek at OpenRouter writes")
local.ask("rules", "question", {}, sound="c291bmQ=")
check(seen.pop()[0] == "/api/chat", "a song is still listened to on this computer")
code = 401
try: lyrics.write("jazz", "fruit", "en"); check(False, "a wrong key is reported")
except lyrics.LyricsError as error: check("API key" in str(error), f"a wrong key is reported: {error}")
code, local.KEY = 200, ""
seen.clear(); lyrics.write("jazz", "fruit", "en")
check(seen.pop()[:2] == ("/api/chat", None), "without a key, Ollama writes")
import os, tempfile, run
with tempfile.TemporaryDirectory() as folder:
    (Path(folder) / "x").write_text('# note\nA_TEST="one=1"\nB_TEST=file\n', "utf-8-sig")
    os.environ["B_TEST"] = ""
    run.settings(Path(folder) / "x"); run.settings(Path(folder) / "none")
check(os.environ.get("A_TEST") == "one=1" and os.environ["B_TEST"] == "", "settings come from the file, unless they were set outside it")
sys.exit(bad)
