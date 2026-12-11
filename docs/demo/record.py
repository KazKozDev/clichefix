"""Records the README demo GIF from a real run of the web page (docs/img/demo.gif).

    python docs/demo/record.py capture    # drives clichefix.html in Chrome, saves PNG shots to docs/demo/_shots
    python docs/demo/record.py assemble   # adds captions and writes docs/img/demo.gif

Needs: playwright (pip), Google Chrome installed, ffmpeg and gifsicle on PATH, Pillow.
Nothing is mocked: the page is the real clichefix.html, the clicks are real.
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SHOTS = ROOT / "docs" / "demo" / "_shots"
OUT = ROOT / "docs" / "img" / "demo.gif"
PAGE = ROOT / "clichefix.html"
WIDTH = 880  # final GIF width in px

# (shot name, caption, seconds on screen)
STORY = [
    ("empty", "Paste a draft, open a file or try an example", 1.8),
    ("result", "The score and every stock phrase, highlighted", 2.8),
    ("places", "Each place has a reason and a plainer wording", 3.0),
    ("menu", "Fix: safe clean-ups or a swap of stock words", 2.0),
    ("after", "Stock words swapped: the score goes from {before} to {after}", 3.0),
]


def capture() -> None:
    from playwright.sync_api import sync_playwright

    SHOTS.mkdir(parents=True, exist_ok=True)
    manifest = {}
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome")
        page = browser.new_page(viewport={"width": 1100, "height": 700}, device_scale_factor=2,
                                color_scheme="light")
        page.goto(PAGE.as_uri())
        page.wait_for_selector("#in")

        def shot(name: str) -> None:
            page.wait_for_timeout(250)
            page.screenshot(path=str(SHOTS / f"{name}.png"))

        shot("empty")
        page.click("#example")
        page.wait_for_selector("#result:not([hidden])")
        manifest["score_before"] = page.inner_text("#num")
        shot("result")
        page.evaluate("document.querySelector('#hith').scrollIntoView({block: 'start'})")
        shot("places")
        page.evaluate("window.scrollTo(0, 0)")
        page.click("#fixmenu summary")
        shot("menu")
        page.click("#fixw")
        page.wait_for_timeout(300)
        manifest["score_after"] = page.inner_text("#num")
        page.evaluate("window.scrollTo(0, 0)")
        shot("after")
        browser.close()
    (SHOTS / "manifest.json").write_text(json.dumps(manifest, indent=1))
    print(manifest)


def assemble() -> None:
    from PIL import Image, ImageDraw, ImageFont

    font = ImageFont.truetype("/System/Library/Fonts/Helvetica.ttc", 26, index=1)
    manifest = json.loads((SHOTS / "manifest.json").read_text())
    frames = []
    for name, caption, secs in STORY:
        caption = caption.format(before=manifest["score_before"], after=manifest["score_after"])
        img = Image.open(SHOTS / f"{name}.png").convert("RGB")
        img = img.resize((WIDTH, round(img.height * WIDTH / img.width)), Image.LANCZOS)
        band = 64  # caption strip under the page, so it never covers anything
        out = Image.new("RGB", (img.width, img.height + band), (20, 24, 31))
        out.paste(img, (0, 0))
        ImageDraw.Draw(out).text((img.width / 2, img.height + band / 2), caption, font=font,
                                 fill=(255, 250, 235), anchor="mm")
        path = SHOTS / f"cap_{name}.png"
        out.save(path)
        frames.append((path, secs))
    lst = SHOTS / "frames.txt"
    lst.write_text("".join(f"file '{p}'\nduration {s}\n" for p, s in frames) + f"file '{frames[-1][0]}'\n")
    pal, raw = SHOTS / "palette.png", SHOTS / "raw.gif"
    base = ["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", str(lst)]
    subprocess.run(base + ["-vf", "fps=10,palettegen=stats_mode=diff", str(pal)], check=True)
    subprocess.run(base + ["-i", str(pal), "-lavfi", "fps=10[x];[x][1:v]paletteuse=dither=none:diff_mode=rectangle",
                           str(raw)], check=True)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(["gifsicle", "-O3", "--lossy=65", str(raw), "-o", str(OUT)], check=True)
    print(OUT, round(OUT.stat().st_size / 1e6, 2), "MB")


if __name__ == "__main__":
    {"capture": capture, "assemble": assemble}[sys.argv[1]]()
