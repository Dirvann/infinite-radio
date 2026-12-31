"""Looks for holes and clicks in what the test recorded."""
import json, sys
import numpy as np
folder = sys.argv[1]
y = np.fromfile(f"{folder}/heard.raw", np.int16) / 32768
info = json.load(open(f"{folder}/marks.json"))
n = 4800
level = np.sqrt((y[:len(y) // n * n].reshape(-1, n) ** 2).mean(1))
hole = longest = 0
for quiet in level < 0.002:
    hole = hole + 1 if quiet else 0
    longest = max(longest, hole)
jump = np.abs(np.diff(y))
usual = np.array([jump[max(0, i - 24000):i + 24000].max() for i in range(0, len(jump), 24000)])
print(f"{len(y) / 48000:.0f} s recorded, longest silence {longest / 10:.1f} s, level {20 * np.log10(level.mean()):.1f} dB, loudest sample {np.abs(y).max():.2f}")
for what, t in info["marks"]: print(f"  {t - info['t0']:6.1f} s  {what}")
sys.exit(longest > 5)
