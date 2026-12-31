"""Screenshot: fresh-open auto-update dialog (asal _build_update_dialog).

Run (offscreen):
  QT_QPA_PLATFORM=offscreen <venv>/bin/python tests/shoot_auto_update.py
Output: ~/workspace/nova-v2/nova-auto-update-fresh-open-20261222.png
"""
import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from PIL import Image, ImageDraw, ImageFont
from PyQt6.QtWidgets import QApplication

from nova import updater
from nova.gui.window import _build_update_dialog

OUT = Path.home() / "workspace/nova-v2/nova-auto-update-fresh-open-20261222.png"


def _font(size, bold=False):
    names = (["/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"]
             if bold else
             ["/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"])
    for name in names:
        if Path(name).exists():
            return ImageFont.truetype(name, size)
    return ImageFont.load_default()


def main() -> int:
    app = QApplication(sys.argv)
    info = updater.UpdateInfo(
        version="0.15.0", tag="v0.15.0",
        notes="Nayi cheezein is version mein.",
        zip_url="https://example.invalid/nova.zip",
        zip_name="nova.zip", page_url="")
    box, update_btn, skip_btn = _build_update_dialog(info)
    assert update_btn.text() == "Update", update_btn.text()
    assert skip_btn.text() == "Skip", skip_btn.text()
    labels = [b.text() for b in box.buttons()]
    assert labels == ["Update", "Skip"], labels
    box.show()
    app.processEvents()
    grab = box.grab()
    tmp = OUT.with_suffix(".dialog.png")
    grab.save(str(tmp))
    box.close()

    canvas = Image.new("RGB", (1280, 720), (5, 5, 8))
    draw = ImageDraw.Draw(canvas)
    draw.rectangle([0, 0, 1280, 6], fill=(34, 211, 238))
    draw.text((64, 48), "NOVA  —  Auto-update", font=_font(34, True),
              fill=(255, 255, 255))
    draw.text((64, 98),
              "Sirf fresh open par, kaam shuru hone se pehle screen par",
              font=_font(21), fill=(160, 175, 190))
    dialog = Image.open(tmp).convert("RGB")
    scale = 760 / dialog.width
    dialog = dialog.resize((760, int(dialog.height * scale)),
                           Image.LANCZOS)
    x = (1280 - dialog.width) // 2
    y = 160
    canvas.paste(dialog, (x, y))
    draw.text((64, 640),
              "Running session mein popup kabhi nahi  •  "
              "Skip = ye version dobara nahi dikhega",
              font=_font(20), fill=(34, 211, 238))
    canvas.save(OUT)
    tmp.unlink(missing_ok=True)
    print(f"{OUT}  dialog={dialog.width}x{dialog.height}  "
          f"buttons={update_btn.text()}/{skip_btn.text()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
