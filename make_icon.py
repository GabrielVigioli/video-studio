"""Draws the Video Studio icon (ui/icon.png + ui/icon.ico + ui/icon.icns for the Mac app): an orange tile with a play mark (the same at every size, as the taskbar shows it)."""
from PIL import Image, ImageDraw

def tile(n):
    s = 4 * n  # supersample, then shrink
    im = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    top, bot = (245, 154, 82), (226, 112, 38)
    for y in range(s):  # vertical gradient
        t = y / (s - 1)
        d.line([(0, y), (s, y)], fill=tuple(round(a + (b - a) * t) for a, b in zip(top, bot)))
    mask = Image.new("L", (s, s), 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, s - 1, s - 1], radius=s * 0.22, fill=255)
    im.putalpha(mask)
    ink = (27, 16, 6, 255)
    cx, cy = s / 2, s / 2
    r = s * 0.22  # play triangle, nudged right to look centred
    d.polygon([(cx - r * 0.8, cy - r), (cx - r * 0.8, cy + r), (cx + r * 1.05, cy)], fill=ink)
    return im.resize((n, n), Image.LANCZOS)

if __name__ == "__main__":
    big = tile(256)
    big.save("ui/icon.png")
    sizes = [16, 20, 24, 32, 40, 48, 64, 128, 256]
    imgs = [tile(n) for n in sizes]
    imgs[-1].save("ui/icon.ico", sizes=[(n, n) for n in sizes], append_images=imgs[:-1])
    tile(1024).save("ui/icon.icns")  # Pillow writes the sizes macOS wants (16 to 1024)
    print("ICON_OK")
