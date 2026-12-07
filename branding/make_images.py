"""Аватарка (640x640) и картинка описания (640x360) для бота Pamir Go."""
import os

from PIL import Image, ImageDraw, ImageFont

NAVY = (14, 26, 43)
NAVY2 = (23, 40, 63)
NAVY3 = (29, 50, 80)
ORANGE = (232, 89, 12)
SNOW = (231, 236, 243)
MUTED = (169, 182, 200)
FONT_DIR = "/usr/share/fonts/opentype/inter/"
OUT = os.path.dirname(os.path.abspath(__file__)) + "/"
SS = 4  # суперсэмплинг для гладких краёв


def scene(w, h, sun_xy, sun_r, horizon):
    W, H = w * SS, h * SS
    img = Image.new("RGB", (W, H), NAVY)
    d = ImageDraw.Draw(img)
    sx, sy = sun_xy
    d.ellipse([(sx - sun_r) * SS, (sy - sun_r) * SS, (sx + sun_r) * SS, (sy + sun_r) * SS], fill=ORANGE)

    def poly(points, color):
        d.polygon([(x * SS, y * SS) for x, y in points], fill=color)

    # дальний хребет
    far = [(0, h), (0, horizon + 0.05 * h), (0.12 * w, horizon - 0.08 * h), (0.26 * w, horizon + 0.02 * h),
           (0.44 * w, horizon - 0.22 * h), (0.58 * w, horizon - 0.04 * h), (0.72 * w, horizon - 0.14 * h),
           (0.86 * w, horizon + 0.01 * h), (w, horizon - 0.06 * h), (w, h)]
    poly(far, NAVY2)
    # снежная шапка главной вершины: верхняя четверть склонов с неровным краем
    P, L, R = far[4], far[3], far[5]
    def lerp(a, b, k):
        return (a[0] + (b[0] - a[0]) * k, a[1] + (b[1] - a[1]) * k)
    A, B = lerp(P, L, 0.3), lerp(P, R, 0.3)
    m1, m2 = lerp(A, B, 0.35), lerp(A, B, 0.7)
    poly([P, B, (m2[0], m2[1] - 0.02 * h), (m1[0], m1[1] + 0.025 * h), A], SNOW)
    # ближний хребет
    near = [(0, h), (0, horizon + 0.16 * h), (0.18 * w, horizon + 0.06 * h), (0.36 * w, horizon + 0.17 * h),
            (0.55 * w, horizon + 0.03 * h), (0.75 * w, horizon + 0.15 * h), (w, horizon + 0.07 * h), (w, h)]
    poly(near, NAVY3)
    # дорога: оранжевая петля серпантина
    road = [(0.30 * w, h), (0.52 * w, h - 0.10 * h), (0.40 * w, h - 0.16 * h), (0.60 * w, horizon + 0.20 * h)]
    d.line([(x * SS, y * SS) for x, y in road], fill=ORANGE, width=int(0.018 * w * SS), joint="curve")
    return img, d


def avatar():
    w = h = 640
    img, _ = scene(w, h, sun_xy=(400, 250), sun_r=92, horizon=390)
    img.resize((w, h), Image.LANCZOS).save(OUT + "avatar.png", optimize=True)


def description():
    w, h = 640, 360
    img, d = scene(w, h, sun_xy=(520, 120), sun_r=46, horizon=235)
    title = ImageFont.truetype(FONT_DIR + "Inter-ExtraBold.otf", 54 * SS)
    sub = ImageFont.truetype(FONT_DIR + "Inter-Medium.otf", 21 * SS)
    d.text((36 * SS, 40 * SS), "Pamir Go", font=title, fill=(255, 255, 255))
    d.text((38 * SS, 108 * SS), "Попутки · Посылки · Статус тракта", font=sub, fill=MUTED)
    d.text((38 * SS, 138 * SS), "Душанбе — Хорог — ГБАО", font=sub, fill=MUTED)
    img.resize((w, h), Image.LANCZOS).save(OUT + "description.png", optimize=True)


if __name__ == "__main__":
    os.makedirs(OUT, exist_ok=True)
    avatar()
    description()
    print("ok")
