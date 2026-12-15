"""Make assets/social-preview.png (1280x640) for GitHub Settings -> General -> Social preview.
Run: python assets/make_social_preview.py
Uses only PIL (system fonts). No external assets."""
from PIL import Image, ImageDraw, ImageFont
import os

W, H = 1280, 640
BG = (13, 27, 42)
ACCENT = (45, 212, 191)
WHITE = (245, 247, 250)
MUTED = (160, 175, 195)

img = Image.new("RGB", (W, H), BG)
d = ImageDraw.Draw(img)

def font(size):
    for p in [r"C:\Windows\Fonts\arialbd.ttf", r"C:\Windows\Fonts\arial.ttf",
              "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"]:
        if os.path.exists(p):
            return ImageFont.truetype(p, size)
    return ImageFont.load_default()

d.rectangle([0, H - 10, W, H], fill=ACCENT)
d.text((80, 90), "OpenNodeShift", font=font(92), fill=WHITE)
d.text((84, 210), "Private AI for regulated teams.", font=font(44), fill=ACCENT)
d.text((84, 275), "Your data never leaves. Masked before any model sees it.", font=font(32), fill=MUTED)
d.text((84, 325), "Self-hosted  ·  OpenAI-compatible API  ·  Arabic + English", font=font(32), fill=MUTED)

box = (80, 420, 760, 510)
d.rounded_rectangle(box, radius=14, outline=ACCENT, width=3)
sample = "Email <PERSON_1> at <ORGANIZATION_1> about <IBAN_1>"
d.text((105, 450), "Detect  ->  Mask  ->  Answer  ->  Restore", font=font(28), fill=WHITE)
# second line smaller
d.text((105, 478), sample, font=font(24), fill=MUTED)

out = os.path.join(os.path.dirname(__file__), "social-preview.png")
img.save(out)
print("saved", out, img.size)
