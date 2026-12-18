from pathlib import Path

try:
    from PIL import Image
except ImportError:
    Image = None

BASE_DIR = Path(__file__).resolve().parent.parent


def ensure_transparent_icons(assets_dir: str = None, force: bool = False):
    """Membersihkan latar putih ikon logo dan menghasilkan .png/.ico bila belum up-to-date."""
    if Image is None:
        return

    assets = Path(assets_dir) if assets_dir else (BASE_DIR / "assets")
    if not assets.exists():
        return

    src = assets / "Logo-kangtoa-transparan.png"
    if not src.exists():
        src = assets / "logo-kangtoa.png"
    if not src.exists():
        return

    out_png = assets / "logo-kangtoa.png"
    out_ico = assets / "logo-kangtoa.ico"

    # Lewati proses ulang piksel tiap startup jika ikon sudah ada dan lebih baru dari sumbernya
    if not force and out_png.exists() and out_ico.exists():
        try:
            src_mtime = src.stat().st_mtime
            if out_png.stat().st_mtime >= src_mtime and out_ico.stat().st_mtime >= src_mtime:
                return
        except OSError:
            pass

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

    square.resize((512, 512), Image.Resampling.LANCZOS).save(out_png, format="PNG")
    square.save(
        out_ico,
        format="ICO",
        sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)],
    )
