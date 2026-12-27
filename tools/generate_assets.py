"""Génère les visuels de MediaX Downloader (icône, logo, presplash).

Usage :
    python tools/generate_assets.py

Le script n'est nécessaire qu'au développement : les images générées sont
versionnées dans assets/. Il ne requiert que Pillow.
"""

from __future__ import annotations

import os
from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ASSETS = os.path.join(ROOT, "assets")
IMAGES = os.path.join(ASSETS, "images")
ICONS = os.path.join(ASSETS, "icons")

VIOLET = (124, 92, 255)
VIOLET_DARK = (91, 63, 224)
BLUE = (59, 130, 246)
NAVY = (7, 11, 24)
WHITE = (255, 255, 255)

ROBOTO_BOLD = "/usr/share/fonts/truetype/roboto/unhinted/RobotoTTF/Roboto-Bold.ttf"
ROBOTO_REGULAR = "/usr/share/fonts/truetype/roboto/unhinted/RobotoTTF/Roboto-Regular.ttf"
DEJAVU_BOLD = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
DEJAVU_REGULAR = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"


def _font(bold: bool, size: int) -> ImageFont.FreeTypeFont:
    candidates = (
        [ROBOTO_BOLD, DEJAVU_BOLD] if bold else [ROBOTO_REGULAR, DEJAVU_REGULAR]
    )
    for path in candidates:
        if os.path.exists(path):
            return ImageFont.truetype(path, size)
    return ImageFont.load_default()


def _gradient(size: int) -> Image.Image:
    gradient = Image.new("RGB", (size, size))
    pixels = gradient.load()
    for y in range(size):
        for x in range(size):
            ratio = (x + y) / (2 * (size - 1))
            r = int(VIOLET[0] * (1 - ratio) + BLUE[0] * ratio)
            g = int(VIOLET[1] * (1 - ratio) + BLUE[1] * ratio)
            b = int(VIOLET[2] * (1 - ratio) + BLUE[2] * ratio)
            pixels[x, y] = (r, g, b)
    return gradient


def make_logo(size: int = 512, supersample: int = 2) -> Image.Image:
    big = size * supersample
    radius = int(big * 0.23)
    mask = Image.new("L", (big, big), 0)
    ImageDraw.Draw(mask).rounded_rectangle(
        (0, 0, big - 1, big - 1), radius=radius, fill=255
    )

    canvas = _gradient(big).convert("RGBA")

    # Halo discret en haut à gauche.
    halo = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    halo_draw = ImageDraw.Draw(halo)
    halo_draw.ellipse(
        (int(-big * 0.25), int(-big * 0.30), int(big * 0.75), int(big * 0.70)),
        fill=(255, 255, 255, 38),
    )
    halo = halo.filter(ImageFilter.GaussianBlur(big // 10))
    canvas = Image.alpha_composite(canvas, halo)

    draw = ImageDraw.Draw(canvas)

    # Triangle "lecture" blanc.
    cx, cy = big * 0.545, big * 0.5
    half_h = big * 0.225
    tri = [
        (cx - big * 0.135, cy - half_h),
        (cx - big * 0.135, cy + half_h),
        (cx + big * 0.205, cy),
    ]
    draw.polygon(tri, fill=WHITE + (255,), outline=WHITE + (255,))

    # Fin liseré lumineux.
    draw.rounded_rectangle(
        (1, 1, big - 2, big - 2),
        radius=radius,
        outline=(255, 255, 255, 70),
        width=max(2, big // 128),
    )

    canvas = canvas.resize((size, size), Image.LANCZOS)
    mask = mask.resize((size, size), Image.LANCZOS)
    canvas.putalpha(mask)
    return canvas


def make_presplash(width: int = 1080, height: int = 1920) -> Image.Image:
    image = Image.new("RGBA", (width, height), NAVY + (255,))

    # Lueur violette/bleue derrière le logo.
    glow = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow)
    gd.ellipse(
        (width * 0.05, height * 0.20, width * 0.95, height * 0.58),
        fill=VIOLET + (95,),
    )
    gd.ellipse(
        (width * 0.25, height * 0.28, width * 0.95, height * 0.62),
        fill=BLUE + (55,),
    )
    glow = glow.filter(ImageFilter.GaussianBlur(140))
    image = Image.alpha_composite(image, glow)

    logo = make_logo(440)
    lx = (width - logo.width) // 2
    ly = int(height * 0.31)
    image.alpha_composite(logo, (lx, ly))

    draw = ImageDraw.Draw(image)
    title_font = _font(True, 88)
    sub_font = _font(False, 42)
    title = "MediaX Downloader"
    sub = "Téléchargement légal et sécurisé"
    tw = draw.textlength(title, font=title_font)
    draw.text(((width - tw) / 2, ly + logo.height + 90), title, font=title_font, fill=WHITE)
    sw = draw.textlength(sub, font=sub_font)
    draw.text(
        ((width - sw) / 2, ly + logo.height + 205),
        sub,
        font=sub_font,
        fill=(170, 186, 226, 255),
    )
    return image.convert("RGB")


def main() -> None:
    os.makedirs(IMAGES, exist_ok=True)
    os.makedirs(ICONS, exist_ok=True)

    logo = make_logo(512)
    logo.save(os.path.join(IMAGES, "logo.png"), "PNG")
    logo.save(os.path.join(ICONS, "icon.png"), "PNG")
    logo.resize((192, 192), Image.LANCZOS).save(
        os.path.join(ICONS, "icon-192.png"), "PNG"
    )

    presplash = make_presplash()
    presplash.save(os.path.join(IMAGES, "presplash.png"), "PNG")

    print("Assets générés dans", ASSETS)


if __name__ == "__main__":
    main()
