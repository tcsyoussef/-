"""Draw the application icon used by the Windows executable."""

from pathlib import Path

from PIL import Image, ImageDraw


def main() -> None:
    root = Path(__file__).resolve().parents[1]
    assets = root / "assets"
    assets.mkdir(exist_ok=True)
    image = Image.new("RGBA", (256, 256), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    draw.rounded_rectangle((16, 16, 240, 240), radius=48, fill=(225, 29, 46, 255))
    draw.polygon([(96, 72), (96, 184), (188, 128)], fill=(255, 255, 255, 255))
    image.save(assets / "app.png")
    image.save(assets / "app.ico", sizes=[(256, 256), (64, 64), (48, 48), (32, 32), (16, 16)])


if __name__ == "__main__":
    main()
