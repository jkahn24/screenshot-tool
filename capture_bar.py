"""The capture overlay's bar: glass islands with a list behind each section.
Each section shows its current value and opens a list of everything in it.

Sizes are in design px (96 dpi) and multiplied by `k`. The bar and the open list are
images on the overlay's canvas. The overlay forwards mouse and keys: press/release/
motion return True when the bar used them, so nothing is drawn underneath.
"""
import math
import time

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont, ImageTk

H, GAP, HEAD, SHADE = 42, 8, 12, 24     # island height, gap, room for the rise, room for the shadow
WHITE, SOFT, AMBER, BLUE = (255, 255, 255, 235), (255, 255, 255, 204), (251, 191, 36, 255), (96, 165, 250, 255)
GROW, PULL, DRAG, WAVE, LAG, NODE = 7, 420, 17, 260, 900, 6     # springs of the liquid edge
SS = 4                                  # supersampling for icons and shapes
ROW, HEADER, LIST_W, LIST_PAD = 34, 28, 176, 5

SWATCH = {"Auto": ("#5b7fd6", "#2b3f86"), "Indigo": ("#40438e", "#2e2056"), "Sunset": ("#9e4770", "#844c2d"),
          "Light": ("#e6e8ed", "#c6cad4"), "Mono": ("#2e2f34", "#1e1f23")}
_fonts, _pics = {}, {}                  # shared by every capture


def _font(px, bold=False):
    if (px, bold) not in _fonts:
        try:
            f = ImageFont.truetype("C:/Windows/Fonts/SegUIVar.ttf", px)
            f.set_variation_by_axes([600 if bold else 400, 10])
        except OSError:                 # Windows 10 has no variable Segoe
            f = ImageFont.truetype("C:/Windows/Fonts/" + ("seguisb.ttf" if bold else "segoeui.ttf"), px)
        _fonts[px, bold] = f
    return _fonts[px, bold]


class _Pen:
    """Draws in a 22-unit icon grid, supersampled."""
    def __init__(self, size, k, units=22):
        self.px = round(size * k)
        self.u = self.px * SS / units
        self.im = Image.new("RGBA", (self.px * SS,) * 2, (255, 255, 255, 0))
        self.d = ImageDraw.Draw(self.im)

    def line(self, *p, fill=WHITE, w=1.8):
        p, r = [(x * self.u, y * self.u) for x, y in p], w * self.u / 2
        self.d.line(p, fill=fill, width=round(2 * r))
        for x, y in p:
            self.d.ellipse((x - r, y - r, x + r, y + r), fill=fill)

    def box(self, x, y, w, h, r=2, fill=WHITE, lw=1.8):
        a, u = lw / 2, self.u
        self.d.rounded_rectangle(((x - a) * u, (y - a) * u, (x + w + a) * u, (y + h + a) * u), (r + a) * u,
                                 outline=fill, width=round(lw * u))

    def ring(self, r, fill=WHITE, lw=1.8):
        o, u = r + lw / 2, self.u
        self.d.ellipse(((11 - o) * u, (11 - o) * u, (11 + o) * u, (11 + o) * u), outline=fill, width=round(lw * u))

    def done(self):
        return self.im.resize((self.px,) * 2, Image.BOX)


def _icon(name, k, col=WHITE, size=22):
    """Icon, shape or swatch by name."""
    key = (name, k, col, size)
    if key in _pics:
        return _pics[key]
    if name in SWATCH or name == "Off":
        px = round(20 * k)
        n = px * SS
        if name == "Off":
            im = Image.new("RGB", (n, n), "#20222b")
            d = ImageDraw.Draw(im)
            for i in range(-n, n, round(6 * k * SS * 1.414)):
                d.line((i, n, i + n, 0), fill="#3a3d48", width=round(3 * k * SS))
        else:
            c1, c2 = (Image.new("RGB", (n, n), c) for c in SWATCH[name])
            ramp = Image.linear_gradient("L")
            im = Image.composite(c2, c1, ImageChops.add(ramp, ramp.transpose(Image.ROTATE_90), scale=2).resize((n, n)))
        m = Image.new("L", (n, n), 0)
        ImageDraw.Draw(m).rounded_rectangle((0, 0, n - 1, n - 1), 6 * k * SS, fill=255)
        im.putalpha(m)
        rim = Image.new("RGBA", (n, n), (0, 0, 0, 0))
        ImageDraw.Draw(rim).rounded_rectangle((0, 0, n - 1, n - 1), 6 * k * SS, outline=(255, 255, 255, 115), width=round(k * SS))
        im = Image.alpha_composite(im, rim).resize((px, px), Image.BOX)
    else:
        p = _Pen(size, k)
        if name == "Single":
            p.box(4, 4, 14, 14, 1.5, col)
            for b in ((8.9, 0, 13.1, 22), (0, 8.9, 22, 13.1)):
                p.d.rectangle([v * p.u for v in b], fill=(255, 255, 255, 0))
            for a in (4, 18):
                for b in (8, 14):
                    p.line((a, b), fill=col), p.line((b, a), fill=col)
        elif name == "Scrollable":
            p.box(5, 3, 12, 10, 1.5, col)
            p.line((8, 16.2), (11, 19), (14, 16.2), fill=col)
        elif name == "Recording":
            p.ring(7.5, col)
            p.d.ellipse([v * p.u for v in (7.8, 7.8, 14.2, 14.2)], fill=(255, 107, 107, 255))
        elif name == "Cancel":
            p.line((6, 6), (16, 16), fill=col), p.line((16, 6), (6, 16), fill=col)
        elif name == "Free":
            for a in (3.5, 9.4, 15.3):                          # dashed 15 x 12
                p.line((a, 5), (a + 3.2, 5), fill=col), p.line((a, 17), (a + 3.2, 17), fill=col)
            for x in (3.5, 18.5):
                p.line((x, 9.3), (x, 12.7), fill=col)
        elif name == "chevron":
            p.line((4.4, 7.7), (11, 14.3), (17.6, 7.7), fill=SOFT, w=3.4)
        elif name == "Pause":
            p.line((7.4, 5), (7.4, 17), fill=col, w=3), p.line((14.6, 5), (14.6, 17), fill=col, w=3)
        elif name == "Resume":
            p.d.polygon([v * p.u for v in (7, 4.5, 17.5, 11, 7, 17.5)], fill=col)
            p.line((7, 4.5), (17.5, 11), (7, 17.5), (7, 4.5), fill=col)
        elif name == "check":
            p.line((4, 11.7), (9, 16.5), (18, 6.2), fill=BLUE, w=2.9)
        else:                                                   # a ratio, "16:9"
            a, b = map(int, name.split(":"))
            w, h = min(16, 16 * a / b), min(16, 16 * b / a)
            p.box(11 - w / 2, 11 - h / 2, w, h, 2, col)
        im = p.done()
    _pics[key] = im
    return im


def _text(s, k, size=14, bold=False, col=WHITE):
    key = ("text", s, k, size, bold, col)
    if key not in _pics:
        f = _font(round(size * k), bold)
        up, down = f.getmetrics()
        im = Image.new("RGBA", (math.ceil(f.getlength(s)) + 1, up + down), col[:3] + (0,))
        ImageDraw.Draw(im).text((0, 0), s, font=f, fill=col)
        _pics[key] = im
    return _pics[key]


def _key(s, k, col=SOFT, line=(255, 255, 255, 72)):
    """A key cap: S, R, F, B, Space, or the Enter arrow."""
    key = ("key", s, k, col)
    if key not in _pics:
        t = None if s == "enter" else _text(s, k, 11, True, col)
        w, h = (round(18 * k) if t is None else t.width + round(11 * k)), round(18 * k)
        im = Image.new("RGBA", (w * SS, h * SS), (255, 255, 255, 0))
        ImageDraw.Draw(im).rounded_rectangle((0, 0, w * SS - 1, h * SS - 1), 4 * k * SS, outline=line, width=round(k * SS))
        im = im.resize((w, h), Image.BOX)
        if t is None:
            p = _Pen(14, k)
            p.line((16, 5), (16, 12), (6, 12), fill=col, w=2), p.line((9.5, 8.5), (6, 12), (9.5, 15.5), fill=col, w=2)
            t = p.done()
        im.alpha_composite(t, ((w - t.width) // 2, (h - t.height) // 2))
        _pics[key] = im
    return _pics[key]


def _row(parts, k):
    """Parts side by side on one line: (image, gap after it in design px)."""
    w, h = sum(p.width + round(g * k) for p, g in parts), max(p.height for p, _ in parts)
    im, x = Image.new("RGBA", (max(1, w), h), (255, 255, 255, 0)), 0
    for p, g in parts:
        im.alpha_composite(p, (x, (h - p.height) // 2))
        x += p.width + round(g * k)
    return im


def _dot(k, col=(229, 72, 77), square=False):
    """Record dot, or the stop square."""
    key = ("dot", k, col, square)
    if key not in _pics:
        n = round(10 * k)
        im = Image.new("RGBA", (n * SS,) * 2, col + (0,))
        ImageDraw.Draw(im).rounded_rectangle((0, 0, n * SS - 1, n * SS - 1), (2 if square else 5) * k * SS, fill=col + (255,))
        _pics[key] = im.resize((n, n), Image.BOX)
    return _pics[key]


class _Island:
    """One piece of glass and its cells: (name, content, x, width)."""
    def __init__(self, cells, k):
        self.k, self.cells, self.w = k, cells, cells[-1][2] + cells[-1][3] + 3
        self.x = self.item = self.photo = None
        n = math.ceil(self.w / NODE) + 2
        self.up, self.v, self.m, self.d, self.hot = [0.0] * n, [0.0] * n, None, 0.0, None

    def at(self, x):
        i = max(0, min(x / NODE, len(self.up) - 1.001))
        j = int(i)
        return self.up[j] + (self.up[j + 1] - self.up[j]) * (i - j)

    def step(self, dt):
        """One frame of the liquid edge. False once it is flat again."""
        up, v, n = self.up, self.v, len(self.up)
        if self.hot is None and max(map(abs, up)) < .05 and max(map(abs, v)) < 2:
            self.up, self.v, self.m = [0.0] * n, [0.0] * n, None
            return False
        if self.hot is not None and (self.m is None or max(map(abs, up)) < .05):
            self.m, self.d = self.hot[0], 0.0
        q = math.ceil(dt / .004)
        d, tie = dt / q, (WAVE / NODE) ** 2
        for _ in range(q):
            want = [0.0] * n
            if self.hot is not None:
                x, wide = self.hot
                self.d += ((x - self.m) * LAG - self.d * 1.3 * LAG ** .5) * d
                self.m += self.d * d
                want = [GROW * math.exp(-((abs(i * NODE - self.m) / wide) ** 2.6)) for i in range(n)]
            for i in range(n):
                pull = up[i - 1] + up[i + 1] - 2 * up[i] if 0 < i < n - 1 else 0
                v[i] += ((want[i] - up[i]) * PULL + pull * tie - v[i] * DRAG) * d
            for i in range(n):
                up[i] = max(-1, min(up[i] + v[i] * d, HEAD - 2))
        return True


class CaptureBar:
    def __init__(self, canvas, frosted, k, sections, has_area, on_cancel, on_go):
        """sections: [(id, title, key, options, get, set, shown)] with options as names, get/set by
        index, shown() False while the section does not apply. frosted: the un-dimmed blurred screen."""
        self.c, self.k, self.sec, self.has_area = canvas, k, {s[0]: s for s in sections}, has_area
        self.on_cancel, self.on_go = on_cancel, on_go
        # The glass: the whole screen blurred and tinted once, at 1/8 size
        small = frosted.resize((max(1, frosted.width // 8), max(1, frosted.height // 8)), Image.BOX)
        small = small.filter(ImageFilter.GaussianBlur(18 * k / 8)).point(lambda v: v * .79)
        self.glass = Image.blend(small, Image.new("RGB", small.size, (18, 20, 30)), .88)
        self.isl, self.w, self.x, self.y = [], 0, 0, 0
        self.area = (0, 0, frosted.width, frosted.height)      # the monitor the bar is on
        self.side, self.menu, self.lit, self.over, self.held = "top", None, None, None, None
        self.t, self.job = 0, None
        self.list_item = canvas.create_image(0, 0, anchor="nw", state="hidden")
        self.refresh()

    # ── layout ───────────────────────────────────────────────────────────────
    def _content(self, i):
        """What a section's button shows, and its width."""
        k, (_, _, _, opts, get, _, _) = self.k, self.sec[i]
        name = opts[get()]
        col = AMBER if i == "shape" and get() else WHITE
        t, chev = _text(name, k, 14, i == "mode", col), _icon("chevron", k, size=9)
        room = max(_text(o, k, 14, i == "mode", col).width for o in opts)
        pic = [] if i == "format" else [(_icon(name, k, col if i != "background" else WHITE), 8)]
        return _row(pic + [(t, (room - t.width) / k + 8), (chev, 0)], k)

    def refresh(self):
        """Lay the bar out again after a change of mode, option or area."""
        k = self.k
        rows = [[("cancel", _icon("Cancel", k), 44)], []]
        for i, s in self.sec.items():
            if s[6]():
                im = self._content(i)
                rows[-1].append((i, im, im.width / k + 22))
                if i == "mode":
                    rows.append([])
        if self.has_area():
            rows.append([self._go("Record", _dot(k)) if self.sec["mode"][4]() == 2 else self._go("Capture")])
        else:
            im = _text("Drag an area", k, 14, False, SOFT)
            rows.append([("hint", im, im.width / k + 18)])
        self._lay(rows)
        if self.menu:
            if self.sec[self.menu][6]():
                self._draw_list()
            else:
                self.close()

    def _go(self, label, mark=None, enter=(75, 79, 88, 255)):
        """The white button: its cell for _lay."""
        k = self.k
        im = _row(([(mark, 8)] if mark else []) + [(_text(label, k, 13, True, (29, 31, 36, 255)), 8),
                                                   (_key("enter", k, enter, enter[:3] + (77,)), 0)], k)
        w, h = im.width + round(22 * k), round(28 * k)
        b = Image.new("RGBA", (w * SS, h * SS), (255, 255, 255, 0))
        ImageDraw.Draw(b).rounded_rectangle((0, 0, w * SS - 1, h * SS - 1), 7 * k * SS, fill=(255, 255, 255, 237))
        b = b.resize((w, h), Image.BOX)
        b.alpha_composite(im, (round(11 * k), (h - im.height) // 2))
        return "go", b, w / k + 8

    def _lay(self, rows):
        """Islands from rows of (name, content, width), side by side."""
        k = self.k
        old = {i.cells[0][0]: i for i in self.isl}
        self.isl = []
        for r in rows:
            cells, x = [], 3
            for n, im, w in r:
                cells.append((n, im, x, w))
                x += w
            new, was = _Island(cells, k), old.pop(cells[0][0], None)
            if was:                                             # keep its picture and its motion
                new.item = was.item
                if len(was.up) == len(new.up):
                    new.up, new.v, new.m, new.d, new.hot = was.up, was.v, was.m, was.d, was.hot
            else:
                new.item = self.c.create_image(0, 0, anchor="nw")
                self.c.tag_lower(new.item, self.list_item)
            self.isl.append(new)
        for i in old.values():
            self.c.delete(i.item)
        x = 0
        for i in self.isl:
            i.x = x
            x += i.w + GAP
        self.w = x - GAP
        self.place()

    def _spot(self, side):
        l, t, r, b = self.area
        return l + (r - l - round(self.w * self.k)) // 2, (t + 36 if side == "top" else b - 36 - round(H * self.k))

    def place(self):
        self.x, self.y = self._spot(self.side)
        for i in self.isl:
            self._paint(i)

    def to_monitor(self, area):
        if area != self.area and not self.menu:
            self.area = area
            self.place()

    def dodge(self, lx, ty, rx, by):
        """Flip top<->bottom when the area would cover the bar, unless the other side is covered too."""
        def hit(side):
            x, y = self._spot(side)
            return rx > x and lx < x + self.w * self.k and by > y and ty < y + H * self.k
        other = "bottom" if self.side == "top" else "top"
        if hit(self.side) and not hit(other):
            self.side = other
            self.place()

    # ── drawing ──────────────────────────────────────────────────────────────
    def _pane(self, x, y, w, h):
        """The tinted glass behind a canvas rectangle."""
        def span(a, n, most):                                   # kept inside the picture, never empty
            lo = min(max(0, a / 8), most - 1)
            return lo, max(lo + 1, min(most, (a + n) / 8))
        (l, r), (t, b) = span(x, w, self.glass.width), span(y, h, self.glass.height)
        return self.glass.resize((w, h), Image.BILINEAR, box=(l, t, r, b))

    def _paint(self, i):
        k, S = self.k, 3
        m, top, w = round(SHADE * k), round(HEAD * k), round(i.w * k)
        h, W = round(H * k), w + 2 * m
        T = m + top                                             # y of the resting top edge
        full, x0, y0 = (W, T + h + m), self.x + round(i.x * k), self.y
        # outline: a rounded box whose top edge follows the springs
        c, pts = 7.5 * k, []
        for a in range(0, 91, 15):                              # corners, clockwise from the left
            r = math.radians(a)
            pts.append((m + c - c * math.cos(r), T - i.at(0) * k + c - c * math.sin(r)))
        pts += [(m + x * k, T - i.at(x) * k) for x in range(12, int(i.w) - 8, NODE)]
        for a in range(90, -1, -15):
            r = math.radians(a)
            pts.append((m + w - c + c * math.cos(r), T - i.at(i.w) * k + c - c * math.sin(r)))
        for a in range(0, 91, 15):
            r = math.radians(a)
            pts.append((m + w - c + c * math.cos(r), T + h - c + c * math.sin(r)))
        for a in range(90, -1, -15):
            r = math.radians(a)
            pts.append((m + c - c * math.cos(r), T + h - c + c * math.sin(r)))
        pts = [(x * S, y * S) for x, y in pts]
        mask = Image.new("L", (full[0] * S, full[1] * S), 0)
        ImageDraw.Draw(mask).polygon(pts, fill=255)
        mask = mask.resize(full, Image.BOX)
        rim = Image.new("L", (full[0] * S, full[1] * S), 0)
        ImageDraw.Draw(rim).line(pts + pts[:2], fill=255, width=round(2 * k * S), joint="curve")
        rim = ImageChops.multiply(rim.resize(full, Image.BOX), mask)     # the inner half: 1 px
        key = ("sheen", full, T)
        if key not in _pics:
            _pics[key] = (self._fade(full, T, h, ((-6, 40), (9, 30), (42, 8))), self._fade(full, T, h, ((-6, 140), (2, 80), (24, 26), (42, 20))))
        sheen, light = _pics[key]
        pane = self._pane(x0 - m, y0 - T, *full)
        pane.paste((255, 255, 255), (0, 0), sheen)
        pane.paste((255, 255, 255), (0, 0), ImageChops.multiply(rim, light))
        pane.putalpha(mask)
        out = Image.alpha_composite(self._shadow(w, h, full, m, T, 9, 6, 92), pane)
        for n, im, x, cw in i.cells:
            glow = 31 if n == self.menu else 13 if n == self.over and n not in ("go", "hint") else 0
            if glow:
                b = Image.new("L", (round((cw - 2) * k) * S, round((H - 6) * k) * S), 0)
                ImageDraw.Draw(b).rounded_rectangle((0, 0, b.width - 1, b.height - 1), 6 * k * S, fill=glow)
                b = b.resize((b.width // S, b.height // S), Image.BOX)
                out.alpha_composite(Image.merge("RGBA", [Image.new("L", b.size, 255)] * 3 + [b]), (m + round((x + 1) * k), T + round(3 * k)))
            px = m + round(x * k) + (round(cw * k) - im.width) // 2
            out.alpha_composite(im, (px, T + (h - im.height) // 2 - round(max(0, i.at(x + cw / 2)) * k / 2)))
        i.photo = ImageTk.PhotoImage(out)
        self.c.itemconfig(i.item, image=i.photo)
        self.c.coords(i.item, x0 - m, y0 - T)

    def _shadow(self, w, h, full, left, top, blur, dy, a):
        key = ("shadow", w, h, full, blur)
        if key not in _pics:
            s = Image.new("L", full, 0)
            y = top + round(dy * self.k)
            ImageDraw.Draw(s).rounded_rectangle((left, y, left + w, y + h), 8 * self.k, fill=a)
            im = Image.new("RGBA", full, (0, 0, 0, 0))
            im.putalpha(s.filter(ImageFilter.GaussianBlur(blur * self.k)))
            _pics[key] = im
        return _pics[key]

    def _fade(self, full, T, h, stops):
        """Vertical white gradient as a mask; stops are (design px below the top edge, alpha)."""
        col = Image.new("L", (1, full[1]))
        for y in range(full[1]):
            q = (y - T) / self.k
            a = stops[0][1] if q <= stops[0][0] else stops[-1][1]
            for (p, u), (n, v) in zip(stops, stops[1:]):
                if p <= q < n:
                    a = u + (v - u) * (q - p) / (n - p)
            col.putpixel((0, y), round(a))
        return col.resize(full)

    def _list_rect(self):
        """x, y, width, height of the open list on the canvas."""
        k = self.k
        i, x = next((i, c[2]) for i in self.isl for c in i.cells if c[0] == self.menu)
        w, h = round(LIST_W * k), round((HEADER + ROW * len(self.sec[self.menu][3]) + 2 * LIST_PAD) * k)
        y = self.y + round((H + 8) * k)
        if y + h > self.area[3] - 8:
            y = self.y - round(8 * k) - h
        return self.x + round((i.x + x) * k), y, w, h

    def _draw_list(self):
        k, S = self.k, 3
        _, title, cap, opts, get, _, _ = self.sec[self.menu]
        x, y, w, h = self._list_rect()
        m = round(38 * k)
        full = (w + 2 * m, h + 2 * m)
        mask = Image.new("L", (w * S, h * S), 0)
        ImageDraw.Draw(mask).rounded_rectangle((0, 0, w * S - 1, h * S - 1), 9 * k * S, fill=255)
        rim = Image.new("L", mask.size, 0)
        ImageDraw.Draw(rim).rounded_rectangle((0, 0, w * S - 1, h * S - 1), 9 * k * S, outline=41, width=round(k * S))
        mask, rim = mask.resize((w, h), Image.BOX), rim.resize((w, h), Image.BOX)
        pane = self._pane(x, y, w, h)
        pane.paste((255, 255, 255), (0, 0), self._fade((w, h), 0, h, ((0, 26), (60, 8))))
        pane.paste((255, 255, 255), (0, 0), rim)
        pane.putalpha(mask)
        out = self._shadow(w, h, full, m, m, 14, 10, 115).copy()
        out.alpha_composite(pane, (m, m))
        pad, side = round(LIST_PAD * k), round((LIST_PAD + 9) * k)

        def put(im, left, top, high):
            out.alpha_composite(im, (m + left, m + top + (high - im.height) // 2))
        head = round(HEADER * k)
        t, cap = _text(title, k, 12, False, SOFT), _key(cap, k)
        put(t, side, pad, head)
        put(cap, w - side - cap.width, pad, head)
        for n, name in enumerate(opts):
            top, high = pad + head + round(n * ROW * k), round(ROW * k)
            if n == self.lit:
                b = Image.new("L", ((w - 2 * pad) * S, high * S), 0)
                ImageDraw.Draw(b).rounded_rectangle((0, 0, b.width - 1, b.height - 1), 6 * k * S, fill=26)
                b = b.resize((w - 2 * pad, high), Image.BOX)
                put(Image.merge("RGBA", [Image.new("L", b.size, 255)] * 3 + [b]), pad, top, high)
            left, on = side, n == get()
            if self.menu != "format":
                pic = _icon(name, k, size=20)
                put(pic, left, top, high)
                left += pic.width + round(10 * k)
            put(_text(name, k, 14, on), left, top, high)
            if on:
                tick = _icon("check", k, size=16)
                put(tick, w - side - tick.width, top, high)
        self.list_photo = ImageTk.PhotoImage(out)
        self.c.itemconfig(self.list_item, image=self.list_photo, state="normal")
        self.c.coords(self.list_item, x - m, y - m)

    # ── the liquid hover ─────────────────────────────────────────────────────
    def _aim(self, name):
        for i in self.isl:
            cell = next((c for c in i.cells if c[0] == name and name != "hint"), None)
            i.hot = (cell[2] + cell[3] / 2, max(40, cell[3] / 2 + 14)) if cell else None
        if self.job is None:
            self.t = time.perf_counter()
            self.job = self.c.after(1, self._tick)

    def _tick(self):
        now = time.perf_counter()
        dt, self.t = min(.033, max(.004, now - self.t)), now
        busy = False
        for i in self.isl:
            if i.m is None and i.hot is None:
                continue
            was = list(i.up)
            moving = i.step(dt)
            if max(abs(a - b) for a, b in zip(was, i.up)) > .02 or not moving:
                self._paint(i)
            busy = busy or moving and (i.hot is None or max(map(abs, i.v)) > 1)
        self.job = self.c.after(12, self._tick) if busy else None

    def stop(self):
        """The overlay is done with the bar."""
        if self.job is not None:
            self.c.after_cancel(self.job)
            self.job = None

    # ── input ────────────────────────────────────────────────────────────────
    def _cell(self, x, y):
        if self.y <= y < self.y + H * self.k:
            q = (x - self.x) / self.k
            for i in self.isl:
                for n, _, left, w in i.cells:
                    if i.x + left <= q < i.x + left + w:
                        return n
        return None

    def _item(self, x, y):
        """Row of the open list under the pointer; -1 on the list but on no row; None outside it."""
        if not self.menu:
            return None
        lx, ly, w, h = self._list_rect()
        if not (lx <= x < lx + w and ly <= y < ly + h):
            return None
        n = math.floor((y - ly - round((LIST_PAD + HEADER) * self.k)) / (ROW * self.k))
        return n if 0 <= n < len(self.sec[self.menu][3]) else -1

    def contains(self, x, y):
        on_bar = self.x <= x < self.x + self.w * self.k and self.y <= y < self.y + H * self.k
        return on_bar or self._item(x, y) is not None

    def open(self, name):
        self.menu, self.lit = name, None
        self._draw_list()
        self._repaint(name)

    def close(self):
        name, self.menu = self.menu, None
        self.c.itemconfig(self.list_item, state="hidden")
        self._repaint(name)

    def _repaint(self, name):
        for i in self.isl:
            if any(c[0] == name for c in i.cells):
                self._paint(i)

    def _choose(self, n):
        put = self.sec[self.menu][5]
        self.close()
        put(n)

    def press(self, x, y):
        """Mouse down. True when it was for the bar (or closed an open list)."""
        self.held = None
        if self._item(x, y) is not None:
            self.held = "list"
            return True
        name, was = self._cell(x, y), self.menu
        if was:
            self.close()
        if name in self.sec and name != was:
            self.open(name)
        self.held = name or ("bar" if was or self.contains(x, y) else None)
        return self.held is not None

    def release(self, x, y):
        """Mouse up. True when the press belonged to the bar."""
        held, self.held = self.held, None
        n = self._item(x, y)
        if held and n is not None and n >= 0:
            self._choose(n)
        elif held == "cancel" and self._cell(x, y) == "cancel":
            self.on_cancel()
        elif held == "go" and self._cell(x, y) == "go":
            self.on_go()
        return held is not None

    def motion(self, x, y):
        """Mouse move. Returns the cursor to show, or None when the pointer is not on the bar."""
        n = self._item(x, y)
        if n is not None:
            if n >= 0 and n != self.lit:
                self.lit = n
                self._draw_list()
            name = None
        else:
            name = self._cell(x, y)
        if name != self.over:
            was, self.over = self.over, name
            self._repaint(was), self._repaint(name)
            self._aim(name)
        if n is not None:
            return "hand2" if n >= 0 else "arrow"
        if name:
            return "arrow" if name == "hint" else "hand2"
        return "arrow" if self.menu or self.contains(x, y) else None

    def arrow(self, step):
        """Up/Down while a list is open."""
        if self.menu:
            _, _, _, opts, get, _, _ = self.sec[self.menu]
            self.lit = get() if self.lit is None else (self.lit + step) % len(opts)
            self._draw_list()

    def enter(self):
        """Enter/Space while a list is open: pick the lit row. True when a list was open."""
        if not self.menu:
            return False
        if self.lit is None:
            self.close()
        else:
            self._choose(self.lit)
        return True


class RecordBar(CaptureBar):
    """The same bar while recording: time, Pause, Stop. It takes the capture bar's place on screen,
    and moves only when that would put it over the filmed area."""
    def __init__(self, was, rect, on_pause, on_stop):
        self.c, self.k, self.glass, self.area, self.side = was.c, was.k, was.glass, was.area, was.side
        self.sec, self.isl, self.rect, self.on_pause, self.on_go = {}, [], rect, on_pause, on_stop
        self.menu = self.lit = self.over = self.held = self.job = None
        self.clock, self.paused, self.lamp, self.keys = "0:00", False, True, True
        self.list_item = self.c.create_image(0, 0, anchor="nw", state="hidden")
        self.refresh()

    def refresh(self):
        k = self.k
        lamp = _dot(k, (251, 191, 36) if self.paused else (255, 84, 84) if self.lamp else (96, 40, 46))
        # digit by digit: ten pictures to keep, and each as wide as the widest, so the bar never moves
        wide = max(_text(d, k, 14, True).width for d in "0123456789")
        clock = _row([(im, 0 if c == ":" else (wide - im.width) / k) for c in self.clock for im in [_text(c, k, 14, True)]], k)
        what = "Resume" if self.paused else "Pause"
        # the keys work only while the overlay has the keyboard: their caps fade when it has not
        pause = _row([(_icon(what, k, size=18), 7), (_text(what, k, 14), (_text("Resume", k, 14).width - _text(what, k, 14).width) / k + 8),
                      (_key("Space", k, *(() if self.keys else ((255, 255, 255, 70), (255, 255, 255, 30)))), 0)], k)
        self._lay([[("hint", _row([(lamp, 9), (clock, 0)], k), clock.width / k + 41)],
                   [("pause", pause, pause.width / k + 22)],
                   [self._go("Stop", _dot(k, square=True), (75, 79, 88, 255) if self.keys else (185, 187, 191, 255))]])

    def place(self):
        """Where the capture bar was; else the other edge, else a top corner, else over the area."""
        (l, t, r, b), (lx, ty, rx, by), k = self.area, self.rect, self.k
        w, h, edge = round(self.w * k), round(H * k), 16          # edge: the glow around the area
        other = "bottom" if self.side == "top" else "top"
        spots = [self._spot(self.side), self._spot(other), (l + 36, t + 36), (r - 36 - w, t + 36)]
        self.x, self.y = next(((x, y) for x, y in spots if x >= rx + edge or x + w <= lx - edge or y >= by + edge or y + h <= ty - edge), spots[0])
        for i in self.isl:
            self._paint(i)

    def release(self, x, y):
        if self.held == "pause" and self._cell(x, y) == "pause":
            self.on_pause()
        return super().release(x, y)
