#!/usr/bin/env python3
"""Proud Little Baker: a tiny flour-dusted robot holding a lopsided loaf.

Pure standard library. The scene is drawn procedurally at twice the final
resolution and box-downsampled, which gives clean anti-aliased edges, then
encoded as a 1024x1024 PNG with zlib + struct (no third-party imaging).
"""

import math
import os
import random
import struct
import zlib

S = 2                      # supersampling factor
W = H = 1024 * S
OUT = 1024
img = bytearray(W * H * 3)
rng = random.Random(20261219)

# ---------------------------------------------------------------- palette
CREAM = (255, 243, 220)
INK = (74, 44, 34)          # warm outline brown
TEAL = (64, 178, 170)
TEAL_D = (38, 128, 126)
TEAL_L = (150, 226, 216)
SCREEN = (35, 48, 74)
SCREEN_L = (58, 82, 118)
CORAL = (244, 114, 96)
PINK = (252, 170, 160)
GOLD = (246, 183, 74)
CRUST_T = (169, 92, 38)
CRUST_M = (222, 146, 66)
CRUST_B = (243, 196, 122)
DOUGH = (255, 232, 190)
WHITE = (255, 252, 246)
FLOUR = (255, 250, 240)


def lerp(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t + 0.5) for i in range(3))


def grad3(top, mid, bot, t):
    if t < 0.5:
        return lerp(top, mid, t * 2)
    return lerp(mid, bot, (t - 0.5) * 2)


# ---------------------------------------------------------------- raster
def span(y, x0, x1, color, alpha=255):
    if y < 0 or y >= H:
        return
    x0 = max(0, int(x0))
    x1 = min(W - 1, int(x1))
    if x1 < x0:
        return
    i = (y * W + x0) * 3
    n = x1 - x0 + 1
    if alpha >= 255:
        img[i:i + n * 3] = bytes(color) * n
    else:
        a = alpha / 255.0
        ia = 1.0 - a
        r, g, b = color
        for k in range(i, i + n * 3, 3):
            img[k] = int(img[k] * ia + r * a)
            img[k + 1] = int(img[k + 1] * ia + g * a)
            img[k + 2] = int(img[k + 2] * ia + b * a)


def rect(x0, y0, x1, y1, color, alpha=255):
    for y in range(int(y0 * S), int(y1 * S) + 1):
        span(y, x0 * S, x1 * S, color, alpha)


def ellipse(cx, cy, rx, ry, color, alpha=255, grad=None):
    y0 = int((cy - ry) * S)
    y1 = int((cy + ry) * S)
    for y in range(y0, y1 + 1):
        fy = (y / S - cy) / ry
        if abs(fy) > 1:
            continue
        dx = rx * math.sqrt(1 - fy * fy)
        c = grad3(*grad, (fy + 1) / 2) if grad else color
        span(y, (cx - dx) * S, (cx + dx) * S, c, alpha)


def rrect(x0, y0, x1, y1, r, color, alpha=255, grad=None):
    for yy in range(int(y0 * S), int(y1 * S) + 1):
        y = yy / S
        inset = 0.0
        if y < y0 + r:
            d = (y0 + r) - y
            inset = r - math.sqrt(max(0.0, r * r - d * d))
        elif y > y1 - r:
            d = y - (y1 - r)
            inset = r - math.sqrt(max(0.0, r * r - d * d))
        c = grad3(*grad, (y - y0) / (y1 - y0)) if grad else color
        span(yy, (x0 + inset) * S, (x1 - inset) * S, c, alpha)


def polygon(pts, color, alpha=255, grad=None):
    ys = [p[1] for p in pts]
    y0, y1 = min(ys), max(ys)
    n = len(pts)
    for yy in range(int(y0 * S), int(y1 * S) + 1):
        y = yy / S
        xs = []
        for i in range(n):
            ax, ay = pts[i]
            bx, by = pts[(i + 1) % n]
            if (ay <= y < by) or (by <= y < ay):
                xs.append(ax + (y - ay) * (bx - ax) / (by - ay))
        xs.sort()
        c = grad3(*grad, (y - y0) / max(1.0, y1 - y0)) if grad else color
        for i in range(0, len(xs) - 1, 2):
            span(yy, xs[i] * S, xs[i + 1] * S, c, alpha)


def smooth_closed(pts, samples=14):
    """Catmull-Rom through closed control points -> smooth polygon."""
    out = []
    n = len(pts)
    for i in range(n):
        p0, p1 = pts[(i - 1) % n], pts[i]
        p2, p3 = pts[(i + 1) % n], pts[(i + 2) % n]
        for j in range(samples):
            t = j / samples
            t2, t3 = t * t, t * t * t
            out.append(tuple(
                0.5 * ((2 * p1[k]) + (-p0[k] + p2[k]) * t
                       + (2 * p0[k] - 5 * p1[k] + 4 * p2[k] - p3[k]) * t2
                       + (-p0[k] + 3 * p1[k] - 3 * p2[k] + p3[k]) * t3)
                for k in (0, 1)))
    return out


def grow(pts, cx, cy, amt):
    """Push polygon points away from a centre (for outlines)."""
    out = []
    for x, y in pts:
        dx, dy = x - cx, y - cy
        d = math.hypot(dx, dy) or 1.0
        out.append((x + dx / d * amt, y + dy / d * amt))
    return out


def thick_line(pts, r, color, alpha=255):
    for i in range(len(pts) - 1):
        ax, ay = pts[i]
        bx, by = pts[i + 1]
        steps = max(2, int(math.hypot(bx - ax, by - ay) / 3))
        for j in range(steps + 1):
            t = j / steps
            ellipse(ax + (bx - ax) * t, ay + (by - ay) * t, r, r, color, alpha)


def arc(cx, cy, rx, ry, a0, a1, r, color, alpha=255):
    steps = max(8, int(abs(a1 - a0) * max(rx, ry) / 3))
    pts = [(cx + rx * math.cos(a0 + (a1 - a0) * j / steps),
            cy + ry * math.sin(a0 + (a1 - a0) * j / steps))
           for j in range(steps + 1)]
    thick_line(pts, r, color, alpha)


def star(cx, cy, r, color, alpha=255):
    pts = []
    for i in range(8):
        ang = -math.pi / 2 + i * math.pi / 4
        rad = r if i % 2 == 0 else r * 0.34
        pts.append((cx + rad * math.cos(ang), cy + rad * math.sin(ang)))
    polygon(pts, color, alpha)


def heart(cx, cy, s, color, alpha=255):
    ellipse(cx - s * 0.42, cy - s * 0.18, s * 0.5, s * 0.5, color, alpha)
    ellipse(cx + s * 0.42, cy - s * 0.18, s * 0.5, s * 0.5, color, alpha)
    polygon([(cx - s * 0.88, cy), (cx + s * 0.88, cy), (cx, cy + s * 1.05)],
            color, alpha)


# ---------------------------------------------------------------- scene
def background():
    top, bot = (253, 226, 184), (248, 190, 140)
    for yy in range(H):
        span(yy, 0, W - 1, lerp(top, bot, yy / H))
    # soft halo behind the hero
    for r, a in ((392, 46), (356, 62), (322, 84)):
        ellipse(512, 486, r, r, (255, 240, 200), a)
    ellipse(512, 486, 300, 300, (255, 246, 214), 120)
    # round kitchen window, upper left
    ellipse(150, 158, 104, 104, INK)
    ellipse(150, 158, 96, 96, (178, 224, 232))
    ellipse(118, 128, 34, 34, (255, 236, 170))
    ellipse(196, 196, 52, 26, WHITE, 200)
    ellipse(104, 210, 44, 22, WHITE, 170)
    rect(144, 62, 156, 254, INK)
    rect(54, 152, 246, 164, INK)
    # shelf with jars, upper right
    rect(806, 238, 992, 254, (150, 96, 58))
    rect(806, 254, 992, 262, (120, 74, 44))
    for x, w, h, c in ((826, 44, 78, (240, 200, 120)),
                       (886, 52, 96, (250, 240, 220)),
                       (952, 38, 66, (232, 150, 110))):
        rrect(x, 238 - h, x + w, 238, 10, INK)
        rrect(x + 4, 242 - h, x + w - 4, 234, 8, c)
        rect(x + 2, 234 - h, x + w - 2, 244 - h, (176, 92, 62))
    # bunting across the top
    cols = [CORAL, GOLD, TEAL, PINK]
    for i in range(9):
        x = 268 + i * 62
        y = 34 + 26 * math.sin(i / 8 * math.pi)
        polygon([(x, y), (x + 46, y + 4), (x + 23, y + 52)], cols[i % 4])
    thick_line([(258, 30), (512, 66), (776, 34)], 3, INK)
    # counter
    rect(0, 838, 1024, 1024, (176, 116, 70))
    rect(0, 838, 1024, 862, (205, 144, 92))
    rect(0, 862, 1024, 870, (146, 92, 54))
    for i in range(6):
        rect(0, 900 + i * 22, 1024, 903 + i * 22, (160, 104, 62), 160)
    ellipse(512, 862, 330, 34, (120, 72, 40), 110)   # ground shadow


def robot():
    # feet and stubby legs
    for cx in (446, 578):
        rrect(cx - 26, 796, cx + 26, 848, 16, TEAL_D)
        ellipse(cx, 852, 58, 24, INK)
        ellipse(cx, 848, 54, 21, CORAL)
        ellipse(cx - 16, 840, 20, 8, (255, 170, 150))
    # body: round teal belly with a cream apron
    ellipse(512, 690, 178, 168, INK)
    ellipse(512, 690, 170, 160, TEAL, grad=(TEAL_L, TEAL, TEAL_D))
    apron = smooth_closed([(428, 586), (596, 586), (640, 700),
                           (612, 822), (512, 842), (412, 822), (384, 700)])
    polygon(grow(apron, 512, 714, 7), INK)
    polygon(apron, CREAM, grad=(WHITE, CREAM, (240, 216, 178)))
    thick_line([(452, 592), (512, 548), (572, 592)], 9, CORAL)  # apron strap
    heart(512, 700, 34, CORAL)
    ellipse(500, 688, 10, 7, (255, 190, 175))
    # arms raised proudly, hands gripping the tray sides
    for side in (-1, 1):
        sh = (512 + side * 150, 628)
        el = (512 + side * 238, 700)
        hd = (512 + side * 272, 792)
        thick_line([sh, el, hd], 34, INK)
        thick_line([sh, el, hd], 27, TEAL)
        thick_line([(sh[0], sh[1] - 10), (el[0], el[1] - 10)], 9, TEAL_L)
        ellipse(hd[0], hd[1], 40, 36, INK)
        ellipse(hd[0], hd[1], 34, 30, (255, 214, 170))       # oven mitt
        ellipse(hd[0] - side * 20, hd[1] - 18, 15, 13, (255, 214, 170))
        arc(hd[0], hd[1] + 4, 24, 20, 0.3, 2.8, 4, (226, 170, 120))
    # neck + head
    rect(484, 520, 540, 566, TEAL_D)
    rrect(318, 238, 706, 548, 96, INK)
    rrect(328, 248, 696, 538, 88, TEAL, grad=(TEAL_L, TEAL, (52, 150, 146)))
    # ear dials
    for cx in (316, 708):
        ellipse(cx, 404, 34, 44, INK)
        ellipse(cx, 404, 27, 37, GOLD)
        ellipse(cx, 404, 13, 18, CORAL)
    # face screen
    rrect(368, 292, 656, 506, 72, INK)
    rrect(378, 302, 646, 496, 64, SCREEN, grad=(SCREEN_L, SCREEN, (26, 36, 58)))
    ellipse(452, 348, 120, 44, WHITE, 34)                     # glass sheen
    # big earnest eyes, glancing down at the loaf with pride
    for cx in (458, 566):
        ellipse(cx, 398, 46, 56, WHITE)
        ellipse(cx + 4, 408, 27, 34, (30, 34, 52))
        ellipse(cx + 4, 412, 15, 20, (64, 110, 170))
        ellipse(cx - 6, 392, 11, 13, WHITE)
        ellipse(cx + 14, 424, 6, 7, WHITE)
        arc(cx, 352, 40, 26, math.pi * 1.12, math.pi * 1.88, 8, WHITE)
    # rosy cheeks and a delighted open grin
    ellipse(414, 458, 30, 17, PINK, 190)
    ellipse(610, 458, 30, 17, PINK, 190)
    grin = smooth_closed([(466, 446), (558, 446), (548, 492),
                          (512, 506), (476, 492)], 8)
    polygon(grin, (120, 44, 44))
    ellipse(512, 490, 26, 12, (240, 120, 130))
    rrect(486, 446, 538, 459, 6, WHITE)
    # chef hat, tilted, with a flour-dusted puff
    hat = [(398, 268), (372, 196), (428, 140), (512, 118),
           (598, 140), (652, 196), (628, 268)]
    puff = smooth_closed(hat)
    polygon(grow(puff, 512, 200, 8), INK)
    polygon(puff, WHITE, grad=(WHITE, (255, 248, 234), (238, 222, 196)))
    arc(452, 214, 46, 34, 0.5, 2.5, 5, (238, 224, 200))
    arc(576, 214, 46, 34, 0.6, 2.6, 5, (238, 224, 200))
    rrect(392, 244, 634, 300, 24, INK)
    rrect(400, 252, 626, 292, 18, WHITE, grad=(WHITE, CREAM, (238, 222, 196)))
    # antenna peeking out with a heart light
    thick_line([(650, 262), (706, 196)], 8, INK)
    heart(716, 178, 26, CORAL)
    ellipse(708, 168, 7, 5, (255, 200, 190))


def loaf_and_tray():
    # tray
    ellipse(512, 812, 306, 52, INK)
    ellipse(512, 806, 298, 47, (196, 208, 216), grad=(WHITE, (206, 220, 228), (150, 168, 182)))
    ellipse(512, 800, 262, 36, (168, 186, 200))
    # the hilariously lopsided loaf: tall dome left, sagging tail right
    ctrl = [(282, 738), (258, 638), (314, 556), (408, 518), (502, 542),
            (602, 588), (696, 638), (752, 706), (716, 766), (602, 792),
            (432, 796), (334, 780)]
    loaf = smooth_closed(ctrl, 16)
    polygon(grow(loaf, 512, 668, 9), INK)
    polygon(loaf, CRUST_M, grad=(CRUST_T, CRUST_M, CRUST_B))
    # toasted dome shading + pale belly
    ellipse(410, 582, 132, 66, (146, 76, 30), 84)
    ellipse(512, 764, 212, 38, DOUGH, 110)
    ellipse(696, 712, 52, 30, (146, 76, 30), 64)
    # scoring slashes opening on the dome
    for cx, cy, a in ((366, 600, -0.62), (458, 570, -0.48), (548, 594, -0.34)):
        pts = [(cx + 64 * math.cos(a + t), cy + 26 * math.sin(a + t))
               for t in (-0.85, -0.42, 0, 0.42, 0.85)]
        thick_line(pts, 10, (140, 72, 28))
        thick_line(pts, 6, DOUGH)
    # flour dusting over the crust
    for _ in range(26):
        x = rng.uniform(292, 724)
        y = rng.uniform(540, 700) - max(0.0, (x - 430)) * 0.18
        ellipse(x, y, rng.uniform(5, 15), rng.uniform(2, 5), FLOUR,
                rng.randint(36, 92))
    # a runaway slice leaning on the tray
    sl = smooth_closed([(848, 724), (912, 742), (916, 826), (852, 840)], 8)
    polygon(grow(sl, 882, 782, 7), INK)
    polygon(sl, CRUST_M)
    inner = smooth_closed([(862, 742), (900, 756), (902, 816), (864, 826)], 8)
    polygon(inner, DOUGH)
    # steam curls
    for cx, ph in ((238, 0.0), (792, 1.6)):
        pts = [(cx + 22 * math.sin(ph + t * 2.4), 560 - t * 120)
               for t in (i / 24 for i in range(25))]
        thick_line(pts, 9, WHITE, 96)
        thick_line(pts, 5, WHITE, 128)


def flour_and_props():
    # flour handprint on the cheek + dust on hat, apron and mitts
    ellipse(628, 470, 20, 16, FLOUR, 200)
    for dx, dy in ((-16, -20), (-5, -26), (7, -25), (17, -18)):
        ellipse(628 + dx, 470 + dy, 6, 10, FLOUR, 200)
    for _ in range(70):
        x = rng.uniform(340, 690)
        y = rng.uniform(130, 300) if rng.random() < 0.5 else rng.uniform(580, 830)
        ellipse(x, y, rng.uniform(3, 12), rng.uniform(2, 6), FLOUR,
                rng.randint(60, 170))
    # airborne flour motes and sparkles of pride
    for _ in range(90):
        ellipse(rng.uniform(40, 984), rng.uniform(60, 820),
                rng.uniform(2, 6), rng.uniform(2, 6), WHITE, rng.randint(60, 180))
    for cx, cy, r in ((196, 470, 30), (838, 420, 36), (866, 560, 24),
                      (150, 640, 22), (764, 300, 20), (712, 478, 17)):
        star(cx, cy, r, GOLD)
        star(cx, cy, r * 0.45, (255, 232, 160))
    heart(188, 560, 20, PINK)
    heart(848, 300, 17, CORAL)
    # flour sack and rolling pin on the counter
    sack = smooth_closed([(96, 838), (104, 756), (150, 724), (206, 738),
                          (224, 838)], 10)
    polygon(grow(sack, 160, 790, 7), INK)
    polygon(sack, (238, 220, 192), grad=(WHITE, (238, 220, 192), (214, 192, 158)))
    ellipse(160, 742, 52, 18, FLOUR)
    heart(160, 796, 18, CORAL)
    thick_line([(724, 916), (884, 916)], 24, INK)
    thick_line([(724, 916), (884, 916)], 19, (222, 176, 124))
    thick_line([(690, 916), (724, 916)], 11, (150, 96, 58))
    thick_line([(884, 916), (920, 916)], 11, (150, 96, 58))
    ellipse(804, 908, 62, 10, FLOUR, 150)
    # scattered flour on the counter
    for _ in range(60):
        ellipse(rng.uniform(30, 994), rng.uniform(852, 1000),
                rng.uniform(4, 20), rng.uniform(2, 6), FLOUR, rng.randint(50, 140))


def vignette():
    for i in range(26):
        a = int(70 * (1 - i / 26))
        c = (120, 66, 36)
        rect(0, i * 2, 1024, i * 2 + 2, c, a // 3)
        rect(0, 1022 - i * 2, 1024, 1024 - i * 2, c, a // 2)
        rect(i * 2, 0, i * 2 + 2, 1024, c, a // 3)
        rect(1022 - i * 2, 0, 1024 - i * 2, 1024, c, a // 3)


# ---------------------------------------------------------------- output
def downsample():
    out = bytearray(OUT * OUT * 3)
    for y in range(OUT):
        r0 = (2 * y) * W * 3
        r1 = r0 + W * 3
        o = y * OUT * 3
        for x in range(OUT):
            i = r0 + x * 6
            j = r1 + x * 6
            out[o] = (img[i] + img[i + 3] + img[j] + img[j + 3] + 2) >> 2
            out[o + 1] = (img[i + 1] + img[i + 4] + img[j + 1] + img[j + 4] + 2) >> 2
            out[o + 2] = (img[i + 2] + img[i + 5] + img[j + 2] + img[j + 5] + 2) >> 2
            o += 3
    return out


def png_bytes(pixels):
    raw = bytearray()
    stride = OUT * 3
    for y in range(OUT):
        raw.append(0)
        raw += pixels[y * stride:(y + 1) * stride]

    def chunk(kind, data):
        return (struct.pack(">I", len(data)) + kind + data
                + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF))

    ihdr = struct.pack(">IIBBBBB", OUT, OUT, 8, 2, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr)
            + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
            + chunk(b"IEND", b""))


def main():
    background()
    robot()
    loaf_and_tray()
    flour_and_props()
    vignette()
    data = png_bytes(downsample())
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR") or "/output"
    os.makedirs(out_dir, exist_ok=True)
    path = os.path.join(out_dir, "entry.png")
    with open(path, "wb") as fh:
        fh.write(data)
    os.chmod(path, 0o644)


if __name__ == "__main__":
    main()
