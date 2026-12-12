"""Open the workbook on each dashboard and save full + per-visualisation screenshots.

Uses PrintWindow (tools/winshot.ps1), so the capture works while other windows are in front and sends no keystrokes.
Usage: python tools/capture_dashboards.py ["Dashboard name" ...]
"""
import json
import os
import subprocess
import sys
import time
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
# CAPTURE_SCRIPT / CAPTURE_OUT / CAPTURE_DASHES switch to another workbook (e.g. the Assignment 2 EDA workbook)
SCRIPT = ROOT / "pipeline" / os.environ.get("CAPTURE_SCRIPT", "03_build_workbook.py")
OUT = ROOT / os.environ.get("CAPTURE_OUT", "figures/dashboards")
OUT.mkdir(parents=True, exist_ok=True)
DASHES = os.environ["CAPTURE_DASHES"].split("|") if os.environ.get("CAPTURE_DASHES") else ["Start Here", "1 Where & When", "2 Hazard Anatomy", "3 The Human Toll", "4 Do Declarations Follow Harm", "5 How Hazards Compound"]
TABLEAU = r"C:\Program Files\Tableau\Tableau 2026.2\bin\tableau.exe"


def winshot(path, maximise=False):
    args = ["powershell", "-File", str(ROOT / "tools" / "winshot.ps1"), "-Out", str(path)] + (["-Max"] if maximise else [])
    r = subprocess.run(args, capture_output=True, text=True)
    return r.returncode == 0 and path.exists()


def origin(img):
    a = np.asarray(img.convert("RGB")).astype(int)[:400, 200:]
    ink = (abs(a[:, :, 0] - 0x1f) < 6) & (abs(a[:, :, 1] - 0x2a) < 6) & (abs(a[:, :, 2] - 0x37) < 6)
    rows = np.where(ink.sum(axis=1) > 400)[0]          # a full-width dark header row
    if len(rows) == 0:
        return None
    y = int(rows[0])
    xs = np.where(ink[y])[0]
    return int(xs[0]) + 200, y


def kill():
    subprocess.run(["taskkill", "/IM", "tableau.exe", "/F"], capture_output=True)
    time.sleep(3)


targets = sys.argv[1:] or DASHES
layout = None
for name in targets:
    subprocess.run([sys.executable, str(SCRIPT), name, "CAPTURE_tmp"], check=True, capture_output=True)
    layout = json.loads((ROOT / "build" / "layout.json").read_text())
    kill()
    subprocess.Popen([TABLEAU, str(ROOT / "deliverables" / "CAPTURE_tmp.twbx")])
    tmp = OUT / "_tmp.png"
    prev, stable, t0, maxed = None, 0, time.time(), 0
    while time.time() - t0 < 240:
        time.sleep(6)
        ok = winshot(tmp, maximise=maxed < 2)
        maxed += ok
        if not ok:
            continue
        img = Image.open(tmp).copy()
        o = origin(img)
        if o is None or img.width < o[0] + 1600 or img.height < o[1] + 860:
            continue
        crop = np.asarray(img.crop((o[0], o[1], o[0] + 1600, o[1] + 860)).convert("L"), dtype=np.int16)
        if prev is not None and crop.shape == prev.shape and np.abs(crop - prev).mean() < 0.05:
            stable += 1
            if stable >= 2:
                break
        else:
            stable = 0
        prev = crop
    ox, oy = o
    slug = name.replace(" & ", "_").replace(" ", "_")
    dash = img.crop((ox, oy, ox + 1600, oy + 860))
    dash.save(OUT / f"{slug}.png")
    for sheet, sx, sy, sw, sh in layout.get(name, []):
        if sheet[:1] in "VERCTG" and sheet[1:2].isdigit():
            dash.crop((sx, sy, sx + sw, sy + sh)).save(OUT / f"{sheet.split()[0]}_{slug}.png")
    print(f"{name}: origin {ox},{oy}, {time.time() - t0:.0f}s", flush=True)
kill()
(OUT / "_tmp.png").unlink(missing_ok=True)
(ROOT / "deliverables" / "CAPTURE_tmp.twbx").unlink(missing_ok=True)
