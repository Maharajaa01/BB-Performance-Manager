"""Draw the BB Performance app icons with Pillow: a championship podium (2nd, 1st, 3rd steps,
numbered) with a gold, silver and bronze medal hanging on its ribbon above each step, on the
app's indigo-to-violet gradient.

Run from frontend/:  npm run icons   (writes public/icons/*.png)
"""

import math
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

OUT = Path(__file__).resolve().parent.parent / "public" / "icons"
FONT = Path("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf")
GRADIENT_FROM = (79, 70, 229)  # action-500 indigo, top-left
GRADIENT_TO = (147, 51, 234)  # violet, bottom-right

STEP_FRONT = (255, 255, 255)
STEP_TOP = (224, 231, 255)  # indigo-100 lip on each step
STEP_SHADE = (199, 210, 254)  # indigo-200 seam between steps
NUMBER = (79, 70, 229)

# (face, rim, shine) per medal
GOLD = ((250, 204, 21), (202, 138, 4), (254, 240, 138))
SILVER = ((226, 232, 240), (148, 163, 184), (248, 250, 252))
BRONZE = ((245, 158, 11), (194, 65, 12), (253, 230, 138))
RIBBON = ((239, 68, 68), (37, 99, 235))  # red / blue straps

# podium order left-to-right: 2nd, 1st, 3rd
PLACES = (
	{"label": "2", "height": 0.27, "medal": SILVER},
	{"label": "1", "height": 0.38, "medal": GOLD},
	{"label": "3", "height": 0.19, "medal": BRONZE},
)


def gradient(s: int) -> Image.Image:
	"""Diagonal gradient, built small and scaled up (cheap and smooth)."""
	n = 64
	small = Image.new("RGB", (n, n))
	px = small.load()
	for y in range(n):
		for x in range(n):
			t = (x + y) / (2 * (n - 1))
			px[x, y] = tuple(round(a + (b - a) * t) for a, b in zip(GRADIENT_FROM, GRADIENT_TO))
	return small.resize((s, s), Image.BICUBIC)


def medal(d: ImageDraw.ImageDraw, cx: float, cy: float, r: float, colors, ribbon_len: float):
	face, rim, shine = colors
	strap = r * 0.42
	top = cy - r - ribbon_len
	# two crossed ribbon straps forming a V into the medal
	d.polygon(
		[(cx - r * 0.95, top), (cx - r * 0.95 + strap, top), (cx + strap * 0.5, cy - r * 0.4), (cx - strap * 0.5, cy - r * 0.4)],
		fill=RIBBON[0],
	)
	d.polygon(
		[(cx + r * 0.95 - strap, top), (cx + r * 0.95, top), (cx + strap * 0.5, cy - r * 0.4), (cx - strap * 0.5, cy - r * 0.4)],
		fill=RIBBON[1],
	)
	d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=rim)
	ri = r * 0.8
	d.ellipse((cx - ri, cy - ri, cx + ri, cy + ri), fill=face)
	# star in the middle
	pts = []
	for k in range(10):
		rad = ri * (0.62 if k % 2 == 0 else 0.26)
		a = -math.pi / 2 + k * math.pi / 5
		pts.append((cx + rad * math.cos(a), cy + rad * math.sin(a)))
	d.polygon(pts, fill=rim)
	# small highlight
	hr = ri * 0.22
	hx, hy = cx - ri * 0.5, cy - ri * 0.5
	d.ellipse((hx - hr, hy - hr, hx + hr, hy + hr), fill=shine)


def draw(size: int, padding: float = 0.14, rounded: bool = True, detail: bool = True) -> Image.Image:
	scale = 4  # draw large, then downsample for smooth edges
	s = size * scale
	img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
	mask = Image.new("L", (s, s), 0)
	if rounded:
		ImageDraw.Draw(mask).rounded_rectangle((0, 0, s - 1, s - 1), radius=int(s * 0.22), fill=255)
	else:
		mask.paste(255, (0, 0, s, s))
	img.paste(gradient(s), (0, 0), mask)
	d = ImageDraw.Draw(img)

	pad = s * padding
	w = s - 2 * pad
	block = w / 3
	r = block * 0.3
	gap = block * 0.07
	ribbon_len = r * 1.0
	# vertically centre the whole composition (tallest stack = 1st place)
	stack = w * PLACES[1]["height"] + gap + 2 * r + ribbon_len
	ground = s / 2 + stack / 2

	font = None
	if detail and FONT.exists():
		font = ImageFont.truetype(str(FONT), int(block * 0.5))

	for i, place in enumerate(PLACES):
		x0 = pad + i * block
		top = ground - w * place["height"]
		d.rectangle((x0, top, x0 + block, ground), fill=STEP_FRONT)
		lip = block * 0.09
		d.rectangle((x0, top, x0 + block, top + lip), fill=STEP_TOP)
		if font:
			cy = top + lip + (ground - top - lip) / 2
			d.text((x0 + block / 2, cy), place["label"], font=font, fill=NUMBER, anchor="mm")
		medal(d, x0 + block / 2, top - gap - r, r, place["medal"], ribbon_len)

	# seams between the steps
	for i in (1, 2):
		x = pad + i * block
		seam_top = ground - w * min(PLACES[i - 1]["height"], PLACES[i]["height"])
		d.line((x, seam_top, x, ground), fill=STEP_SHADE, width=max(1, int(block * 0.03)))

	return img.resize((size, size), Image.LANCZOS)


def main():
	OUT.mkdir(parents=True, exist_ok=True)
	draw(32, padding=0.06, detail=False).save(OUT / "favicon-32.png")
	draw(192).save(OUT / "icon-192.png")
	draw(512).save(OUT / "icon-512.png")
	draw(512, padding=0.22, rounded=False).save(OUT / "maskable-512.png")
	draw(180, rounded=False).convert("RGB").save(OUT / "apple-touch-icon.png")
	print(f"icons written to {OUT}")


if __name__ == "__main__":
	main()
