"""Compile the owner-approved Blinkie masters into Kodi-ready textures.

Each Home category gets its own full-screen backdrop: one of the three dogs
(Blinkie, Scooter or Chilli) in a gold spotlight on the right, with a gold
category emblem below. The left of the screen is kept dark for the menu tiles.
"""
from pathlib import Path
import hashlib
import shutil

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont, ImageOps

SCREEN = (1920, 1080)
GOLD = (168, 134, 44)
GOLD_LIGHT = (212, 190, 133)
DARK = (14, 10, 6)

# Face centre and spotlight radii of each dog in Blinkie-Kodi-Approved-Master.png.
DOGS = {
    "scooter": ((345, 440), (300, 380)),
    "blinkie": ((808, 330), (330, 430)),
    "chilli": ((1228, 440), (310, 390)),
}
# category: (dog or "trio", mirror, emblem)
CATEGORIES = {
    "home": ("trio", False, "home"),
    "movies": ("blinkie", False, "movies"),
    "tv-shows": ("scooter", False, "tv-shows"),
    "sports": ("chilli", False, "sports"),
    "live-tv": ("blinkie", True, "live-tv"),
    "music": ("chilli", True, "music"),
    "add-ons": ("scooter", True, "add-ons"),
    "favourites": ("cartoon", False, "favourites"),
    "settings": ("blinkie", False, "settings"),
}
# Extra icon-only glyphs for Home tiles without their own backdrop.
EXTRA_GLYPHS = ("paw", "video-library", "music-library", "now-playing", "edit", "power")


# ---------------------------------------------------------------- emblems
def glyph(name, size=512):
    """Draw a white emblem on transparency, supersampled for clean edges."""
    s = size * 4
    m = Image.new("L", (s, s), 0)
    d = ImageDraw.Draw(m)
    u = s / 100  # work on a 100x100 grid

    def box(*v):
        return [round(n * u) for n in v]

    def cut(shape):
        hole = Image.new("L", (s, s), 0)
        shape(ImageDraw.Draw(hole))
        return ImageChops.subtract(m, hole)

    if name == "home":
        d.polygon(box(50, 10, 92, 48, 82, 48, 82, 90, 18, 90, 18, 48, 8, 48), fill=255)
        m = cut(lambda h: h.rounded_rectangle(box(40, 58, 60, 90), radius=2 * u, fill=255))
    elif name == "movies":
        d.rounded_rectangle(box(10, 40, 90, 88), radius=5 * u, fill=255)
        top = Image.new("L", (s, s), 0)
        t = ImageDraw.Draw(top)
        t.rounded_rectangle(box(10, 22, 90, 36), radius=3 * u, fill=255)
        for x in (20, 40, 60, 80):
            t.polygon(box(x, 22, x + 9, 22, x + 3, 36, x - 6, 36), fill=0)
        top = top.rotate(12, center=(10 * u, 36 * u), resample=Image.Resampling.BICUBIC)
        m = ImageChops.lighter(m, top)
        m = cut(lambda h: [h.polygon(box(x, 40, x + 9, 40, x + 3, 50, x - 6, 50), fill=255)
                           for x in (24, 44, 64, 84)])
    elif name == "tv-shows":
        d.rounded_rectangle(box(8, 26, 92, 80), radius=7 * u, fill=255)
        m = cut(lambda h: h.rounded_rectangle(box(15, 33, 85, 73), radius=4 * u, fill=255))
        d = ImageDraw.Draw(m)
        d.line(box(36, 8, 50, 24, 64, 8), fill=255, width=round(4 * u), joint="curve")
        d.rounded_rectangle(box(34, 84, 66, 90), radius=3 * u, fill=255)
        d.polygon(box(43, 52, 43, 66, 57, 59), fill=255)  # play mark
    elif name == "sports":
        foot = Image.new("L", (s, s), 0)
        f = ImageDraw.Draw(foot)
        f.ellipse(box(8, 28, 92, 72), fill=255)
        f.line(box(30, 50, 70, 50), fill=0, width=round(3 * u))
        for x in range(36, 68, 7):
            f.line(box(x, 44, x, 56), fill=0, width=round(3 * u))
        f.arc(box(18, 32, 82, 68), 200, 340, fill=0, width=round(2 * u))
        f.arc(box(18, 32, 82, 68), 20, 160, fill=0, width=round(2 * u))
        m = foot.rotate(28, resample=Image.Resampling.BICUBIC)
    elif name == "live-tv":
        d.ellipse(box(41, 41, 59, 59), fill=255)
        w = round(5 * u)
        for r in (16, 28, 40):
            d.arc(box(50 - r, 50 - r, 50 + r, 50 + r), 135, 225, fill=255, width=w)
            d.arc(box(50 - r, 50 - r, 50 + r, 50 + r), -45, 45, fill=255, width=w)
    elif name == "music":
        d.ellipse(box(10, 66, 38, 88), fill=255)
        d.ellipse(box(58, 58, 86, 80), fill=255)
        d.rectangle(box(31, 18, 38, 78), fill=255)
        d.rectangle(box(79, 10, 86, 70), fill=255)
        d.polygon(box(31, 18, 86, 10, 86, 24, 31, 32), fill=255)
    elif name == "add-ons":
        d.rounded_rectangle(box(14, 30, 72, 88), radius=5 * u, fill=255)
        d.ellipse(box(32, 14, 54, 36), fill=255)      # top knob
        d.ellipse(box(66, 48, 88, 70), fill=255)      # right knob
        m = cut(lambda h: h.ellipse(box(6, 48, 26, 70), fill=255))  # left socket
    elif name == "favourites":
        d.ellipse(box(8, 16, 54, 60), fill=255)
        d.ellipse(box(46, 16, 92, 60), fill=255)
        d.polygon(box(11, 46, 89, 46, 50, 90), fill=255)
    elif name == "settings":
        d.ellipse(box(20, 20, 80, 80), fill=255)
        tooth = Image.new("L", (s, s), 0)
        ImageDraw.Draw(tooth).rounded_rectangle(box(42, 6, 58, 30), radius=2 * u, fill=255)
        for a in range(0, 360, 45):
            m = ImageChops.lighter(m, tooth.rotate(a, resample=Image.Resampling.BICUBIC))
        m = cut(lambda h: h.ellipse(box(36, 36, 64, 64), fill=255))
    elif name == "paw":
        d.ellipse(box(26, 46, 74, 88), fill=255)
        for x, y in ((12, 30), (30, 12), (54, 12), (72, 30)):
            d.ellipse(box(x, y, x + 18, y + 24), fill=255)
    elif name == "video-library":
        d.rounded_rectangle(box(10, 20, 90, 80), radius=6 * u, fill=255)
        m = cut(lambda h: [h.rectangle(box(26, 28, 74, 72), fill=255)] +
                [h.rounded_rectangle(box(x, y, x + 8, y + 8), radius=u, fill=255)
                 for x in (14, 78) for y in (26, 39, 52, 65)])
        d = ImageDraw.Draw(m)
        d.polygon(box(42, 38, 42, 62, 62, 50), fill=255)
    elif name == "music-library":
        d.ellipse(box(8, 8, 92, 92), fill=255)
        m = cut(lambda h: [h.ellipse(box(14, 14, 86, 86), fill=255)])
        d = ImageDraw.Draw(m)
        d.ellipse(box(30, 30, 70, 70), fill=255)
        m = cut(lambda h: h.ellipse(box(45, 45, 55, 55), fill=255))
        d = ImageDraw.Draw(m)
        d.arc(box(20, 20, 80, 80), 200, 250, fill=255, width=round(3 * u))
    elif name == "now-playing":
        d.ellipse(box(8, 8, 92, 92), fill=255)
        m = cut(lambda h: h.ellipse(box(16, 16, 84, 84), fill=255))
        d = ImageDraw.Draw(m)
        d.polygon(box(40, 30, 40, 70, 72, 50), fill=255)
    elif name == "edit":
        pen = Image.new("L", (s, s), 0)
        p = ImageDraw.Draw(pen)
        p.rounded_rectangle(box(40, 4, 60, 70), radius=2 * u, fill=255)
        p.polygon(box(40, 74, 60, 74, 50, 94), fill=255)
        p.line(box(40, 18, 60, 18), fill=0, width=round(3 * u))
        m = pen.rotate(-45, resample=Image.Resampling.BICUBIC)
        d = ImageDraw.Draw(m)
        d.rounded_rectangle(box(8, 88, 60, 94), radius=2 * u, fill=255)
    elif name == "power":
        d.arc(box(14, 16, 86, 88), 300, 240, fill=255, width=round(9 * u))
        d.rounded_rectangle(box(45, 6, 55, 50), radius=5 * u, fill=255)
    else:
        raise ValueError(name)
    m = m.resize((size, size), Image.Resampling.LANCZOS)
    out = Image.new("RGBA", (size, size), (255, 255, 255, 0))
    out.putalpha(m)
    return out


def gold_emblem(name, size):
    mask = glyph(name, size).getchannel("A")
    grad = Image.linear_gradient("L").resize((size, size))
    fill = ImageOps.colorize(grad, GOLD_LIGHT, GOLD)
    emblem = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    emblem.paste(fill, (0, 0), mask)
    glow = Image.new("RGBA", (size, size), GOLD + (0,))
    glow.putalpha(mask.filter(ImageFilter.GaussianBlur(size / 18)).point(lambda v: v * 0.8))
    return emblem


# --------------------------------------------------------------- backdrops
def radial(size, centre, radii, blur):
    mask = Image.new("L", size, 0)
    cx, cy = centre
    rx, ry = radii
    ImageDraw.Draw(mask).ellipse((cx - rx, cy - ry, cx + rx, cy + ry), fill=255)
    return mask.filter(ImageFilter.GaussianBlur(blur))


def base_canvas(photo):
    """Dark warm field with a faint, blurred echo of the master artwork."""
    field = ImageOps.fit(photo, SCREEN, Image.Resampling.LANCZOS)
    field = field.filter(ImageFilter.GaussianBlur(40))
    field = Image.blend(Image.new("RGB", SCREEN, DARK), field, 0.16)
    # Keep the menu side (left) darker than the showcase side (right).
    shade = Image.linear_gradient("L").rotate(90, expand=True).resize(SCREEN)
    shade = shade.point(lambda v: int(150 * (1 - v / 255) ** 1.4))
    return Image.composite(Image.new("RGB", SCREEN, (6, 4, 2)), field, shade)


def spotlight(canvas, centre, radii):
    glow = Image.new("RGB", SCREEN, (194, 179, 149))
    mask = radial(SCREEN, centre, radii, 120).point(lambda v: int(v * 0.25))
    return Image.composite(glow, canvas, mask)


def place_dog(canvas, photo, dog, mirror, centre, height):
    (fx, fy), (rx, ry) = DOGS[dog]
    crop = photo.crop((fx - rx, fy - ry, fx + rx, fy + ry))
    mask = radial(crop.size, (rx, ry), (rx * 0.70, ry * 0.80), rx * 0.14)
    # Fade the lower edge so the dog melts into the dark field.
    fade = Image.linear_gradient("L").resize(crop.size).point(lambda v: 255 if v < 110 else max(0, int(255 * (225 - v) / 115)))
    mask = ImageChops.multiply(mask, fade)
    if mirror:
        crop, mask = ImageOps.mirror(crop), ImageOps.mirror(mask)
    scale = height / crop.height
    size = (round(crop.width * scale), height)
    crop = crop.resize(size, Image.Resampling.LANCZOS)
    mask = mask.resize(size, Image.Resampling.LANCZOS)
    x, y = centre[0] - size[0] // 2, centre[1] - round(ry * scale)
    canvas.paste(crop, (x, y), mask)
    return canvas


def place_cartoon(canvas, cartoon, centre, width):
    """The illustrated trio as a gold-framed card (dogs and sun, no lettering)."""
    art = cartoon.crop((120, 0, 1550, 700))
    art = art.resize((width, round(art.height * width / art.width)), Image.Resampling.LANCZOS)
    mask = Image.new("L", art.size, 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, art.width - 1, art.height - 1), radius=40, fill=255)
    x, y = centre[0] - art.width // 2, centre[1] - art.height // 2
    canvas.paste(art, (x, y), mask)
    ImageDraw.Draw(canvas).rounded_rectangle((x - 3, y - 3, x + art.width + 2, y + art.height + 2),
                                             radius=42, outline=GOLD, width=6)
    return canvas


def backdrop(category, photo, cartoon, font_path):
    dog, mirror, emblem = CATEGORIES[category]
    canvas = base_canvas(photo)
    showcase = (1530, 470)
    canvas = spotlight(canvas, showcase, (420, 470))
    if dog == "cartoon":
        canvas = place_cartoon(canvas, cartoon, (1530, 420), 640)
    else:
        canvas = place_dog(canvas, photo, dog, mirror, (1530, 400), 1000)
    canvas = canvas.convert("RGBA")
    # Emblem and title on a soft dark plate, bottom of the showcase.
    plate = Image.new("RGBA", SCREEN, (0, 0, 0, 0))
    ImageDraw.Draw(plate).rounded_rectangle((1280, 742, 1790, 892), radius=36,
                                            fill=(250, 248, 243, 245), outline=GOLD + (255,), width=3)
    canvas = Image.alpha_composite(canvas, plate)
    icon = gold_emblem(emblem, 116)
    canvas.alpha_composite(icon, (1318, 759))
    size = 58
    font = ImageFont.truetype(str(font_path), size)
    while font.getlength(category.replace("-", " ").upper()) > 300:
        size -= 2
        font = ImageFont.truetype(str(font_path), size)
    label = category.replace("-", " ").upper()
    ImageDraw.Draw(canvas).text((1458, 819), label, font=font, fill=(36, 33, 28, 255), anchor="lm")
    return canvas.convert("RGB")


# ---------------------------------------------------------------- UI tiles
def tile(focused):
    """9-slice tile texture: off-white paper with fine gold focus border."""
    size, r = 104, 22
    im = Image.new("RGBA", (size * 4, size * 4), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    fill = (255, 253, 247, 255) if focused else (255, 255, 255, 255)
    edge = (168, 134, 44, 255) if focused else (217, 217, 217, 255)
    d.rounded_rectangle((4, 4, size * 4 - 5, size * 4 - 5), radius=r * 4, fill=fill,
                        outline=edge, width=12 if focused else 5)
    return im.resize((size, size), Image.Resampling.LANCZOS)


def monty_dashboard_media(media: Path):
    """Self-contained dashboard textures, independent of active Kodi skin."""
    media.mkdir(parents=True, exist_ok=True)
    tile(False).save(media / "monty-card.png")
    tile(True).save(media / "monty-card-focus.png")
    # Distinct, understated icon shapes, using the existing authored glyph library.
    names = ("edit", "sports", "favourites", "live-tv", "home",
             "now-playing", "music", "add-ons", "video-library", "settings")
    for index, name in enumerate(names):
        mask = glyph(name, 80).getchannel("A")
        art = Image.new("RGBA", (80, 80), GOLD + (0,))
        art.putalpha(mask)
        art.save(media / f"monty-icon-{index}.png")


# ------------------------------------------------------------------ build
def compile_artwork(artwork: Path, media: Path, font_path: Path):
    approved = artwork / "approved"
    for row in (approved / "SHA256SUMS").read_text().splitlines():
        digest, name = row.split("  ", 1)
        if hashlib.sha256((approved / name).read_bytes()).hexdigest() != digest:
            raise ValueError(f"Approved artwork checksum mismatch: {name}")
    photo_path = approved / "Blinkie-Kodi-Approved-Master.png"
    cartoon_path = approved / "Blinkie-Kodi-Approved-Cartoon-Master.png"
    shutil.copyfile(photo_path, media / "blinkie-home.png")
    shutil.copyfile(cartoon_path, media / "blinkie-logo.png")
    shutil.copyfile(approved / "Monty-Vision-Official-Master.jpeg", media / "monty-vision-official.jpg")
    with Image.open(photo_path) as image:
        photo = image.convert("RGB")
    with Image.open(cartoon_path) as image:
        cartoon = image.convert("RGB")
    (media / "categories").mkdir(exist_ok=True)
    (media / "icons").mkdir(exist_ok=True)
    for category in CATEGORIES:
        if category == "home":
            # Home keeps the approved master, untouched apart from scaling.
            art = ImageOps.fit(photo, SCREEN, Image.Resampling.LANCZOS)
        else:
            art = backdrop(category, photo, cartoon, font_path)
        art.save(media / "categories" / f"{category}.jpg", quality=90, optimize=True)
    for name in list(CATEGORIES) + list(EXTRA_GLYPHS):
        glyph(name, 128).save(media / "icons" / f"{name}.png", optimize=True)
    tile(False).save(media / "tile.png")
    tile(True).save(media / "tile-focus.png")

