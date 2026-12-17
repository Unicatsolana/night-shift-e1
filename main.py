#!/usr/bin/env python3
"""Night Shift Operator: retro-futuristic mission patch.

Pure-stdlib rasterizer: shapes are scanline-filled at 2x, box-downsampled
to 1024x1024, and written as a PNG with zlib. No fonts, no assets, no
network, so the sealed grader reproduces the exact card.
"""
import math
import os
import struct
import zlib

S = 2                      # supersample factor
W = H = 1024
NAVY = (8, 28, 46)
SKY = (13, 43, 69)
CREAM = (246, 231, 200)
ORANGE = (232, 93, 38)
RED = (199, 62, 44)
TEAL = (27, 138, 150)
DTEAL = (16, 92, 104)
CYAN = (127, 231, 220)
YELLOW = (255, 200, 87)
INK = (6, 20, 33)
MOON_SHADE = (238, 214, 168)


class Canvas:
    def __init__(self, w, h, bg):
        self.w, self.h = w, h
        self.px = bytearray(bytes(bg) * (w * h))
        self.clip = None   # (cx, cy, r) in supersampled coords

    def span(self, y, x0, x1, color):
        if y < 0 or y >= self.h:
            return
        if self.clip:
            cx, cy, r = self.clip
            dy = y - cy
            if abs(dy) >= r:
                return
            half = math.sqrt(r * r - dy * dy)
            x0 = max(x0, cx - half)
            x1 = min(x1, cx + half)
        x0 = max(0, int(math.ceil(x0)))
        x1 = min(self.w - 1, int(math.floor(x1)))
        if x1 < x0:
            return
        row = y * self.w * 3
        self.px[row + x0 * 3:row + (x1 + 1) * 3] = bytes(color) * (x1 - x0 + 1)

    def polygon(self, pts, color):
        pts = [(x * S, y * S) for x, y in pts]
        ys = [p[1] for p in pts]
        for y in range(max(0, int(min(ys))), min(self.h - 1, int(max(ys))) + 1):
            nodes = []
            for i in range(len(pts)):
                x1, y1 = pts[i]
                x2, y2 = pts[(i + 1) % len(pts)]
                if (y1 <= y < y2) or (y2 <= y < y1):
                    nodes.append(x1 + (y - y1) * (x2 - x1) / (y2 - y1))
            nodes.sort()
            for i in range(0, len(nodes) - 1, 2):
                self.span(y, nodes[i], nodes[i + 1], color)

    def ellipse(self, cx, cy, rx, ry, color):
        for y in range(int((cy - ry) * S), int((cy + ry) * S) + 1):
            t = ((y / S) - cy) / ry
            if abs(t) >= 1:
                continue
            half = rx * math.sqrt(1 - t * t) * S
            self.span(y, cx * S - half, cx * S + half, color)

    def circle(self, cx, cy, r, color):
        self.ellipse(cx, cy, r, r, color)

    def ring(self, cx, cy, r_out, r_in, color):
        for y in range(int((cy - r_out) * S), int((cy + r_out) * S) + 1):
            dy = (y / S) - cy
            if abs(dy) >= r_out:
                continue
            ho = math.sqrt(r_out * r_out - dy * dy) * S
            if abs(dy) < r_in:
                hi = math.sqrt(r_in * r_in - dy * dy) * S
                self.span(y, cx * S - ho, cx * S - hi, color)
                self.span(y, cx * S + hi, cx * S + ho, color)
            else:
                self.span(y, cx * S - ho, cx * S + ho, color)

    def rect(self, x0, y0, x1, y1, color):
        self.polygon([(x0, y0), (x1, y0), (x1, y1), (x0, y1)], color)

    def rrect(self, cx, cy, w, h, r, color):
        pts = []
        for ccx, ccy, a0 in ((cx + w/2 - r, cy - h/2 + r, -90),
                             (cx + w/2 - r, cy + h/2 - r, 0),
                             (cx - w/2 + r, cy + h/2 - r, 90),
                             (cx - w/2 + r, cy - h/2 + r, 180)):
            for i in range(9):
                a = math.radians(a0 + i * 11.25)
                pts.append((ccx + r * math.cos(a), ccy + r * math.sin(a)))
        self.polygon(pts, color)

    def capsule(self, p1, p2, width, color):
        (x1, y1), (x2, y2) = p1, p2
        dx, dy = x2 - x1, y2 - y1
        length = math.hypot(dx, dy) or 1
        nx, ny = -dy / length * width / 2, dx / length * width / 2
        self.polygon([(x1 + nx, y1 + ny), (x2 + nx, y2 + ny),
                      (x2 - nx, y2 - ny), (x1 - nx, y1 - ny)], color)
        self.circle(x1, y1, width / 2, color)
        self.circle(x2, y2, width / 2, color)

    def polyline(self, pts, width, color):
        for a, b in zip(pts, pts[1:]):
            self.capsule(a, b, width, color)

    def arc(self, cx, cy, r, a0, a1, width, color, ry=None):
        steps = max(8, int(abs(a1 - a0) / 3))
        pts = []
        for i in range(steps + 1):
            a = math.radians(a0 + (a1 - a0) * i / steps)
            pts.append((cx + r * math.cos(a),
                        cy + (ry if ry else r) * math.sin(a)))
        self.polyline(pts, width, color)

    def sparkle(self, cx, cy, r, color):
        w = r * 0.22
        self.polygon([(cx, cy - r), (cx + w, cy - w), (cx + r, cy),
                      (cx + w, cy + w), (cx, cy + r), (cx - w, cy + w),
                      (cx - r, cy), (cx - w, cy - w)], color)


# Stroke glyphs on a 0..1 box (y down). Only the letters the patch uses.
GLYPHS = {
    "N": [[(0, 1), (0, 0), (1, 1), (1, 0)]],
    "I": [[(0.5, 0), (0.5, 1)], [(0.15, 0), (0.85, 0)], [(0.15, 1), (0.85, 1)]],
    "G": [[(0.95, 0.28), (0.72, 0.05), (0.35, 0), (0.08, 0.22), (0, 0.55),
           (0.1, 0.85), (0.4, 1), (0.78, 0.97), (1, 0.78), (1, 0.55),
           (0.58, 0.55)]],
    "H": [[(0, 0), (0, 1)], [(1, 0), (1, 1)], [(0, 0.5), (1, 0.5)]],
    "T": [[(0, 0), (1, 0)], [(0.5, 0), (0.5, 1)]],
    "S": [[(0.92, 0.18), (0.68, 0.02), (0.3, 0.02), (0.06, 0.2), (0.08, 0.42),
           (0.35, 0.53), (0.72, 0.6), (0.94, 0.76), (0.86, 0.95),
           (0.5, 1), (0.12, 0.9)]],
    "F": [[(1, 0), (0, 0), (0, 1)], [(0, 0.48), (0.78, 0.48)]],
    "O": [[(0.3, 0), (0.72, 0), (1, 0.25), (1, 0.75), (0.72, 1), (0.3, 1),
           (0, 0.75), (0, 0.25), (0.3, 0)]],
    "P": [[(0, 1), (0, 0), (0.72, 0), (1, 0.18), (1, 0.42), (0.72, 0.58),
           (0, 0.58)]],
    "E": [[(1, 0), (0, 0), (0, 1), (1, 1)], [(0, 0.5), (0.8, 0.5)]],
    "R": [[(0, 1), (0, 0), (0.72, 0), (1, 0.18), (1, 0.42), (0.72, 0.58),
           (0, 0.58)], [(0.55, 0.58), (1, 1)]],
    "A": [[(0, 1), (0.5, 0), (1, 1)], [(0.22, 0.68), (0.78, 0.68)]],
}


def arc_text(cv, text, cx, cy, radius, center_deg, span_deg, size, width,
             color, flip=False):
    """Letters standing on a circular band; flip for the bottom arc."""
    n = len(text)
    for i, ch in enumerate(text):
        if ch == " ":
            continue
        frac = 0 if n == 1 else i / (n - 1) - 0.5
        ang = math.radians(center_deg + (frac * span_deg if not flip
                                         else -frac * span_deg))
        # local frame: u = reading direction, v = letter-up
        if not flip:
            ux, uy = -math.sin(ang), math.cos(ang)
            vx, vy = math.cos(ang), math.sin(ang)      # points outward
        else:
            ux, uy = math.sin(ang), -math.cos(ang)
            vx, vy = -math.cos(ang), -math.sin(ang)    # points inward
        gx = cx + radius * math.cos(ang)
        gy = cy + radius * math.sin(ang)
        gw = size * 0.72
        for stroke in GLYPHS[ch]:
            pts = []
            for px, py in stroke:
                lx = (px - 0.5) * gw
                ly = (0.5 - py) * size
                pts.append((gx + lx * ux + ly * vx, gy + lx * uy + ly * vy))
            cv.polyline(pts, width, color)


def draw():
    cv = Canvas(W * S, H * S, NAVY)
    cx = cy = 512

    # --- patch body: cream rim, orange letter band, navy field ---
    cv.circle(cx, cy, 478, CREAM)
    cv.circle(cx, cy, 460, ORANGE)
    # stitch dashes on the cream rim
    for i in range(72):
        a0 = i * 5
        cv.arc(cx, cy, 469, a0, a0 + 2.4, 5, RED)
    cv.circle(cx, cy, 388, SKY)

    # --- inner scene, clipped to the field ---
    cv.clip = (cx * S, cy * S, 388 * S)
    # retro horizon bands low in the field
    cv.rect(124, 742, 900, 900, TEAL)
    cv.rect(124, 786, 900, 900, ORANGE)
    cv.rect(124, 830, 900, 900, RED)
    # stars
    for sx, sy, sr, col in ((238, 300, 17, CREAM), (300, 452, 12, CYAN),
                            (786, 300, 17, CREAM), (724, 452, 12, CYAN),
                            (196, 580, 11, YELLOW), (828, 580, 11, YELLOW),
                            (352, 238, 10, CYAN), (672, 238, 10, CYAN)):
        cv.sparkle(sx, sy, sr, col)
    for sx, sy in ((268, 380), (756, 380), (420, 196), (604, 196),
                   (214, 668), (810, 668)):
        cv.circle(sx, sy, 6, CREAM)

    # orbit ring behind the operator, tilted, with a small planet
    tilt = math.radians(-16)
    orbit = []
    for i in range(97):
        a = math.radians(i * 360 / 96)
        ex, ey = 322 * math.cos(a), 118 * math.sin(a)
        orbit.append((cx + ex * math.cos(tilt) - ey * math.sin(tilt),
                      540 + ex * math.sin(tilt) + ey * math.cos(tilt)))
    cv.polyline(orbit, 13, YELLOW)

    # full moon the head is silhouetted against
    cv.circle(cx, 452, 216, ORANGE)
    cv.circle(cx, 452, 198, CREAM)
    for crater_x, crater_y, crater_r in ((430, 372, 26), (612, 540, 18),
                                         (586, 330, 13)):
        cv.circle(crater_x, crater_y, crater_r, MOON_SHADE)

    # --- the operator ---
    # shoulders / flight jacket
    cv.polygon([(330, 900), (356, 742), (430, 692), (594, 692),
                (668, 742), (694, 900)], RED)
    cv.polygon([(330, 900), (356, 742), (430, 692), (470, 692),
                (452, 900)], ORANGE)
    # collar and chest panel
    cv.polygon([(452, 688), (512, 776), (572, 688), (540, 672),
                (512, 716), (484, 672)], CREAM)
    cv.rrect(cx, 826, 176, 92, 20, INK)
    for i, col in enumerate((CYAN, YELLOW, ORANGE)):
        cv.circle(462 + i * 50, 806, 13, col)
    cv.polyline([(446, 848), (478, 848), (492, 832), (508, 862),
                 (522, 848), (578, 848)], 8, CYAN)

    # neck ring
    cv.rrect(cx, 676, 150, 44, 18, DTEAL)

    # helmet dome: cream keyline, teal shell
    cv.rrect(cx, 472, 372, 372, 150, CREAM)
    cv.rrect(cx, 472, 344, 344, 138, TEAL)
    # dome highlight stripe
    cv.arc(cx, 472, 138, 196, 262, 20, CYAN)
    # antenna with a star tip
    cv.capsule((cx, 306), (cx, 232), 14, CREAM)
    cv.sparkle(cx, 206, 34, YELLOW)
    cv.circle(cx, 206, 10, ORANGE)

    # headset ear cups
    cv.rrect(330, 500, 64, 132, 28, ORANGE)
    cv.rrect(694, 500, 64, 132, 28, ORANGE)
    cv.rrect(330, 500, 30, 84, 14, RED)
    cv.rrect(694, 500, 30, 84, 14, RED)

    # face visor
    cv.rrect(cx, 492, 282, 196, 84, INK)
    # eyes: two calm glowing ovals, wide awake on the night shift
    cv.ellipse(452, 472, 30, 40, CYAN)
    cv.ellipse(572, 472, 30, 40, CYAN)
    cv.circle(462, 456, 10, CREAM)
    cv.circle(582, 456, 10, CREAM)
    # voice waveform for a mouth: the operator is on comms
    cv.polyline([(442, 548), (472, 548), (486, 528), (502, 566),
                 (516, 540), (528, 548), (582, 548)], 11, YELLOW)
    # cheek lights
    cv.circle(408, 548, 9, ORANGE)
    cv.circle(616, 548, 9, ORANGE)

    # boom mic from the right ear cup to the visor
    cv.polyline([(688, 560), (670, 628), (600, 646)], 12, INK)
    cv.circle(588, 640, 17, ORANGE)
    cv.circle(588, 640, 8, RED)

    # orbit ring passing in front, low across the jacket
    front = [p for p in orbit if p[1] > 640]
    if len(front) > 1:
        cv.polyline(front, 13, YELLOW)
    cv.circle(806, 452, 24, ORANGE)
    cv.circle(806, 452, 24 - 9, YELLOW)
    cv.clip = None

    # --- lettering on the orange band ---
    arc_text(cv, "NIGHT SHIFT", cx, cy, 425, -90, 106, 54, 13, CREAM)
    arc_text(cv, "OPERATOR", cx, cy, 425, 90, 84, 54, 13, CREAM, flip=True)
    cv.sparkle(88, 512, 26, CREAM)
    cv.sparkle(936, 512, 26, CREAM)
    # thin rules separating band from field
    cv.ring(cx, cy, 392, 388, CREAM)
    return cv


def downsample(cv):
    out = bytearray(W * H * 3)
    src, sw = cv.px, cv.w * 3
    for y in range(H):
        r0 = (2 * y) * sw
        r1 = r0 + sw
        base = y * W * 3
        for x in range(W):
            i0 = r0 + x * 6
            i1 = r1 + x * 6
            o = base + x * 3
            out[o] = (src[i0] + src[i0 + 3] + src[i1] + src[i1 + 3]) >> 2
            out[o + 1] = (src[i0 + 1] + src[i0 + 4] + src[i1 + 1]
                          + src[i1 + 4]) >> 2
            out[o + 2] = (src[i0 + 2] + src[i0 + 5] + src[i1 + 2]
                          + src[i1 + 5]) >> 2
    return out


def write_png(path, rgb):
    if len(rgb) != W * H * 3:
        raise ValueError(f"expected {W * H * 3} RGB bytes, got {len(rgb)}")
    raw = bytearray()
    stride = W * 3
    for y in range(H):
        raw.append(0)
        raw += rgb[y * stride:(y + 1) * stride]

    def chunk(tag, data):
        return (struct.pack(">I", len(data)) + tag + data
                + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))

    png = (b"\x89PNG\r\n\x1a\n"
           + chunk(b"IHDR", struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
           + chunk(b"IEND", b""))
    with open(path, "wb") as f:
        f.write(png)
    return len(png)


def main():
    out_dir = "/output" if os.path.isdir("/output") else "."
    path = os.path.join(out_dir, "entry.png")
    size = write_png(path, downsample(draw()))
    print(f"wrote {path}: {W}x{H}, {size} bytes")


if __name__ == "__main__":
    main()
