"""Compile owner-approved source artwork into Kodi-ready textures."""
from io import BytesIO
from pathlib import Path
from zipfile import ZipFile
import hashlib
import shutil

from PIL import Image, ImageDraw, ImageFont, ImageOps

CATEGORIES = ("home", "movies", "tv-shows", "sports", "live-tv", "music", "add-ons", "settings")
SIZE = (1600, 900)


def load(source):
    with Image.open(source) as image:
        return image.convert("RGB")


def grid(sheet, index):
    col, row = index % 4, index // 4
    w, h = sheet.size
    return sheet.crop((round(col*w/4), round(row*h/2), round((col+1)*w/4), round((row+1)*h/2)))


def compose(base, art, gold):
    canvas = ImageOps.fit(base, SIZE, method=Image.Resampling.LANCZOS)
    # Concentrate the category illustration above the tile grid and retain the
    # full-screen theme artwork under the interface.
    art = ImageOps.contain(art, (390, 214), Image.Resampling.LANCZOS)
    x, y = 1240 - art.width, 42
    border = "#d4a942" if gold else "#549eda"
    ImageDraw.Draw(canvas).rounded_rectangle(
        (x-7, y-7, x+art.width+7, y+art.height+7), radius=16,
        fill="#090b12", outline=border, width=2,
    )
    canvas.paste(art, (x, y))
    return canvas


def helios_symbol(base, category, font_path):
    card = ImageOps.fit(base, (550, 310), method=Image.Resampling.LANCZOS)
    card = Image.blend(card, Image.new("RGB", card.size, "#061426"), .76)
    draw = ImageDraw.Draw(card)
    blue = "#83c6ff"
    if category == "sports":
        # Field markings form a distinct sports graphic for the common menu.
        draw.rounded_rectangle((126, 32, 424, 195), 26, outline=blue, width=6)
        draw.line((275, 32, 275, 195), fill=blue, width=5)
        draw.ellipse((235, 73, 315, 153), outline=blue, width=5)
        draw.rectangle((126, 73, 169, 153), outline=blue, width=4)
        draw.rectangle((381, 73, 424, 153), outline=blue, width=4)
    else:
        draw.rounded_rectangle((154, 53, 396, 180), 18, outline=blue, width=6)
        draw.line((233, 39, 275, 73, 316, 39), fill=blue, width=5)
        draw.polygon(((257, 87), (257, 147), (311, 117)), fill=blue)
        draw.line((215, 196, 335, 196), fill=blue, width=5)
    draw.text((275, 254), category.replace("-", " ").upper(), anchor="mm",
              font=ImageFont.truetype(str(font_path), 42), fill="#d8ecff")
    return card


def compile_artwork(artwork: Path, media: Path, font_path: Path):
    approved = artwork / "approved"
    for row in (approved / "SHA256SUMS").read_text().splitlines():
        digest, name = row.split("  ", 1)
        if hashlib.sha256((approved / name).read_bytes()).hexdigest() != digest:
            raise ValueError(f"Approved artwork checksum mismatch: {name}")
    photo = approved / "Blinkie-Kodi-Approved-Master.png"
    cartoon = approved / "Blinkie-Kodi-Approved-Cartoon-Master.png"
    shutil.copyfile(photo, media / "blinkie-home.png")
    shutil.copyfile(cartoon, media / "blinkie-logo.png")
    shutil.copyfile(approved / "Monty-Vision-Official-Master.jpeg", media / "monty-vision-official.jpg")
    ticket = load(approved / "Monty-Racing-Official-Ticket-Logo-Reference.png")
    ticket.crop((58, 40, 296, 277)).save(media / "monty-logo.png")
    # Derive the runtime palette from the existing image's luminance.
    # The approved source image and original Helios logo remain byte-identical.
    helios_base = ImageOps.colorize(
        ImageOps.grayscale(load(artwork / "helios.jpg")), "#03060d", "#499fff",
    )
    helios_base.save(media / "helios.jpg", quality=93, optimize=True)
    base = {"monty": load(artwork / "monty.jpg"), "helios": helios_base,
            "blinkie": load(photo)}
    monty = load(approved / "Monty-Racing-Approved-Category-Designs.png")
    helios = load(approved / "Helios-Gate-Approved-Corrected-Category-Designs.png")
    helios_index = {"home": 0, "movies": 3, "tv-shows": 2, "music": 5, "add-ons": 6, "settings": 7}
    with ZipFile(approved / "Blinkie-Kodi-Approved-Category-Artwork.zip") as cards:
        if cards.testzip() is not None:
            raise ValueError("Approved Blinkie category ZIP failed its CRC check")
        for index, category in enumerate(CATEGORIES):
            name = category if category == "add-ons" else category.replace("-", "_")
            blinkie_card = load(BytesIO(cards.read(name + ".png")))
            # Crop the titles, and omit inherited marks from the visual crops.
            # Kodi places the exact theme and parent logos above the backdrop.
            monty_card = grid(monty, index)
            monty_card = monty_card.crop((12, 218, 294, 447))
            blinkie_card = blinkie_card.crop((64, 72, 736, 690))
            if category in helios_index:
                helios_card = grid(helios, helios_index[category])
                helios_card = helios_card.crop((15, 210, 299, 445))
            else:
                helios_card = helios_symbol(base["helios"], category, font_path)
            for theme, card in {"monty": monty_card, "helios": helios_card, "blinkie": blinkie_card}.items():
                dest = media / "categories" / theme / (category + ".jpg")
                dest.parent.mkdir(parents=True, exist_ok=True)
                compose(base[theme], card, theme != "helios").save(dest, quality=90, optimize=True)
