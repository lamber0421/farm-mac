from pathlib import Path
from PIL import Image

BASE_DIR = Path(__file__).resolve().parent
SRC_JPG = BASE_DIR / "LOGO.jpg"
OUT_ICO = BASE_DIR / "app_icon.ico"

SIZES = [(256, 256), (128, 128), (64, 64), (48, 48), (32, 32), (16, 16)]


def make_ico():
    if not SRC_JPG.exists():
        raise FileNotFoundError(f"找不到 {SRC_JPG}，請確認 LOGO.jpg 在同資料夾。")

    img = Image.open(SRC_JPG).convert("RGBA")
    side = min(img.width, img.height)
    left = (img.width - side) // 2
    top = (img.height - side) // 2
    square = img.crop((left, top, left + side, top + side))

    square.save(OUT_ICO, format="ICO", sizes=SIZES)
    print(f"已產生：{OUT_ICO}")


if __name__ == "__main__":
    make_ico()
