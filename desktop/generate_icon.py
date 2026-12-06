import math
import os
from PIL import Image, ImageDraw


def create_icon(output_path):
    size = 512
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    # Rounded square dark background with subtle gradient
    pad = 24
    radius = 112
    bg = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    bg_px = bg.load()
    for y in range(size):
        t = y / (size - 1)
        r = int(14 + (24 - 14) * t)
        g = int(18 + (28 - 18) * t)
        b = int(32 + (48 - 32) * t)
        for x in range(size):
            bg_px[x, y] = (r, g, b, 255)

    mask = Image.new("L", (size, size), 0)
    mask_draw = ImageDraw.Draw(mask)
    mask_draw.rounded_rectangle([pad, pad, size - pad, size - pad], radius=radius, fill=255)
    img.paste(bg, (0, 0), mask)

    # Subtle cyan glow circle in center
    glow = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    g_px = glow.load()
    cx, cy = size // 2, size // 2 - 8
    max_r = 190
    for y in range(size):
        for x in range(size):
            d = math.hypot(x - cx, y - cy)
            if d < max_r:
                alpha = int(70 * (1 - d / max_r) ** 2)
                g_px[x, y] = (23, 200, 240, alpha)
    img = Image.alpha_composite(img, glow)
    draw = ImageDraw.Draw(img)

    # Outer cyan border ring
    draw.rounded_rectangle(
        [pad + 4, pad + 4, size - pad - 4, size - pad - 4],
        radius=radius - 2,
        outline=(23, 200, 240, 210),
        width=10,
    )

    # Headphones arch
    arch_box = [112, 108, 400, 396]
    draw.arc(arch_box, start=180, end=360, fill=(23, 200, 240, 255), width=28)

    # Left & right ear cups
    draw.rounded_rectangle([94, 232, 166, 362], radius=34, fill=(23, 200, 240, 255))
    draw.rounded_rectangle([110, 250, 152, 344], radius=20, fill=(14, 20, 36, 255))

    draw.rounded_rectangle([346, 232, 418, 362], radius=34, fill=(23, 200, 240, 255))
    draw.rounded_rectangle([360, 250, 402, 344], radius=20, fill=(14, 20, 36, 255))

    # Equalizer bars inside headphones
    bars = [
        (202, 268, 224, 344, (56, 189, 248, 255)),
        (245, 214, 267, 344, (168, 85, 247, 255)),
        (288, 248, 310, 344, (23, 200, 240, 255)),
    ]
    for x0, y0, x1, y1, color in bars:
        draw.rounded_rectangle([x0, y0, x1, y1], radius=11, fill=color)

    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    sizes = [(256, 256), (128, 128), (64, 64), (48, 48), (32, 32), (16, 16)]
    img.save(output_path, format="ICO", sizes=sizes)
    print(f"Icon saved to {output_path}")


if __name__ == "__main__":
    base = os.path.dirname(os.path.abspath(__file__))
    create_icon(os.path.join(base, "MusicSearcher.ico"))
