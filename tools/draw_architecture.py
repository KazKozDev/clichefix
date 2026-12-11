"""Draws docs/img/architecture.jpg (the picture in docs/architecture.md). Needs Pillow; macOS fonts.

    python tools/draw_architecture.py
"""

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

OUT = Path(__file__).resolve().parents[1] / "docs" / "img" / "architecture.jpg"
FONT = "/System/Library/Fonts/Helvetica.ttc"
S = 2  # draw at 2x, save at 2x for sharp text
W, H = 1700, 1140

INK, MUTED, LINE = "#111827", "#6b7280", "#9ca3af"
DARK, GREEN, YELLOW, GREY = "#1f2937", "#0b7a3b", "#fff7d6", "#f3f4f6"


def f(size, bold=False):
    return ImageFont.truetype(FONT, size * S, index=1 if bold else 0)


img = Image.new("RGB", (W * S, H * S), "white")
d = ImageDraw.Draw(img)


def box(x, y, w, h, fill, outline=None, r=18):
    d.rounded_rectangle([x * S, y * S, (x + w) * S, (y + h) * S], radius=r * S, fill=fill,
                        outline=outline, width=2 * S if outline else 0)


def text(x, y, t, size=18, bold=False, fill=INK, anchor="lm"):
    d.text((x * S, y * S), t, font=f(size, bold), fill=fill, anchor=anchor)


def arrow(x1, y1, x2, y2, color=LINE):
    d.line([x1 * S, y1 * S, x2 * S, y2 * S], fill=color, width=3 * S)
    # head
    import math
    a = math.atan2(y2 - y1, x2 - x1)
    for da in (2.6, -2.6):
        d.line([x2 * S, y2 * S, (x2 + 14 * math.cos(a + da)) * S, (y2 + 14 * math.sin(a + da)) * S],
               fill=color, width=3 * S)


def step(x, y, w, h, num, title, lines, fill=GREY, outline=None):
    box(x, y, w, h, fill, outline)
    d.ellipse([(x + 16) * S, (y + 16) * S, (x + 48) * S, (y + 48) * S], fill=DARK)
    text(x + 32, y + 32, str(num), 18, True, "white", "mm")
    text(x + 62, y + 32, title, 21, True)
    for i, ln in enumerate(lines):
        text(x + 20, y + 76 + i * 28, ln, 17, False, MUTED if i else INK)


# title
text(40, 40, "How clichefix turns a text into a score", 30, True)
text(40, 78, "Everything runs on your machine. Command line, Python, agents, CI and the web page all use these same steps.", 16, False, MUTED)

# row 1: input -> prepare -> two checks -> add up
Y = 150
box(40, Y + 80, 200, 150, YELLOW, "#e5c100")
text(140, Y + 130, "Your text", 22, True, INK, "mm")
text(140, Y + 165, "a draft, a README,", 16, False, MUTED, "mm")
text(140, Y + 188, "a commit message", 16, False, MUTED, "mm")
arrow(240, Y + 155, 290, Y + 155)
step(290, Y + 80, 330, 150, 1, "Prepare", ["Code, block quotes and", "links are hidden, so they", "are never flagged"])

# fork
arrow(620, Y + 155, 670, Y + 155)
d.line([670 * S, (Y + 70) * S, 670 * S, (Y + 330) * S], fill=LINE, width=3 * S)
arrow(670, Y + 70, 720, Y + 70)
arrow(670, Y + 330, 720, Y + 330)

step(720, Y - 20, 470, 180, "2a", "Match the dictionary", ["292 markers: words (with their forms),", "phrases and patterns. Each has a reason,", "a plainer wording, a weight and a grade"], "#eef6ff")
step(720, Y + 240, 470, 180, "2b", "Look at the whole text", ["Eight detectors see what no single word", "shows: sentence rhythm, structure, repeats,", "vague wording, signs of a human writer"], "#eef6ff")

# join
d.line([1190 * S, (Y + 70) * S, 1240 * S, (Y + 70) * S], fill=LINE, width=3 * S)
d.line([1190 * S, (Y + 330) * S, 1240 * S, (Y + 330) * S], fill=LINE, width=3 * S)
d.line([1240 * S, (Y + 70) * S, 1240 * S, (Y + 330) * S], fill=LINE, width=3 * S)
arrow(1240, Y + 200, 1290, Y + 200)
step(1290, Y + 110, 370, 180, 3, "Add it up", ["Weights are added per category,", "repeats cost a little more, then", "one formula gives a score 0 to 100"], GREY, GREEN)

arrow(1475, Y + 290, 1475, Y + 340)
box(1290, Y + 340, 370, 110, GREEN)
text(1475, Y + 375, "Report", 22, True, "white", "mm")
text(1475, Y + 407, "score, label, every flagged place", 15, False, "#d1fae5", "mm")
text(1475, Y + 428, "with its reason and a replacement", 15, False, "#d1fae5", "mm")

# outputs
OY = 650
text(40, OY, "What you can do with the report", 22, True)
outs = [("Read it in the terminal", "places, reasons and score"), ("Open an HTML report", "your text with highlights"),
        ("Get JSON", "for scripts and CI"), ("Apply safe fixes", "invisible characters, tracking tags"),
        ("Make a \"do not use\" list", "to paste into your next prompt")]
ow = 300
for i, (a, b) in enumerate(outs):
    x = 40 + i * (ow + 20)
    box(x, OY + 70, ow, 100, "white", LINE)
    text(x + 20, OY + 105, a, 19, True)
    text(x + 20, OY + 138, b, 15, False, MUTED)
d.line([1475 * S, (Y + 450) * S, 1475 * S, (OY + 35) * S], fill=LINE, width=3 * S)
d.line([190 * S, (OY + 35) * S, 1475 * S, (OY + 35) * S], fill=LINE, width=3 * S)
for i in range(5):
    x = 40 + i * (ow + 20) + ow / 2
    arrow(x, OY + 35, x, OY + 68)

# ways in
WY = 900
text(40, WY, "Ways to run it (all use the same engine)", 22, True)
ways = [("Command line", "clichefix check"), ("Python", "analyze(text)"), ("Coding agents", "MCP server, plugin, rule"),
        ("CI", "GitHub Action, pre-commit"), ("Web page", "one HTML file, own copy in JS")]
for i, (a, b) in enumerate(ways):
    x = 40 + i * (ow + 20)
    box(x, WY + 30, ow, 90, GREY)
    text(x + 20, WY + 62, a, 19, True)
    text(x + 20, WY + 94, b, 15, False, MUTED)
text(40, WY + 165, "Settings change which markers count and how much: text type (mode), model era, your own dictionary, words you allow or switch off.", 16, False, MUTED)
text(40, WY + 195, "The web page does not call Python. A test checks that its JavaScript copy gives the same numbers as the Python engine.", 16, False, MUTED)

OUT.parent.mkdir(parents=True, exist_ok=True)
img.save(OUT, quality=92, subsampling=0)
print(OUT, img.size)
