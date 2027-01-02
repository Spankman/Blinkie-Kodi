"""Compile the owner-approved Blinkie masters into Kodi-ready textures.

Each Home category gets its own full-screen backdrop: one of the three dogs
(Blinkie, Scooter or Chilli) in a gold spotlight on the right, with a gold
category emblem below. The left of the screen is kept dark for the menu tiles.
"""
from pathlib import Path
import hashlib
import shutil
import math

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
EXTRA_GLYPHS = ("paw", "video-library", "music-library", "now-playing", "edit", "power", "paintbrush", "backup", "restore")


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
    elif name in ("backup","restore"):
        # Archive tray and directional transfer arrow.
        d.line(box(12,59,12,88,88,88,88,59),fill=255,width=round(7*u),joint="curve")
        d.line(box(50,15,50,65),fill=255,width=round(8*u))
        points=(27,43,50,68,73,43) if name=="restore" else (27,36,50,12,73,36)
        d.line(box(*points),fill=255,width=round(8*u),joint="curve")
    elif name == "paintbrush":
        # A broad bristle head, ferrule and tapered handle, tilted naturally.
        d.rounded_rectangle(box(43, 9, 57, 59), radius=6*u, fill=255)
        d.rounded_rectangle(box(29, 49, 71, 63), radius=3*u, fill=255)
        d.polygon(box(29, 65, 71, 65, 70, 86, 61, 91, 50, 88, 39, 92, 29, 86), fill=255)
        for x in (40,50,60):
            d.line(box(x, 77, x, 90), fill=0, width=round(2*u))
        m = m.rotate(-42, resample=Image.Resampling.BICUBIC)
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
    """Clean paper canvas with the photograph reserved for the right showcase."""
    return Image.new("RGB", SCREEN, (242, 242, 242))

def home_backdrop(photo, focus=False):
    canvas = base_canvas(photo)
    # Keep the approved image intact, including all three dogs; no new art.
    art = ImageOps.contain(photo, (940, 680), Image.Resampling.LANCZOS)
    x, y = 980 + (940 - art.width) // 2, (160 if focus else 220) + (680 - art.height) // 2
    mask = Image.new("L", art.size, 0)
    ImageDraw.Draw(mask).rounded_rectangle((0,0,art.width-1,art.height-1), radius=30, fill=255)
    canvas.paste(art, (x,y), mask)
    ImageDraw.Draw(canvas).rounded_rectangle((x,y,x+art.width-1,y+art.height-1),radius=30,outline=(217,217,217),width=3)
    return canvas


def spotlight(canvas, centre, radii):
    glow = Image.new("RGB", SCREEN, (194, 179, 149))
    mask = radial(SCREEN, centre, radii, 120).point(lambda v: int(v * 0.12))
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


def backdrop(category, photo, cartoon, font_path, plate_visible=True):
    dog, mirror, emblem = CATEGORIES[category]
    canvas = base_canvas(photo)
    showcase = (1530, 470)
    canvas = spotlight(canvas, showcase, (420, 470))
    if dog == "cartoon":
        canvas = place_cartoon(canvas, cartoon, (1530, 420), 640)
    else:
        canvas = place_dog(canvas, photo, dog, mirror, (1530, 400), 1000)
    if not plate_visible:
        return canvas.convert("RGB")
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
def tile(focused, outline=None):
    """9-slice tile texture: off-white paper with fine gold focus border."""
    size, r = 104, 22
    im = Image.new("RGBA", (size * 4, size * 4), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    fill = (216, 193, 133, 255) if focused else (241, 241, 241, 255)
    edge = (168, 134, 44, 255) if focused else (155, 155, 155, 255)
    d.rounded_rectangle((4, 4, size * 4 - 5, size * 4 - 5), radius=r * 4, fill=fill,
                        outline=edge, width=outline or (12 if focused else 9))
    return im.resize((size, size), Image.Resampling.LANCZOS)


def appearance_shape():
    # White-only rounded mask: Kodi tints it at runtime. 9-slice avoids stretched corners.
    im=Image.new("RGBA",(416,416))
    ImageDraw.Draw(im).rounded_rectangle((4,4,411,411),radius=88,fill=(255,255,255,255))
    return im.resize((104,104),Image.Resampling.LANCZOS)

def monty_glyph(index):
    """Ten functional line icons matching the agreed dashboard labels."""
    im=Image.new("RGBA",(320,320))
    d=ImageDraw.Draw(im)
    color=GOLD + (255,)
    def line(points, width=15):
        d.line(points, fill=color, width=width, joint="curve")
    def rect(box, radius=22):
        d.rounded_rectangle(box,radius=radius,outline=color,width=14)
    def circle(box):
        d.ellipse(box,outline=color,width=14)
    if index==0: # checklist
        for y in (73,160,247):
            line([(35,y),(56,y+21),(94,y-19)]);line([(122,y),(282,y)])
    elif index==1: # rising analysis chart
        for x,y in ((55,206),(125,168),(195,122),(265,75)): line([(x,278),(x,y)])
        line([(36,174),(120,91),(185,125),(282,35)])
    elif index==2: # target
        for r in (130,88,42): circle((160-r,160-r,160+r,160+r))
    elif index==3: # calendar
        rect((40,65,280,285));line([(40,125),(280,125)])
        for x in (100,220): line([(x,32),(x,98)])
        for y in (170,220):
            for x in (105,160,215): d.ellipse((x-7,y-7,x+7,y+7),fill=color)
    elif index==4: # star
        points=[]
        for n in range(10):
            t=-math.pi/2+n*math.pi/5;r=138 if n%2==0 else 62
            points.append((160+r*math.cos(t),160+r*math.sin(t)))
        line(points+[points[0]])
    elif index==5: # sweet spot crosshair
        circle((35,35,285,285))
        for x1,y1,x2,y2 in ((160,16,160,90),(160,230,160,304),(16,160,90,160),(230,160,304,160)):line([(x1,y1),(x2,y2)])
    elif index==6: # upward value trend
        line([(32,255),(113,160),(175,200),(282,67)])
        line([(215,67),(282,67),(282,136)])
    elif index==7: # stacked tickets
        rect((40,63,280,143));line([(55,188),(265,188)]);line([(55,234),(265,234)])
    elif index==8: # open book
        line([(160,90),(98,50),(30,60),(30,248),(98,239),(160,280),(222,239),(290,248),(290,60),(222,50),(160,90)])
        line([(160,90),(160,280)])
    else: # scorecard
        for x,y in ((40,155),(124,40),(208,100)):rect((x,y,x+64,282),14)
    return im.resize((80,80),Image.Resampling.LANCZOS)

# QR Model 2, error correction M, generated from exactly
# https://github.com/login/device. Fixed matrix avoids a runtime QR dependency
# or sending pairing data to a third-party QR service.
MONTY_QR = """11111110100101110010001111111
10000010010010010000101000001
10111010101101000100001011101
10111010010000011110001011101
10111010010100011010001011101
10000010101101101110101000001
11111110101010101010101111111
00000000000101000001100000000
10100011001101011010100100101
10101001101100001101111100011
11111111011111101001101111101
01100000011100111010110011000
00001010111001100000101100001
10011000011101100001101100011
01011111110110010101011110001
01000100100111000001101100000
11001011001001011000111000001
01101001101010001001001100111
11010111100011101101000011001
00000001110100111010101010000
11110111000101101000111111010
00000000111001100010100011101
11111110101100010000101010001
10000010011011001001100010011
10111010010101011001111111000
10111010001011011101110011110
10111010100111110110010010011
10000010011111110010100111000
11111110110000111000100011001""".splitlines()


def monty_qr_image():
    size = len(MONTY_QR)
    # Four white modules of quiet zone on each edge; integer pixel geometry.
    scale = 16
    image = Image.new("RGB",((size+8)*scale,)*2,"white")
    draw = ImageDraw.Draw(image)
    for y,row in enumerate(MONTY_QR):
        for x,bit in enumerate(row):
            if bit == "1":
                left,top = (x+4)*scale,(y+4)*scale
                draw.rectangle((left,top,left+scale-1,top+scale-1),fill="black")
    return image


def monty_dashboard_media(media: Path, official_logo: Path):
    """Self-contained dashboard textures, independent of active Kodi skin."""
    media.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(official_logo, media / "monty-vision-official.jpg")
    monty_qr_image().save(media / "monty-pairing-qr.png")
    appearance_shape().save(media / "appearance-shape.png")
    # Thicker than Home: on a 720p picture the thin outline was breaking up (owner 2 Jan 2027).
    tile(False, 17).save(media / "monty-card.png")
    tile(True, 21).save(media / "monty-card-focus.png")
    # Main-slip star: white, tinted by the dashboard with the colour of the slip.
    big = Image.new("RGBA", (512, 512), (255, 255, 255, 0))
    points = [(256 + r * math.sin(math.pi * k / 5), 268 - r * math.cos(math.pi * k / 5)) for k, r in ((k, 250 if k % 2 == 0 else 100) for k in range(10))]
    ImageDraw.Draw(big).polygon(points, fill=(255, 255, 255, 255))
    big.resize((64, 64), Image.Resampling.LANCZOS).save(media / "monty-star.png")
    for index in range(10):
        monty_glyph(index).save(media / f"monty-icon-{index}.png")

def paper_media(media):
    # Neutral opaque panels replace Estuary's dark shaded containers when
    # browsing; original textures are still used for video and modal dialogs.
    bar=Image.new("RGBA",(64,64),(232,232,232,255))
    ImageDraw.Draw(bar).line((0,63,63,63),fill=(178,178,178,255),width=2)
    bar.save(media/"paper-bar.png")
    panel=Image.new("RGBA",(64,64),(232,232,232,255))
    ImageDraw.Draw(panel).rectangle((0,0,63,63),outline=(178,178,178,255),width=1)
    panel.save(media/"paper-panel.png")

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
    (media / "home-focus").mkdir(exist_ok=True)
    for category in CATEGORIES:
        if category == "home":
            # Showcase all three approved dogs without hiding faces behind controls.
            art = home_backdrop(photo)
        else:
            art = backdrop(category, photo, cartoon, font_path)
        art.save(media / "categories" / f"{category}.jpg", quality=90, optimize=True)
        # Home uses separate letter-free artwork. The selected title and icon
        # are rendered live by the skin, without changing native window art.
        focus_art = home_backdrop(photo, focus=True) if category == "home" else backdrop(category, photo, cartoon, font_path, plate_visible=False)
        focus_art.save(media / "home-focus" / f"{category}.jpg", quality=90, optimize=True)
    for name in list(CATEGORIES) + list(EXTRA_GLYPHS):
        glyph(name, 128).save(media / "icons" / f"{name}.png", optimize=True)
    appearance_shape().save(media / "appearance-shape.png")
    tile(False).save(media / "tile.png")
    tile(True).save(media / "tile-focus.png")
    paper_media(media)
    monty_glyph(1).save(media / "icons" / "monty.png")

