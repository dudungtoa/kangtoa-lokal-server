from pathlib import Path
from PIL import Image


def ensure_transparent_icons(assets_dir: str = "assets"):
    assets = Path(assets_dir)
    if not assets.exists():
        return
    src = assets / "Logo-kangtoa-transparan.png"
    if not src.exists():
        src = assets / "logo-kangtoa.png"
    if not src.exists():
        return

    img = Image.open(src).convert("RGBA")
    pixels = img.load()
    w, h = img.size
    cx, cy = w / 2, h / 2
    for y in range(h):
        for x in range(w):
            r, g, b, a = pixels[x, y]
            dist = ((x - cx) ** 2 + (y - cy) ** 2) ** 0.5
            # Bersihkan piksel putih solid di luar lingkaran logo
            if dist > min(w, h) * 0.42 and r > 230 and g > 230 and b > 230:
                pixels[x, y] = (r, g, b, 0)

    bbox = img.getbbox()
    if bbox:
        img = img.crop(bbox)
    side = max(img.size)
    square = Image.new("RGBA", (side, side), (0, 0, 0, 0))
    square.paste(img, ((side - img.width) // 2, (side - img.height) // 2))

    square.resize((512, 512), Image.Resampling.LANCZOS).save(assets / "logo-kangtoa.png", format="PNG")
    square.save(
        assets / "logo-kangtoa.ico",
        format="ICO",
        sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)],
    )
