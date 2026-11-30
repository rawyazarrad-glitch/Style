#!/usr/bin/env python3
"""style: Arabic-first video effects for Reels, TikTok and Shorts.

Usage:
  style.py EFFECT input.mp4 output.mp4 [--start S] [--end E] [--text T] [--opt key=value ...]
  style.py --plan plan.json input.mp4 output.mp4
  style.py --plan plan.json input.mp4 check.png --still 2.0,4.5      (check frames, fast)
  style.py --list
"""
import argparse, json, math, os, subprocess, sys
import numpy as np, cv2
from PIL import Image, ImageDraw, ImageFont, ImageFilter

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FONTS, MODELS = os.path.join(ROOT, 'fonts'), os.path.join(ROOT, 'models')

# ---------------------------------------------------------------- palette
CREAM, BROWN, GOLD, DGOLD, ESPRESSO = (244, 236, 225), (78, 46, 32), (217, 183, 126), (176, 128, 62), (24, 16, 12)

BRIGHT = {'pink': (255, 79, 163), 'rose': (255, 79, 163), 'روز': (255, 79, 163), 'وردي': (255, 79, 163),
          'purple': (168, 98, 255), 'mauve': (168, 98, 255), 'موف': (168, 98, 255), 'بنفسجي': (168, 98, 255),
          'yellow': (255, 210, 0), 'أصفر': (255, 210, 0), 'اصفر': (255, 210, 0),
          'green': (38, 214, 120), 'أخضر': (38, 214, 120), 'اخضر': (38, 214, 120),
          'blue': (30, 144, 255), 'أزرق': (30, 144, 255), 'ازرق': (30, 144, 255),
          'gold': (217, 183, 126), 'ذهبي': (217, 183, 126), 'red': (232, 44, 60), 'أحمر': (232, 44, 60), 'احمر': (232, 44, 60),
          'white': (255, 255, 255), 'أبيض': (255, 255, 255), 'black': (20, 20, 20), 'أسود': (20, 20, 20)}
RAINBOW = ['pink', 'yellow', 'green', 'blue', 'purple']

def hexcol(s, default):
    if not s: return default
    if str(s).strip().lower() in BRIGHT: return BRIGHT[str(s).strip().lower()]
    s = s.lstrip('#')
    return tuple(int(s[i:i + 2], 16) for i in (0, 2, 4)) if len(s) == 6 else default

# ---------------------------------------------------------------- maths
def clamp(x, a=0.0, b=1.0): return max(a, min(b, x))
def ease_out(t): t = clamp(t); return 1 - (1 - t) ** 3
def ease_inout(t): t = clamp(t); return t * t * (3 - 2 * t)
def back_out(t, s=1.6): t = clamp(t) - 1; return 1 + t * t * ((s + 1) * t + s)

# ---------------------------------------------------------------- fonts & text
FONT_FILES = {'cairo': 'Cairo.ttf', 'kufi': 'ReemKufi.ttf', 'amiri': 'Amiri-Bold.ttf', 'amiri-reg': 'Amiri-Regular.ttf',
              'ruqaa': 'ArefRuqaa-Bold.ttf', 'inter': 'Inter.ttf', 'serif-it': 'PlayfairDisplay-Italic.ttf', 'serif': 'PlayfairDisplay.ttf',
              'marker': 'PermanentMarker-Regular.ttf', 'anton': 'Anton-Regular.ttf'}
_fc = {}
def font(name, size, weight=None):
    k = (name, int(size), weight)
    if k not in _fc:
        f = ImageFont.truetype(os.path.join(FONTS, FONT_FILES[name]), max(4, int(size)))
        if weight is not None:
            try:
                vals = []
                for a in f.get_variation_axes():
                    nm = a['name'].decode() if isinstance(a['name'], bytes) else str(a['name'])
                    vals.append(clamp(weight, a['minimum'], a['maximum']) if nm.lower().startswith('weight') else a['default'])
                f.set_variation_by_axes(vals)
            except Exception: pass
        _fc[k] = f
    return _fc[k]

def is_ar(s): return any('؀' <= ch <= 'ۿ' or 'ݐ' <= ch <= 'ݿ' for ch in s)
def tkw(s):
    return dict(direction='rtl', language='ar') if is_ar(s) else {}
def text_w(f, s): return f.getlength(s, **tkw(s))

def fit_font(name, s, max_w, size, weight=None, min_size=20):
    while size > min_size and text_w(font(name, size, weight), s) > max_w: size -= 2
    return font(name, size, weight)

def text_mask(s, f, pad=0, stroke=0):
    """Tight L-mode mask of a string (Arabic shaped right-to-left)."""
    kw = tkw(s)
    l, t, r, b = f.getbbox(s, stroke_width=stroke, **kw)
    w, h = int(r - l) + 2 * pad + 2, int(b - t) + 2 * pad + 2
    m = Image.new('L', (w, h), 0)
    ImageDraw.Draw(m).text((pad - l + 1, pad - t + 1), s, font=f, fill=255, stroke_width=stroke, stroke_fill=255, **kw)
    return m

def text_masks(s, f, pad, stroke):
    """Fill mask and outline mask of the same string on one shared canvas."""
    kw = tkw(s)
    l, t, r, b = f.getbbox(s, stroke_width=stroke, **kw)
    w, h = int(r - l) + 2 * pad + 2, int(b - t) + 2 * pad + 2
    fm, sm = Image.new('L', (w, h), 0), Image.new('L', (w, h), 0)
    ImageDraw.Draw(fm).text((pad - l + 1, pad - t + 1), s, font=f, fill=255, **kw)
    ImageDraw.Draw(sm).text((pad - l + 1, pad - t + 1), s, font=f, fill=255, stroke_width=stroke, stroke_fill=255, **kw)
    return fm, sm

def solid(mask, color, alpha=1.0):
    im = Image.new('RGBA', mask.size, tuple(color) + (0,))
    im.putalpha(mask.point(lambda v: int(v * alpha)))
    return im

def blur_rgba(im, r):
    a = np.asarray(im, np.float32); k = int(r * 3) | 1
    return Image.fromarray(np.clip(cv2.GaussianBlur(a, (k, k), r), 0, 255).astype(np.uint8), 'RGBA')

# ---------------------------------------------------------------- compositing on float frames
def _region(H, W, h, w, cx, cy):
    x0, y0 = int(round(cx - w / 2)), int(round(cy - h / 2))
    xa, ya, xb, yb = max(0, x0), max(0, y0), min(W, x0 + w), min(H, y0 + h)
    if xa >= xb or ya >= yb: return None
    return (slice(ya, yb), slice(xa, xb)), (slice(ya - y0, yb - y0), slice(xa - x0, xb - x0))

def paste(dst, rgba, cx, cy, alpha=1.0):
    """Alpha-blend an RGBA image centred at (cx, cy) onto a float HxWx3 frame."""
    if alpha <= 0.002: return
    arr = np.asarray(rgba, np.float32); h, w = arr.shape[:2]
    reg = _region(dst.shape[0], dst.shape[1], h, w, cx, cy)
    if not reg: return
    d, s = reg; a = arr[s][..., 3:4] / 255.0 * alpha
    dst[d] = dst[d] * (1 - a) + arr[s][..., :3] * a

def add_light(dst, rgba, cx, cy, gain=1.0):
    """Additive (light) blend: glows, neon, shines."""
    if gain <= 0.002: return
    arr = np.asarray(rgba, np.float32); h, w = arr.shape[:2]
    reg = _region(dst.shape[0], dst.shape[1], h, w, cx, cy)
    if not reg: return
    d, s = reg
    dst[d] = np.minimum(255, dst[d] + arr[s][..., :3] * (arr[s][..., 3:4] / 255.0) * gain)

def grade(img, kind, k=1.0):
    if k <= 0: return img
    g = img.copy()
    if kind == 'warm':
        g = g * np.array([1.06, 1.0, 0.88], np.float32) + np.array([8, 3, -4], np.float32)
        g = (g - 128) * 1.08 + 128
    elif kind == 'bw':
        y = g @ np.array([0.299, 0.587, 0.114], np.float32)
        y = np.clip((y - 128) * 1.25 + 128, 0, 255); g = np.repeat(y[..., None], 3, 2)
    elif kind == 'dark':
        g = g * 0.3 + np.array([10, 5, 2], np.float32)
    g = np.clip(g, 0, 255)
    return img * (1 - k) + g * k

def vignette(H, W, strength=0.45):
    y, x = np.ogrid[:H, :W]
    r = np.sqrt(((x - W / 2) / (W * 0.62)) ** 2 + ((y - H * 0.45) / (H * 0.62)) ** 2)
    return (1 - strength * np.clip(r - 0.35, 0, 1) ** 1.4)[..., None].astype(np.float32)

# ---------------------------------------------------------------- vision: face + person mask
class Vision:
    def __init__(self, W, H):
        self.W, self.H = W, H
        self.sw = 360; self.sh = int(round(H * self.sw / W))
        self.det = cv2.FaceDetectorYN.create(os.path.join(MODELS, 'yunet.onnx'), '', (self.sw, self.sh), 0.6)
        from mediapipe.tasks.python import BaseOptions, vision as mpv
        import mediapipe as mp
        self.mp = mp
        self.seg = mpv.ImageSegmenter.create_from_options(mpv.ImageSegmenterOptions(
            base_options=BaseOptions(model_asset_path=os.path.join(MODELS, 'selfie_segmenter.tflite')),
            running_mode=mpv.RunningMode.VIDEO, output_confidence_masks=True, output_category_mask=False))
        self.ts = 0; self.face = None; self.mask = None

    def update(self, frame_u8):
        small = cv2.resize(frame_u8, (self.sw, self.sh), interpolation=cv2.INTER_AREA)
        _, faces = self.det.detect(cv2.cvtColor(small, cv2.COLOR_RGB2BGR))
        if faces is not None and len(faces):
            f = max(faces, key=lambda r: r[2] * r[3])[:4] * (self.W / self.sw)
            self.face = f if self.face is None else self.face * 0.6 + f * 0.4
        elif self.face is None:
            self.face = np.array([self.W * 0.35, self.H * 0.22, self.W * 0.3, self.H * 0.17], np.float32)
        segin = cv2.resize(frame_u8, (512, int(512 * self.H / self.W)), interpolation=cv2.INTER_AREA)
        self.ts += 33
        res = self.seg.segment_for_video(self.mp.Image(image_format=self.mp.ImageFormat.SRGB, data=np.ascontiguousarray(segin)), self.ts)
        m = res.confidence_masks[0].numpy_view().astype(np.float32)
        if m.ndim == 3: m = m[..., 0]
        m = cv2.resize(m, (self.W, self.H), interpolation=cv2.INTER_LINEAR)
        m = np.clip((m - 0.6) / 0.3, 0, 1)
        m = cv2.GaussianBlur(m, (0, 0), 2.0)
        self.mask = m if self.mask is None else self.mask * 0.35 + m * 0.65
        return self.face.copy(), self.mask.copy()

# ---------------------------------------------------------------- per-frame context
class Ctx:
    def __init__(self, img, mask, face, t, fps):
        self.img = img                     # float32 HxWx3, the camera frame (person + room)
        self.mask = mask                   # float32 HxW, 1 = person
        self.H, self.W = img.shape[:2]; self.t = t; self.fps = fps
        x, y, w, h = face; self.fx, self.fy, self.fw, self.fh = float(x), float(y), float(w), float(h)
        self.fcx, self.fcy = self.fx + self.fw / 2, self.fy + self.fh / 2
        self.behind = None                 # room layer, drawn behind the person
        self.front = None                  # final frame, drawn over everything

    def transform(self, M, fill=(0, 0, 0)):
        """Apply a 2x3 affine camera move to frame + mask + face box."""
        self.img = cv2.warpAffine(self.img, M, (self.W, self.H), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=fill)
        self.mask = cv2.warpAffine(self.mask, M, (self.W, self.H), flags=cv2.INTER_LINEAR, borderValue=0)
        p = M @ np.array([self.fx, self.fy, 1.0]); s = math.hypot(M[0, 0], M[1, 0])
        self.fx, self.fy, self.fw, self.fh = p[0], p[1], self.fw * s, self.fh * s
        self.fcx, self.fcy = self.fx + self.fw / 2, self.fy + self.fh / 2

    def zoom(self, s, cx=None, cy=None):
        cx = self.fcx if cx is None else cx; cy = self.fcy if cy is None else cy
        self.transform(np.array([[s, 0, cx - s * cx], [0, s, cy - s * cy]], np.float32))

class Fx:
    def __init__(self, d):
        self.name = d['fx']; self.start = float(d.get('start', 0)); self.end = float(d.get('end', 1e9))
        self.o = {k: v for k, v in d.items() if k not in ('fx', 'start', 'end')}
        self.cache = {}
    def active(self, t): return self.start - 1e-6 <= t <= self.end + 1e-6
    def lt(self, t): return t - self.start
    @property
    def d(self): return self.end - self.start
    def env(self, t, fin=0.25, fout=0.25):
        lt = self.lt(t); return clamp(lt / fin) * clamp((self.d - lt) / fout) if fin and fout else 1.0
    def get(self, k, default=None): return self.o.get(k, default)
    def lines(self, default): return [s.strip() for s in str(self.o.get('text', default)).split('|') if s.strip()]

# ---------------------------------------------------------------- effect registry
EFFECTS, ALIASES = {}, {}
def effect(name, ar, desc):
    def deco(cls):
        cls.name, cls.ar, cls.desc = name, ar, desc
        EFFECTS[name] = cls; ALIASES[ar] = name; ALIASES[ar.replace('ّ', '')] = name
        return cls
    return deco

def resolve(name):
    n = name.strip().lower()
    if n in EFFECTS: return n
    if name.strip() in ALIASES: return ALIASES[name.strip()]
    raise SystemExit(f'Unknown effect "{name}". Known: ' + ', '.join(f'{k} ({c.ar})' for k, c in EFFECTS.items()))

class Base:
    """camera(): moves or grades the whole shot. behind(): draws on the room, behind the person (c.behind).
    front(): draws over everything (c.front). Instances live for the whole render, so they can keep state."""
    def camera(self, c, e): pass
    def behind(self, c, e): pass
    def front(self, c, e): pass


# ================================================================= 1. عنوان / headline
@effect('headline', 'عنوان', 'A cream card slides down with an Arabic headline, one phrase in a gold box, and pushes you to the bottom')
class Headline(Base):
    CH = 0.33
    def k(self, c, e):
        lt = e.lt(c.t); kin = ease_out((lt - 0.05) / 0.45)
        kout = ease_inout((lt - (e.d - 0.35)) / 0.35) if e.get('out', 'yes') != 'no' else 0
        return kin * (1 - kout)
    def camera(self, c, e):
        k = self.k(c, e); ch = c.H * self.CH
        if k > 0: c.transform(np.array([[1, 0, 0], [0, 1, ch * k]], np.float32), fill=hexcol(e.get('bg'), CREAM))
    def front(self, c, e):
        k = self.k(c, e)
        if k <= 0: return
        bg, ink, acc = hexcol(e.get('bg'), CREAM), hexcol(e.get('color'), BROWN), hexcol(e.get('accent'), DGOLD)
        ch = int(c.H * self.CH); W = c.W
        if 'card' not in e.cache:
            lines = e.lines('فيديو واحد…|10 ستايلات مختلفة'); hl = e.get('hl', '')
            n = len(lines); size = W * (0.105 if n <= 2 else 0.085)
            rows = []
            for ln in lines:
                f = fit_font('cairo', ln, W * 0.8, size, 850); rows.append((ln, f))
            e.cache['card'] = (rows, hl)
        rows, hl = e.cache['card']; lt = e.lt(c.t)
        card = Image.new('RGBA', (W, ch), bg + (255,)); d = ImageDraw.Draw(card)
        lh = ch * 0.8 / len(rows); y = ch * 0.1 + lh / 2
        shine_x = None
        for ln, f in rows:
            pieces = [ln] if not (hl and hl in ln) else [p for p in ln.partition(hl) if p]
            ws = [text_w(f, p) for p in pieces]; padh = f.size * 0.35
            tot = sum(ws) + sum(2 * padh for p in pieces if p == hl)
            rtl = is_ar(ln); x = (W + tot) / 2 if rtl else (W - tot) / 2
            for p, w in zip(pieces, ws):
                bw = w + (2 * padh if p == hl else 0)
                x0, x1 = (x - bw, x) if rtl else (x, x + bw)
                if p == hl:
                    hp = ease_out((lt - 0.45) / 0.35)
                    if hp > 0:
                        bx0, bx1 = (x1 - (x1 - x0) * hp, x1) if rtl else (x0, x0 + (x1 - x0) * hp)
                        d.rounded_rectangle([bx0, y - f.size * 0.62, bx1, y + f.size * 0.62], f.size * 0.22, fill=acc + (255,))
                    d.text(((x0 + x1) / 2, y), p, font=f, fill=(bg if hp > 0.5 else ink) + (255,), anchor='mm', **tkw(p))
                    shine_x = (x0, x1, y, f.size)
                else:
                    d.text(((x0 + x1) / 2, y), p, font=f, fill=ink + (255,), anchor='mm', **tkw(p))
                x = x0 if rtl else x1
            y += lh
        if shine_x:                                    # a soft light sweep across the gold box
            x0, x1, yy, fs = shine_x; sp = (lt - 0.9) / 0.6
            if 0 < sp < 1:
                band = Image.new('L', card.size, 0); bd = ImageDraw.Draw(band)
                sx = x0 + (x1 - x0 + fs) * sp - fs * 0.5
                bd.polygon([(sx, yy - fs * 0.62), (sx + fs * 0.35, yy - fs * 0.62), (sx + fs * 0.05, yy + fs * 0.62), (sx - fs * 0.3, yy + fs * 0.62)], fill=150)
                box = Image.new('L', card.size, 0)
                ImageDraw.Draw(box).rounded_rectangle([x0, yy - fs * 0.62, x1, yy + fs * 0.62], fs * 0.22, fill=255)
                band = Image.fromarray((np.asarray(band, np.float32) * np.asarray(box, np.float32) / 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(6))
                card = Image.alpha_composite(card, solid(band, (255, 250, 235)))
        ImageDraw.Draw(card).rectangle([0, ch - 7, W, ch], fill=acc + (255,))
        y0 = -ch + ch * k
        shadow = Image.new('RGBA', (W, 60), (0, 0, 0, 0)); sd = ImageDraw.Draw(shadow)
        for i in range(60): sd.line([(0, i), (W, i)], fill=(40, 25, 18, int(80 * k * (1 - i / 60) ** 2)))
        paste(c.front, shadow, W / 2, y0 + ch + 30)
        paste(c.front, card, W / 2, y0 + ch / 2)


# ================================================================= 2. غلاف / cover
@effect('cover', 'غلاف', 'You become a luxury magazine cover: an Arabic masthead in gold foil behind your head, issue line and cover lines')
class Cover(Base):
    def camera(self, c, e):
        lt = e.lt(c.t); a = e.env(c.t, 0.2, 0.2)
        c.img = grade(c.img, 'warm', 0.8 * a)
        c.zoom(1.0 + float(e.get('push', 0.07)) * ease_inout(lt / max(e.d, 0.1)))
    def masthead(self, c, e):
        if 'mast' in e.cache: return e.cache['mast']
        s = e.get('text', 'سوشيال'); fname = e.get('font', 'amiri' if is_ar(s) else 'serif')
        f = fit_font(fname, s, c.W * 0.9, c.W * 0.36, None if is_ar(s) else 800)
        m, ms = text_masks(s, f, 14, max(2, int(f.size * 0.025)))
        w, h = m.size
        grad = np.zeros((h, w, 3), np.float32)                          # gold foil: light-dark-light
        yy = np.linspace(0, 1, h)[:, None]
        tone = 0.75 + 0.25 * np.cos(yy * math.pi * 2.2)
        base = np.array(hexcol(e.get('color'), (240, 208, 140)), np.float32)
        grad[:] = base * tone[..., None] + np.array([20, 14, 0]) * (1 - tone[..., None])
        foil = Image.fromarray(np.clip(grad, 0, 255).astype(np.uint8)).convert('RGBA'); foil.putalpha(m)
        edge = solid(ms, (54, 30, 18)); foil = Image.alpha_composite(edge, foil)
        e.cache['mast'] = (foil, ms); return e.cache['mast']
    def behind(self, c, e):
        a = e.env(c.t, 0.25, 0.25); lt = e.lt(c.t)
        if a <= 0: return
        W, H = c.W, c.H
        foil, m = self.masthead(c, e)
        cy = clamp(c.fy - foil.size[1] * 0.3, foil.size[1] * 0.5, H * 0.4)
        k = ease_out(lt / 0.5); scale = 1.08 - 0.08 * k
        im = foil.resize((int(foil.size[0] * scale), int(foil.size[1] * scale)), Image.LANCZOS) if scale != 1 else foil
        sh = solid(m.filter(ImageFilter.GaussianBlur(18)), (20, 10, 5), 0.8)
        paste(c.behind, sh, W / 2 + 8, cy + 14, a * k)
        paste(c.behind, im, W / 2, cy, a * k)
        sp = (lt - 0.5) / 0.9                                           # foil shine sweep
        if 0 < sp < 1:
            w, h = im.size; band = Image.new('L', (w, h), 0)
            x = -w * 0.2 + w * 1.4 * sp
            ImageDraw.Draw(band).polygon([(x, 0), (x + w * 0.07, 0), (x - w * 0.05, h), (x - w * 0.12, h)], fill=255)
            band = band.filter(ImageFilter.GaussianBlur(w * 0.012))
            mm = m.resize(im.size) if im.size != m.size else m
            band = Image.fromarray((np.asarray(band, np.float32) * np.asarray(mm, np.float32) / 255).astype(np.uint8))
            add_light(c.behind, solid(band, (255, 246, 220)), W / 2, cy, 0.9 * a)
        e.cache['cy'] = cy

    def front(self, c, e):
        a = e.env(c.t, 0.25, 0.25); lt = e.lt(c.t)
        if a <= 0: return
        W, H = c.W, c.H; acc = hexcol(e.get('accent'), GOLD)
        foil, m = self.masthead(c, e); cy = e.cache.get('cy', H * 0.25)
        # thin gold frame + issue line (in front)
        fr = Image.new('RGBA', (W, H), (0, 0, 0, 0)); fd = ImageDraw.Draw(fr); inset = W * 0.03
        fd.rectangle([inset, inset, W - inset, H - inset], outline=acc + (230,), width=3)
        paste(c.front, fr, W / 2, H / 2, a * ease_out(lt / 0.4))
        issue = e.get('issue', 'العدد 01  ·  2026' if is_ar(e.get('text', 'سوشيال')) else 'ISSUE 01  ·  2026'); fi = font('cairo', W * 0.03, 600)
        im2 = solid(text_mask(issue, fi, pad=4), CREAM)
        iy = max(inset + W * 0.05, cy - foil.size[1] * 0.52)
        paste(c.front, im2, W / 2, iy, a * ease_out((lt - 0.2) / 0.3))
        for sgn in (-1, 1):
            ln = Image.new('RGBA', (int(W * 0.18), 3), acc + (220,))
            paste(c.front, ln, W / 2 + sgn * (im2.size[0] / 2 + W * 0.13), iy, a * ease_out((lt - 0.2) / 0.3))
        # cover lines, right-aligned for Arabic, sliding in one by one
        lines = [s.strip() for s in str(e.get('lines', 'قواعد جديدة|للسوشيال ميديا|كيفاش تولّي ترند')).split('|') if s.strip()]
        y = H * float(e.get('lines_y', 0.7)); right, left = W * 0.92, W * 0.08
        for i, s in enumerate(lines):
            first = i == 0
            if is_ar(s): f = fit_font('cairo', s, W * 0.62, W * (0.08 if first else 0.055), 900 if first else 700)
            else: f = fit_font('serif' if first else 'inter', s, W * 0.62, W * (0.085 if first else 0.05), 800 if first else 600)
            mk = text_mask(s, f, pad=8)
            col = acc if first else CREAM
            p = ease_out((lt - 0.55 - i * 0.18) / 0.35)
            if p <= 0: y += mk.size[1] * 1.0; continue
            shadow = solid(mk.filter(ImageFilter.GaussianBlur(8)), (0, 0, 0), 0.6)
            x = right - mk.size[0] / 2 + (1 - p) * W * 0.12 if is_ar(s) else left + mk.size[0] / 2 - (1 - p) * W * 0.12
            paste(c.front, shadow, x + 3, y + 5, a * p)
            paste(c.front, solid(mk, col), x, y, a * p)
            y += mk.size[1] * 1.0
        c.front[:] = c.front * (1 - a * (1 - vignette(H, W, 0.4)))


# ================================================================= 3. نيون / neon
@effect('neon', 'نيون', 'The room goes dark and an Arabic word lights up in warm gold neon behind your head, with a glow on you')
class Neon(Base):
    @staticmethod
    def power(lt):
        # flicker on, then a steady hum
        steps = [(0.00, 0.06, 0.0), (0.06, 0.11, 1.0), (0.11, 0.18, 0.1), (0.18, 0.22, 0.9), (0.22, 0.30, 0.2), (0.30, 9e9, 1.0)]
        for a, b, v in steps:
            if a <= lt < b: return v * (0.95 + 0.05 * math.sin(lt * 53) * math.sin(lt * 7.3))
        return 1.0
    def tube(self, c, e):
        if 'tube' in e.cache: return e.cache['tube']
        rows = e.lines('سوشيال')
        col = np.array(hexcol(e.get('color'), (255, 184, 92)), np.float32)
        fs = [fit_font(e.get('font', 'kufi' if is_ar(s) else 'serif-it'), s, c.W * 0.86, c.W * (0.3 if len(rows) == 1 else 0.2), 700) for s in rows]
        ms = [text_mask(s, f, pad=int(c.W * 0.12)) for s, f in zip(rows, fs)]
        w = max(m.size[0] for m in ms); gap = -int(c.W * 0.2)
        h = sum(m.size[1] for m in ms) + gap * (len(ms) - 1)
        M = Image.new('L', (w, h), 0); y = 0
        for m in ms: M.paste(m, ((w - m.size[0]) // 2, y)); y += m.size[1] + gap
        mk = np.asarray(M, np.float32) / 255
        core = cv2.GaussianBlur(mk, (0, 0), 1.2)
        g1, g2, g3 = (cv2.GaussianBlur(mk, (0, 0), s) for s in (c.W * 0.008, c.W * 0.025, c.W * 0.07))
        rgb = (core[..., None] * np.array([255, 232, 190], np.float32) * 0.95 + g1[..., None] * col * 1.3 +
               g2[..., None] * col * 0.85 + g3[..., None] * col * 0.5)
        a = np.clip(np.max(rgb, axis=2), 0, 255)
        img = np.dstack([np.clip(rgb, 0, 255), a]).astype(np.uint8)
        e.cache['tube'] = Image.fromarray(img, 'RGBA'); return e.cache['tube']
    def behind(self, c, e):
        a = e.env(c.t, 0.2, 0.3); lt = e.lt(c.t)
        if a <= 0: return
        dim = float(e.get('dim', 0.95)) * ease_out(lt / 0.25) * a
        c.behind[:] = grade(c.behind, 'dark', dim)
        tube = self.tube(c, e); pw = self.power(lt) * a
        cy = clamp(c.fy + c.fh * 0.05 - tube.size[1] * 0.18, tube.size[1] * 0.42, c.H * 0.42)
        add_light(c.behind, tube, c.W / 2, cy, pw)
        # warm spill on the room around the sign
        if 'spill' not in e.cache:
            sp = Image.new('L', (c.W, c.H), 0)
            ImageDraw.Draw(sp).ellipse([c.W * 0.05, cy - c.H * 0.2, c.W * 0.95, cy + c.H * 0.25], fill=90)
            e.cache['spill'] = solid(sp.filter(ImageFilter.GaussianBlur(c.W * 0.12)), hexcol(e.get('color'), (255, 170, 80)))
        add_light(c.behind, e.cache['spill'], c.W / 2, c.H / 2, 0.3 * pw)
        # rim light on the person from the sign behind them
        m = c.mask; inner = cv2.GaussianBlur(m, (0, 0), c.W * 0.012)
        rim = np.clip(m - inner, 0, 1) * 2.2
        yy = np.clip(1.0 - (np.arange(c.H, dtype=np.float32) / c.H - (c.fy + c.fh) / c.H) / 0.25, 0, 1)[:, None]
        col = np.array(hexcol(e.get('color'), (255, 184, 92)), np.float32)
        c.person_light = (rim * yy)[..., None] * col * 0.9 * pw
        c.person_dim = 1 - 0.18 * dim



# ================================================================= shared UI helpers (glass cards, numbers)
import re, random

SOURCE = {'path': None, 'dur': 0.0}

def lang(e):
    """Card language follows the main text; stickers (note, new) can be in another language."""
    return 'ar' if any(is_ar(str(v)) for k, v in e.o.items() if k not in ('note', 'new', 'pill')) else 'en'

def ui_font(e, size, weight=600):
    return font('cairo' if lang(e) == 'ar' else 'inter', size, weight)

def rrect_mask(w, h, r, ss=2):
    m = Image.new('L', (w * ss, h * ss), 0)
    ImageDraw.Draw(m).rounded_rectangle([0, 0, w * ss - 1, h * ss - 1], r * ss, fill=255)
    return m.resize((w, h), Image.LANCZOS)

def glass(dst, cx, cy, w, h, r=None, alpha=1.0, frost=0.2, tint=(255, 255, 255), dark=0.0, shadow=True):
    """A frosted-glass panel centred at (cx, cy): blurs what is under it, lifts it, adds a rim highlight and a soft shadow."""
    w, h = int(w), int(h)
    if w < 8 or h < 8 or alpha <= 0.01: return
    r = r if r is not None else min(w, h) * 0.12
    H, W = dst.shape[:2]
    x0, y0 = int(cx - w / 2), int(cy - h / 2)
    if shadow:
        sm = rrect_mask(w, h, r).filter(ImageFilter.GaussianBlur(max(6, w * 0.04)))
        pad = Image.new('L', (w + 120, h + 120), 0); pad.paste(sm, (60, 60))
        paste(dst, solid(pad.filter(ImageFilter.GaussianBlur(18)), (10, 6, 4), 0.38), cx + w * 0.02, cy + h * 0.05, alpha)
    xa, ya, xb, yb = max(0, x0), max(0, y0), min(W, x0 + w), min(H, y0 + h)
    if xa >= xb or ya >= yb: return
    reg = dst[ya:yb, xa:xb]
    sw, sh = max(2, (xb - xa) // 5), max(2, (yb - ya) // 5)
    bl = cv2.GaussianBlur(cv2.resize(reg, (sw, sh), interpolation=cv2.INTER_AREA), (0, 0), 3.2)
    bl = cv2.resize(bl, (xb - xa, yb - ya), interpolation=cv2.INTER_CUBIC)
    bl = bl * (1 - frost) + np.array(tint, np.float32) * frost
    bl = bl * (1 - dark) + 8
    # light gradient across the glass (brighter at the top-left)
    gy = np.linspace(1.10, 0.96, yb - ya, dtype=np.float32)[:, None, None]
    bl = np.clip(bl * gy, 0, 255)
    m = np.asarray(rrect_mask(w, h, r), np.float32)[ya - y0:yb - y0, xa - x0:xb - x0, None] / 255 * alpha
    dst[ya:yb, xa:xb] = reg * (1 - m) + bl * m
    # rim: bright hairline, stronger at the top
    rim = Image.new('RGBA', (w, h), (0, 0, 0, 0)); rd = ImageDraw.Draw(rim)
    rd.rounded_rectangle([1, 1, w - 2, h - 2], r, outline=(255, 255, 255, 170), width=3)
    gm = Image.linear_gradient('L').resize((w, h)).point(lambda v: 255 - int(v * 0.75))
    rim.putalpha(Image.fromarray((np.asarray(rim.getchannel('A'), np.float32) * np.asarray(gm, np.float32) / 255).astype(np.uint8)))
    paste(dst, rim, x0 + w / 2, y0 + h / 2, alpha)

def parse_num(s):
    m = re.match(r'\s*([+-]?[\d.,]+)\s*([KkMmBb%]?)', str(s))
    if not m: return 0.0, '', 0
    raw = m.group(1).replace(',', ''); dec = len(raw.split('.')[1]) if '.' in raw else 0
    return float(raw), m.group(2).upper(), dec

def fmt_num(v, suf, dec, final):
    if suf in ('K', 'M', 'B'):
        d = dec if dec else (1 if final < 10 else 0)
        return f'{v:.{d}f}{suf}'
    if suf == '%': return f'{v:.{dec}f}%'
    return f'{int(round(v)):,}'

def count(s, k):
    v, suf, dec = parse_num(s); return fmt_num(v * ease_out(k), suf, dec, v)

def card_text(d, xy, s, f, fill, anchor='la'):
    d.text(xy, s, font=f, fill=fill, anchor=anchor, **tkw(s))

def face_chip(c, size):
    """A round avatar cut from the current frame around the face."""
    r = max(c.fw, c.fh) * 0.75
    x0, y0 = int(max(0, c.fcx - r)), int(max(0, c.fcy - r))
    x1, y1 = int(min(c.W, c.fcx + r)), int(min(c.H, c.fcy + r))
    crop = np.clip(c.img[y0:y1, x0:x1], 0, 255).astype(np.uint8)
    im = Image.fromarray(crop).resize((int(size), int(size)), Image.LANCZOS).convert('RGBA')
    im.putalpha(rrect_mask(int(size), int(size), size / 2)); return im

def grab_frames(times, W, H):
    out = []
    for t in times:
        b = subprocess.run(['ffmpeg', '-v', 'error', '-ss', f'{t:.2f}', '-i', SOURCE['path'], '-frames:v', '1', '-vf', f'scale={W}:{H}',
                            '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-'], capture_output=True).stdout
        if len(b) >= W * H * 3: out.append(np.frombuffer(b[:W * H * 3], np.uint8).reshape(H, W, 3))
    return out


# ================================================================= 4. زجاج / glass
@effect('glass', 'زجاج', 'Frosted-glass widgets fill the screen around your head: a stat, your profile, a chart, a mini reel and a trending pill')
class Glass(Base):
    def behind(self, c, e):
        a = e.env(c.t, 0.01, 0.3); lt = e.lt(c.t)
        if a <= 0: return
        W, H = c.W, c.H; ar = lang(e) == 'ar'; acc = hexcol(e.get('accent'), GOLD)
        top = max(H * 0.045, c.fy - H * 0.21)
        fy0, fx0, fx1 = c.fy, c.fx, c.fx + c.fw
        def pop(i):
            k = back_out((lt - 0.05 - i * 0.11) / 0.42); return clamp(k, 0, 1.2)
        def bob(i): return math.sin(lt * 2.1 + i * 1.7) * W * 0.006
        # 1 · big stat (top-left)
        k = pop(0)
        if k > 0:
            w, h = W * 0.4, W * 0.4; cx, cy = W * 0.05 + w / 2, top + h / 2 + bob(0)
            s = 0.8 + 0.2 * min(k, 1.1); glass(c.behind, cx, cy, w * s, h * s, alpha=a * clamp(k))
            card = Image.new('RGBA', (int(w), int(h)), (0, 0, 0, 0)); d = ImageDraw.Draw(card)
            d.ellipse([w * 0.08, w * 0.1, w * 0.08 + w * 0.05, w * 0.15], fill=acc + (255,))
            card_text(d, (w * 0.16, w * 0.125), e.get('title', 'إنستغرام' if ar else 'Instagram'), ui_font(e, w * 0.07, 600), (255, 255, 255, 235), 'lm')
            card_text(d, (w * 0.08, w * 0.2), count(e.get('text', '1.2M'), (lt - 0.2) / 1.1), font('inter', w * 0.25, 800), (255, 255, 255, 255))
            card_text(d, (w * 0.09, w * 0.53), e.get('label', 'متابع' if ar else 'followers'), ui_font(e, w * 0.075, 500), (255, 255, 255, 220))
            pts = [(w * (0.08 + 0.84 * i / 9), h * (0.9 - 0.2 * (0.3 + 0.7 * (i / 9) ** 1.6) - 0.03 * math.sin(i * 1.9))) for i in range(10)]
            n = max(2, int(10 * clamp((lt - 0.3) / 0.9)))
            d.line(pts[:n], fill=(140, 255, 170, 255), width=max(3, int(w * 0.012)), joint='curve')
            paste(c.behind, card.resize((int(w * s), int(h * s))) if s != 1 else card, cx, cy, a * clamp(k))
        # 2 · profile (top-right)
        k = pop(1)
        if k > 0:
            w, h = W * 0.5, W * 0.17; cx, cy = W * 0.95 - w / 2, top + h / 2 + bob(1)
            s = 0.8 + 0.2 * min(k, 1.1); glass(c.behind, cx, cy, w * s, h * s, alpha=a * clamp(k))
            card = Image.new('RGBA', (int(w), int(h)), (0, 0, 0, 0)); d = ImageDraw.Draw(card)
            av = face_chip(c, h * 0.66); card.alpha_composite(av, (int(h * 0.17), int(h * 0.17)))
            tx = h * 0.98; avail = w - h * 0.12 - h * 0.9 - h * 0.1 - tx
            nm = e.get('name', 'متابع جديد' if ar else 'New follower')
            card_text(d, (tx, h * 0.36), nm, fit_font('cairo' if is_ar(nm) else 'inter', nm, avail, h * 0.2, 700, 10), (255, 255, 255, 255), 'lm')
            card_text(d, (tx, h * 0.64), e.get('handle', '+1,240 اليوم' if ar else '+1,240 today'), ui_font(e, h * 0.15, 500), (255, 255, 255, 210), 'lm')
            followed = lt > 0.9
            bw, bh = h * 0.9, h * 0.32; bx = w - h * 0.12 - bw; by = h / 2 - bh / 2
            if followed: d.rounded_rectangle([bx, by, bx + bw, by + bh], bh / 2, fill=(255, 255, 255, 60), outline=(255, 255, 255, 170), width=2)
            else: d.rounded_rectangle([bx, by, bx + bw, by + bh], bh / 2, fill=acc + (255,))
            lab = ('متابَع' if ar else 'Following') if followed else ('تابع' if ar else 'Follow')
            card_text(d, (bx + bw / 2, h / 2), lab, ui_font(e, h * 0.13, 700), (40, 25, 15, 255) if not followed else (255, 255, 255, 255), 'mm')
            paste(c.behind, card.resize((int(w * s), int(h * s))) if s != 1 else card, cx, cy, a * clamp(k))
        e.cache['a'] = a

    def front(self, c, e):
        a = e.env(c.t, 0.01, 0.3); lt = e.lt(c.t)
        if a <= 0: return
        W, H = c.W, c.H; ar = lang(e) == 'ar'; acc = hexcol(e.get('accent'), GOLD)
        DST = c.front; fy0, fx0, fx1 = c.fy, c.fx, c.fx + c.fw
        def pop(i):
            k = back_out((lt - 0.05 - i * 0.11) / 0.42); return clamp(k, 0, 1.2)
        def bob(i): return math.sin(lt * 2.1 + i * 1.7) * W * 0.006
        # 3 · views chart (right, beside the head)
        k = pop(2)
        if k > 0:
            w, h = W * 0.3, W * 0.36; cx = W * 0.965 - w / 2; cy = max(fy0 + c.fh + H * 0.02 + h / 2, H * 0.47) + bob(2)
            s = 0.8 + 0.2 * min(k, 1.1); glass(DST, cx, cy, w * s, h * s, alpha=a * clamp(k))
            card = Image.new('RGBA', (int(w), int(h)), (0, 0, 0, 0)); d = ImageDraw.Draw(card)
            card_text(d, (w * 0.1, h * 0.1), e.get('views_label', 'المشاهدات' if ar else 'Views'), ui_font(e, w * 0.09, 600), (255, 255, 255, 230))
            card_text(d, (w * 0.1, h * 0.2), count(e.get('views', '672K'), (lt - 0.35) / 1.0), font('inter', w * 0.17, 800), (255, 255, 255, 255))
            vals = [0.35, 0.5, 0.42, 0.68, 1.0]; bwid = w * 0.12
            for i, v in enumerate(vals):
                g = ease_out((lt - 0.45 - i * 0.07) / 0.4); bh_ = h * 0.38 * v * g
                x = w * 0.1 + i * (bwid + w * 0.045)
                d.rounded_rectangle([x, h * 0.9 - bh_, x + bwid, h * 0.9], bwid * 0.3, fill=(acc if i == 4 else (255, 255, 255)) + (255 if i == 4 else 150,))
            card_text(d, (w * 0.9, h * 0.1), e.get('growth', '+38%'), font('inter', w * 0.08, 700), (140, 255, 170, 255), 'ra')
            paste(DST, card.resize((int(w * s), int(h * s))) if s != 1 else card, cx, cy, a * clamp(k))
        # 4 · mini reel (left, beside the head)
        k = pop(3)
        if k > 0:
            w, h = W * 0.26, W * 0.26 * 16 / 9 * 0.82; cx = W * 0.035 + w / 2; cy = max(fy0 + c.fh * 0.6 + h / 2, H * 0.42) + bob(3)
            s = 0.8 + 0.2 * min(k, 1.1); ww, hh = w * s, h * s
            glass(DST, cx, cy, ww, hh, alpha=a * clamp(k))
            pad = ww * 0.06; iw, ih = int(ww - 2 * pad), int(hh - 2 * pad - ww * 0.12)
            crop = np.clip(c.img, 0, 255).astype(np.uint8)
            src_h = int(c.W * ih / iw); y0 = int(clamp(c.fcy - src_h * 0.4, 0, c.H - src_h))
            th = Image.fromarray(crop[y0:y0 + src_h]).resize((iw, ih), Image.LANCZOS).convert('RGBA'); th.putalpha(rrect_mask(iw, ih, ww * 0.06))
            paste(DST, th, cx, cy - hh / 2 + pad + ih / 2, a * clamp(k))
            bar = Image.new('RGBA', (iw, int(ww * 0.12)), (0, 0, 0, 0)); bd = ImageDraw.Draw(bar)
            pr = (lt * 0.35) % 1
            bd.rounded_rectangle([0, bar.size[1] * 0.4, iw, bar.size[1] * 0.6], 4, fill=(255, 255, 255, 90))
            bd.rounded_rectangle([0, bar.size[1] * 0.4, iw * pr, bar.size[1] * 0.6], 4, fill=acc + (255,))
            paste(DST, bar, cx, cy + hh / 2 - pad - bar.size[1] / 2, a * clamp(k))
        k = back_out((lt - 0.5) / 0.4)
        if k <= 0: return
        pre = e.get('pill', 'ترند توّا' if ar else 'Trending now')
        f = ui_font(e, W * 0.048, 700); tw = text_w(f, pre) + W * 0.06
        ph = W * 0.11; pw = tw + ph * 0.9; cy = H * 0.885
        s = 0.8 + 0.2 * min(k, 1.1)
        glass(c.front, W / 2, cy, pw * s, ph * s, r=ph * s / 2, alpha=a * clamp(k), dark=0.25)
        pill = Image.new('RGBA', (int(pw), int(ph)), (0, 0, 0, 0)); d = ImageDraw.Draw(pill)
        d.ellipse([ph * 0.32, ph * 0.38, ph * 0.32 + ph * 0.24, ph * 0.62], fill=acc + (255,))
        card_text(d, (pw / 2 + ph * 0.15, ph / 2), pre, f, (255, 255, 255, 255), 'mm')
        paste(c.front, pill.resize((int(pw * s), int(ph * s))), W / 2, cy, a * clamp(k))


# ================================================================= 5. جرايد / news
EN_WORDS = ('the market said today after a week of sharp moves creators across every platform now edit faster than ever '
            'analysts expect growth while audiences demand more original stories new tools change how video is made and shared '
            'brands follow the trend as feeds fill with short clips that travel further than any campaign before').split()
AR_WORDS = ('قال الخبراء اليوم إن صناعة المحتوى تتغير بسرعة كبيرة وإن الجمهور يبحث عن قصص جديدة كل يوم '
            'وتشير الأرقام إلى نمو واضح في المشاهدات والمتابعين على كل المنصات مع ظهور أدوات جديدة للمونتاج '
            'والعلامات التجارية تتابع هذا التحول عن قرب بينما تنتشر المقاطع القصيرة أسرع من أي حملة سابقة').split()
MASTHEADS_EN = ['THE DAILY POST', 'Morning Herald', 'THE TIMES REPORT', 'Evening Standard', 'WEEKEND EDITION', 'The Observer Daily']
MASTHEADS_AR = ['الصباح', 'الشروق', 'الأخبار اليوم', 'الجريدة', 'المساء', 'صوت الناس']
PAPERS = [(240, 235, 224), (246, 243, 236), (232, 222, 202), (238, 238, 232), (228, 216, 192), (244, 238, 226)]

@effect('news', 'جرايد', 'Newspaper pages fill the wall behind you and cut every beat, your word locked in a red box above your head')
class News(Base):
    def page(self, c, e, i):
        key = ('page', i)
        if key in e.cache: return e.cache[key]
        W, H = c.W, c.H; rnd = random.Random(i * 7919 + 3)
        word = e.get('text', 'Social'); ar = is_ar(word)
        words = AR_WORDS if ar else EN_WORDS
        paper = PAPERS[i % len(PAPERS)]
        im = Image.new('RGB', (W, H), paper); d = ImageDraw.Draw(im)
        ink = (28, 24, 22)
        # masthead + rules
        mh = (MASTHEADS_AR if ar else MASTHEADS_EN)[i % 6]
        mf = fit_font('amiri' if ar else 'serif', mh, W * 0.9, W * 0.13, None if ar else 900)
        d.text((W / 2, H * 0.055), mh, font=mf, fill=ink, anchor='mm', **tkw(mh))
        for yy in (H * 0.1, H * 0.106): d.line([(W * 0.04, yy), (W * 0.96, yy)], fill=ink, width=3 if yy == H * 0.1 else 1)
        datef = font('cairo' if ar else 'inter', W * 0.022, 500)
        meta = ('العدد ' + str(1200 + i * 37) + '  ·  الثلاثاء') if ar else (f'VOL. {12 + i}  ·  TUESDAY  ·  ${1 + i % 3}.50')
        d.text((W / 2, H * 0.118), meta, font=datef, fill=ink, anchor='mm', **tkw(meta))
        # big headline
        hl = ' '.join(rnd.sample(words, 4)).capitalize() if not ar else ' '.join(rnd.sample(words, 4))
        hf = fit_font('amiri' if ar else 'serif', hl, W * 0.92, W * (0.085 + 0.02 * (i % 3)), None if ar else 800)
        d.text((W / 2, H * 0.16), hl, font=hf, fill=ink, anchor='mm', **tkw(hl))
        # body columns
        ncol = 3 if i % 2 == 0 else 2; gut = W * 0.03; cw = (W * 0.92 - gut * (ncol - 1)) / ncol
        bs = int(W * (0.026 + 0.006 * (i % 3))); bf = font('amiri-reg' if ar else 'serif', bs, None if ar else 400)
        y_start = H * 0.205
        for col in range(ncol):
            x0 = W * 0.04 + col * (cw + gut); y = y_start
            if col < ncol - 1: d.line([(x0 + cw + gut / 2, y_start), (x0 + cw + gut / 2, H * 0.97)], fill=(150, 145, 135), width=1)
            while y < H * 0.97:
                if rnd.random() < 0.07:  # sub-headline
                    sh = ' '.join(rnd.sample(words, 3)); sf = font('amiri' if ar else 'serif', bs * 1.5, None if ar else 800)
                    if text_w(sf, sh) < cw: d.text((x0 + (cw if ar else 0), y), sh, font=sf, fill=ink, anchor='ra' if ar else 'la', **tkw(sh)); y += bs * 2.1; continue
                line = ''
                while True:
                    wd = rnd.choice(words); cand = (line + ' ' + wd).strip()
                    if text_w(bf, cand) > cw: break
                    line = cand
                d.text((x0 + (cw if ar else 0), y), line, font=bf, fill=(60, 55, 50), anchor='ra' if ar else 'la', **tkw(line))
                y += bs * 1.45
                if rnd.random() < 0.06: y += bs
        # paper grain
        arr = np.asarray(im, np.float32); noise = np.random.default_rng(i).normal(0, 5, arr.shape[:2])[..., None]
        arr = np.clip(arr + noise, 0, 255)
        e.cache[key] = arr; return arr

    def keyline(self, c, e, i):
        key = ('key', i)
        if key in e.cache: return e.cache[key]
        W = c.W; word = e.get('text', 'Social'); ar = is_ar(word); rnd = random.Random(i * 131)
        words = AR_WORDS if ar else EN_WORDS
        kf = font('amiri' if ar else 'serif', W * 0.075, None if ar else 700)
        left = ' '.join(rnd.sample(words, 4)); right = ' '.join(rnd.sample(words, 4))
        hw = text_w(kf, word); bh = int(kf.size * 1.5)
        img = Image.new('RGBA', (int(W * 3), bh), (0, 0, 0, 0)); d = ImageDraw.Draw(img)
        cx = img.size[0] / 2; pad = kf.size * 0.25
        red = hexcol(e.get('color'), (214, 40, 40))
        d.rectangle([cx - hw / 2 - pad, 0, cx + hw / 2 + pad, bh], fill=red + (255,))
        d.text((cx, bh / 2), word, font=kf, fill=(255, 255, 255, 255), anchor='mm', **tkw(word))
        # surrounding sentence (reading order respected)
        before, after = (right, left) if ar else (left, right)
        d.text((cx - hw / 2 - pad * 2, bh / 2), before, font=kf, fill=(30, 26, 24, 255), anchor='rm', **tkw(before))
        d.text((cx + hw / 2 + pad * 2, bh / 2), after, font=kf, fill=(30, 26, 24, 255), anchor='lm', **tkw(after))
        e.cache[key] = (img, bh); return e.cache[key]

    def camera(self, c, e):
        lt = e.lt(c.t); beat = float(e.get('beat', 0.24))
        i = int(lt / beat); ph = lt - i * beat
        e.cache['i'] = i; e.cache['ph'] = ph

    def behind(self, c, e):
        a = e.env(c.t, 0.06, 0.12)
        if a <= 0: return
        W, H = c.W, c.H; i = e.cache.get('i', 0); ph = e.cache.get('ph', 0)
        pg = self.page(c, e, i).copy()
        # keep the word in the same place on every page, just above the head
        ky = clamp(c.fy - c.fh * 0.6 - H * 0.04, H * 0.15, H * 0.5)
        img, bh = self.keyline(c, e, i % 6)
        paper = np.array(PAPERS[i % len(PAPERS)], np.float32)
        top = int(H * 0.109) if ky < H * 0.27 else int(ky - bh * 0.8)
        pg[top:int(ky + bh * 0.8)] = paper
        paste(pg, img, W / 2, ky)
        # punch on every cut
        z = 1 + 0.035 * (1 - ease_out(ph / 0.12))
        if z > 1.001:
            M = np.array([[z, 0, W / 2 * (1 - z)], [0, z, ky * (1 - z)]], np.float32)
            pg = cv2.warpAffine(pg, M, (W, H), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)
        # your shadow falls on the paper
        sh = cv2.GaussianBlur(np.roll(np.roll(c.mask, int(W * 0.025), 1), int(H * 0.012), 0), (0, 0), W * 0.02)
        pg = pg * (1 - 0.42 * sh[..., None])
        flash = 0.25 * (1 - clamp(ph / 0.05))
        pg = np.minimum(255, pg + 255 * flash)
        c.behind[:] = c.behind * (1 - a) + pg * a
        c.person_dim = 1.0 + 0.04 * a


# ================================================================= 6. زوم / zoom
@effect('zoom', 'زوم', 'The camera pushes into one side and a glass graph pops beside your head, pulls back, then the other side with a second graph')
class Zoom(Base):
    def timing(self, c, e):
        lt, d = e.lt(c.t), e.d; half = d / 2
        side = 0 if lt < half else 1; p = (lt - side * half) / half
        k = ease_inout(p / 0.28) * (1 - ease_inout((p - 0.78) / 0.22))
        return side, p, k

    def corner(self, c, e, side):
        """Strongest push towards this side's top corner that keeps the whole head in frame
        and still leaves room for the card (left, right or above the head)."""
        key = ('corner', side)
        if key in e.cache: return e.cache[key]
        W, H = c.W, c.H; zmax = clamp(float(e.get('zoom', 1.8)), 1.15, 2.0)
        m = c.fw * 0.5; L, R, T, B = c.fx - m, c.fx + c.fw + m, c.fy - c.fh * 0.5, c.fy + c.fh * 1.1
        mid = (L + R) / 2; py = 0.0; best = None
        corner_x = 0.0 if side == 0 else float(W)
        for j in range(13):
            px = corner_x + (mid - corner_x) * j / 12
            z = zmax
            while z >= 1.12:
                f = lambda v, o: o + z * (v - o)
                box = (f(L, px), f(R, px), f(T, py), f(B, py))
                if box[0] >= W * 0.01 and box[1] <= W * 0.99 and box[3] <= H * 0.97 and self.regions(W, H, box, side):
                    if not best or z > best[0] + 1e-6: best = (z, px)
                    break
                z -= 0.05
        z, px = best if best else (1.12, corner_x)
        e.cache[key] = (z, px, py); return e.cache[key]

    @staticmethod
    def regions(W, H, box, side):
        L, R, T, B = box; ratio, cap = 0.87, W * 0.48; out = []
        regs = {'left': (W * 0.03, L - W * 0.02, H * 0.04, H * 0.62), 'right': (R + W * 0.02, W * 0.97, H * 0.04, H * 0.62),
                'top': (W * 0.03, W * 0.97, H * 0.03, T - H * 0.015)}
        for name, (x0, x1, y0, y1) in regs.items():
            w = min(cap, x1 - x0, (y1 - y0) / ratio)
            if w >= W * 0.3: out.append((w * (1.25 if (name == 'left') == (side == 0) and name != 'top' else 1.0), name, w, x0, x1, y0, y1))
        return sorted(out, reverse=True)

    def camera(self, c, e):
        side, p, k = self.timing(c, e)
        zt, px, py = self.corner(c, e, side)
        c.zoom(1 + (zt - 1) * k, px, py)
        e.cache['state'] = (side, p, k)

    def place(self, c, side):
        W, H = c.W, c.H; m = c.fw * 0.5
        regs = self.regions(W, H, (c.fx - m, c.fx + c.fw + m, c.fy - c.fh * 0.5, c.fy + c.fh * 1.1), side)
        if not regs: return None
        _, name, w, x0, x1, y0, y1 = regs[0]; h = w * 0.87
        if name == 'top': cx = (x0 + w / 2) if side == 0 else (x1 - w / 2); cy = (y0 + y1) / 2
        else: cx = (x0 + w / 2) if name == 'left' else (x1 - w / 2); cy = clamp(c.fcy - c.fh * 0.1, y0 + h / 2, y1 - h / 2)
        return cx, cy, w, h

    def front(self, c, e):
        side, p, k = e.cache.get('state', (0, 0, 0))
        kk = back_out((p - 0.22) / 0.25) * (1 - ease_inout((p - 0.74) / 0.16))
        if kk <= 0.01: return
        W, H = c.W, c.H; ar = lang(e) == 'ar'
        cols = [hexcol(x.strip(), GOLD) for x in str(e.get('colors', 'green|pink')).split('|')] + [GOLD, GOLD]
        acc = cols[side]
        labels = [s.strip() for s in str(e.get('text', 'المتابعين|المشاهدات' if ar else 'Followers|Views')).split('|')] + ['', '']
        tos = [s.strip() for s in str(e.get('to', '197K|672K')).split('|')] + ['100', '100']
        pl = self.place(c, side)
        if not pl: return
        cx, cy, w, h = pl
        s = 0.75 + 0.25 * min(kk, 1.1); a = clamp(kk)
        glass(c.front, cx, cy, w * s, h * s, alpha=a, dark=0.12)
        card = Image.new('RGBA', (int(w), int(h)), (0, 0, 0, 0)); d = ImageDraw.Draw(card)
        gp = clamp((p - 0.3) / 0.4)
        card_text(d, (w * 0.08, h * 0.1), labels[side], ui_font(e, w * 0.075, 600), (255, 255, 255, 230))
        card_text(d, (w * 0.08, h * 0.2), count(tos[side], gp), font('inter', w * 0.17, 800), (255, 255, 255, 255))
        badge = e.get('growth', '+24%|+41%').split('|') + ['', '']
        card_text(d, (w * 0.92, h * 0.12), badge[side], font('inter', w * 0.065, 700), acc + (255,), 'ra')
        x0, x1, y0, y1 = w * 0.08, w * 0.92, h * 0.5, h * 0.9
        for g in range(4):
            yy = y0 + (y1 - y0) * g / 3; d.line([(x0, yy), (x1, yy)], fill=(255, 255, 255, 40), width=1)
        if side == 0:
            n = 24; pts = []
            for j in range(n):
                tt = j / (n - 1); v = 0.12 + 0.78 * tt ** 1.7 + 0.05 * math.sin(tt * 9)
                pts.append((x0 + (x1 - x0) * tt, y1 - (y1 - y0) * v))
            m = max(2, int(n * gp))
            poly = pts[:m] + [(pts[m - 1][0], y1), (x0, y1)]
            area = Image.new('L', card.size, 0); ImageDraw.Draw(area).polygon(poly, fill=90)
            card.alpha_composite(solid(area.filter(ImageFilter.GaussianBlur(4)), acc))
            d = ImageDraw.Draw(card); d.line(pts[:m], fill=acc + (255,), width=max(4, int(w * 0.013)), joint='curve')
            ex, ey = pts[m - 1]; rr = w * 0.018
            d.ellipse([ex - rr * 2, ey - rr * 2, ex + rr * 2, ey + rr * 2], fill=acc + (70,)); d.ellipse([ex - rr, ey - rr, ex + rr, ey + rr], fill=(255, 255, 255, 255))
        else:
            vals = [0.3, 0.45, 0.4, 0.62, 0.55, 0.8, 1.0]; nb = len(vals); bw = (x1 - x0) / nb * 0.62
            for j, v in enumerate(vals):
                g = ease_out((gp * 1.4 - j * 0.08)); bh = (y1 - y0) * v * clamp(g)
                bx = x0 + (x1 - x0) * j / nb + (x1 - x0) / nb * 0.19
                d.rounded_rectangle([bx, y1 - bh, bx + bw, y1], bw * 0.3, fill=(acc + (255,)) if j == nb - 1 else (255, 255, 255, 150))
        paste(c.front, card.resize((int(w * s), int(h * s))), cx, cy, a)


# ================================================================= 7. مدار / orbit
@effect('orbit', 'مدار', 'Eight looks of you orbit your head in a tilted 3D ring: behind you at the top, passing under your chin at the front')
class Orbit(Base):
    def thumbs(self, c, e):
        if 'thumbs' in e.cache: return e.cache['thumbs']
        n = int(e.get('count', 8)); W = c.W
        tw = int(W * float(e.get('size', 0.22))); th = int(tw * 16 / 9)
        folder = e.get('images')
        imgs = []
        if folder and os.path.isdir(folder):
            for f in sorted(os.listdir(folder)):
                if f.lower().endswith(('.png', '.jpg', '.jpeg', '.webp')): imgs.append(np.asarray(Image.open(os.path.join(folder, f)).convert('RGB')))
        if not imgs:
            dur = SOURCE['dur'] or 5
            imgs = grab_frames([dur * (0.08 + 0.84 * j / max(1, n - 1)) for j in range(n)], 360, 640)
        looks = ['none', 'bw', 'warm', 'cool', 'none', 'bw', 'warm', 'pop']
        views = e.get('views', '12.4K|98K|1.1M|45K|230K|8.9K|512K|77K').split('|')
        out = []; acc = hexcol(e.get('accent'), GOLD)
        for j in range(n):
            src = imgs[j % len(imgs)].astype(np.float32); lk = looks[j % len(looks)]
            if lk == 'bw': src = grade(src, 'bw')
            elif lk == 'warm': src = grade(src, 'warm')
            elif lk == 'cool': src = np.clip((src * np.array([0.9, 1.0, 1.12]) - 128) * 1.1 + 128, 0, 255)
            elif lk == 'pop': src = np.clip((src - 128) * 1.25 + 128, 0, 255)
            h0, w0 = src.shape[:2]; tgt = 9 / 16
            if w0 / h0 > tgt: cw = int(h0 * tgt); src = src[:, (w0 - cw) // 2:(w0 - cw) // 2 + cw]
            else: ch = int(w0 / tgt); src = src[:ch]
            im = Image.fromarray(src.astype(np.uint8)).resize((tw, th), Image.LANCZOS).convert('RGBA')
            d = ImageDraw.Draw(im)
            gr = Image.linear_gradient('L').resize((tw, th // 3)); shade = Image.new('RGBA', (tw, th // 3), (0, 0, 0, 0)); shade.putalpha(gr.point(lambda v: int(v * 0.7)))
            im.alpha_composite(shade, (0, th - th // 3))
            vf = font('inter', tw * 0.11, 700); v = views[j % len(views)]
            d.polygon([(tw * 0.08, th * 0.905), (tw * 0.08, th * 0.955), (tw * 0.13, th * 0.93)], fill=(255, 255, 255, 255))
            d.text((tw * 0.17, th * 0.93), v, font=vf, fill=(255, 255, 255, 255), anchor='lm')
            d.rounded_rectangle([1, 1, tw - 2, th - 2], tw * 0.09, outline=acc + (255,), width=max(2, tw // 70))
            im.putalpha(Image.fromarray(np.minimum(np.asarray(im.getchannel('A')), np.asarray(rrect_mask(tw, th, tw * 0.09)))))
            out.append(im)
        e.cache['thumbs'] = out; return out
    def layout(self, c, e):
        lt = e.lt(c.t); th_ = self.thumbs(c, e); n = len(th_); W, H = c.W, c.H
        tw, th = th_[0].size
        grow = ease_out(lt / 0.6); fade = clamp((e.d - lt) / 0.3)
        cx = clamp(c.fcx, W * 0.42, W * 0.58)
        back_y = c.fy - H * 0.07
        front_y = c.fy + c.fh + H * 0.03 + th * 1.08 / 2
        cy, ry = (back_y + front_y) / 2, (front_y - back_y) / 2
        rx = W * float(e.get('radius', 0.41)) * (0.55 + 0.45 * grow)
        base = lt * 2 * math.pi * float(e.get('speed', 0.22)) + math.pi * 0.15
        items = []
        for j in range(n):
            th0 = base + 2 * math.pi * j / n
            z = math.cos(th0)
            x = cx + rx * math.sin(th0); y = cy + ry * z * (0.6 + 0.4 * grow)
            s = (0.62 + 0.42 * (z + 1) / 2) * (0.7 + 0.3 * grow)
            items.append((z, x, y, s, th_[j]))
        items.sort(key=lambda it: it[0])
        return items, grow * fade
    def behind(self, c, e):
        items, a = self.layout(c, e)
        for z, x, y, s, im in items:
            if z >= 0: continue
            self.card(c.behind, im, x, y, s, a * (0.75 + 0.25 * (z + 1)), dim=0.55 + 0.45 * (z + 1))
    def front(self, c, e):
        items, a = self.layout(c, e)
        for z, x, y, s, im in items:
            if z < 0: continue
            self.card(c.front, im, x, y, s, a, dim=1.0)
    @staticmethod
    def card(dst, im, x, y, s, a, dim):
        w, h = int(im.size[0] * s), int(im.size[1] * s)
        im2 = im.resize((w, h), Image.BILINEAR)
        if dim < 0.999:
            arr = np.asarray(im2, np.float32).copy(); arr[..., :3] *= dim; im2 = Image.fromarray(arr.astype(np.uint8), 'RGBA')
        sm = Image.new('L', (w + 80, h + 80), 0); sm.paste(im2.getchannel('A'), (40, 40))
        paste(dst, solid(sm.filter(ImageFilter.GaussianBlur(16)), (0, 0, 0), 0.45), x + w * 0.03, y + h * 0.05, a)
        paste(dst, im2, x, y, a)



# ================================================================= marker stickers (arrows, scribbles)
def bezier(p0, p1, p2, p3, n=40):
    out = []
    for i in range(n + 1):
        t = i / n; u = 1 - t
        out.append((u ** 3 * p0[0] + 3 * u * u * t * p1[0] + 3 * u * t * t * p2[0] + t ** 3 * p3[0],
                    u ** 3 * p0[1] + 3 * u * u * t * p1[1] + 3 * u * t * t * p2[1] + t ** 3 * p3[1]))
    return out

def marker_layer(W, H, strokes, color, width, prog, seed=1, head=True):
    """Hand-drawn marker strokes as a full-frame RGBA layer. strokes: list of point lists; prog 0..1 draws them in order."""
    im = Image.new('RGBA', (W, H), (0, 0, 0, 0)); d = ImageDraw.Draw(im); rnd = random.Random(seed)
    total = sum(len(s) for s in strokes); budget = int(total * clamp(prog)); last = None
    for s in strokes:
        if budget <= 1: break
        pts = s[:budget]; budget -= len(s)
        for pass_ in range(2):                                   # two slightly offset passes = marker texture
            jit = [(x + rnd.uniform(-1, 1) * width * 0.06, y + rnd.uniform(-1, 1) * width * 0.06) for x, y in pts]
            d.line(jit, fill=color + (235 if pass_ == 0 else 150,), width=int(width * (1 if pass_ == 0 else 0.8)), joint='curve')
            r = width / 2
            for x, y in (jit[0], jit[-1]): d.ellipse([x - r, y - r, x + r, y + r], fill=color + (235,))
        last = pts
    if head and last and prog >= 0.999 and len(last) > 3:            # arrow head at the end of the last stroke
        (x0, y0), (x1, y1) = last[-4], last[-1]
        ang = math.atan2(y1 - y0, x1 - x0); L = width * 3.2
        for da in (2.55, -2.55):
            d.line([(x1, y1), (x1 + L * math.cos(ang + da), y1 + L * math.sin(ang + da))], fill=color + (235,), width=int(width))
            d.ellipse([x1 + L * math.cos(ang + da) - width / 2, y1 + L * math.sin(ang + da) - width / 2,
                       x1 + L * math.cos(ang + da) + width / 2, y1 + L * math.sin(ang + da) + width / 2], fill=color + (235,))
    return im

def sticker_text(s, size, color, angle=0, stroke=None):
    f = font('ruqaa' if is_ar(s) else 'marker', size)
    m, ms = text_masks(s, f, int(size * 0.3), max(3, int(size * 0.09)))
    im = solid(ms, stroke or (255, 255, 255)); im = Image.alpha_composite(im, solid(m, color))
    return im.rotate(angle, resample=Image.BICUBIC, expand=True) if angle else im


# ================================================================= 8. عدّاد / counter
@effect('counter', 'عدّاد', 'A big liquid-glass card under your chin: the graph climbs, the number counts up, and a marker arrow points at it')
class Counter(Base):
    def front(self, c, e):
        a = e.env(c.t, 0.01, 0.3); lt = e.lt(c.t)
        k = back_out(lt / 0.45)
        if a <= 0 or k <= 0: return
        W, H = c.W, c.H; ar = lang(e) == 'ar'
        acc = hexcol(e.get('color'), BRIGHT['green']); stk = hexcol(e.get('sticker_color'), BRIGHT['yellow'])
        w, h = W * 0.84, W * 0.48
        cy = clamp(c.fy + c.fh + H * 0.045 + h / 2, h / 2 + H * 0.3, H * 0.94 - h / 2)
        s = 0.8 + 0.2 * min(k, 1.1); al = a * clamp(k)
        glass(c.front, W / 2, cy, w * s, h * s, alpha=al, dark=0.18)
        card = Image.new('RGBA', (int(w), int(h)), (0, 0, 0, 0)); d = ImageDraw.Draw(card)
        gp = clamp((lt - 0.3) / max(0.6, e.d * 0.55))
        lab = e.get('text', 'المتابعين' if ar else 'Followers'); lf = ui_font(e, w * 0.045, 600)
        if is_ar(lab): card_text(d, (w * 0.94, h * 0.1), lab, lf, (255, 255, 255, 230), 'ra')
        else: card_text(d, (w * 0.06, h * 0.1), lab, lf, (255, 255, 255, 230))
        frm, to = e.get('from', '0'), e.get('to', '1.2M')
        v0, _, _ = parse_num(frm); v1, suf, dec = parse_num(to)
        num = fmt_num(v0 + (v1 - v0) * ease_out(gp), suf, dec, v1)
        nf = font('inter', w * 0.13, 800)
        nx = w * 0.94 if is_ar(lab) else w * 0.06
        card_text(d, (nx, h * 0.19), num, nf, (255, 255, 255, 255), 'ra' if is_ar(lab) else 'la')
        gr = e.get('growth', '+38%'); gf = font('inter', w * 0.04, 800); gw = gf.getlength(gr) + w * 0.05
        gx = w * 0.06 if is_ar(lab) else w * 0.94 - gw
        d.rounded_rectangle([gx, h * 0.1, gx + gw, h * 0.1 + w * 0.07], w * 0.035, fill=acc + (255,))
        d.text((gx + gw / 2, h * 0.1 + w * 0.035), gr, font=gf, fill=(20, 20, 20, 255), anchor='mm')
        x0, x1, y0, y1 = w * 0.06, w * 0.94, h * 0.5, h * 0.9
        for g in range(4):
            yy = y0 + (y1 - y0) * g / 3; d.line([(x0, yy), (x1, yy)], fill=(255, 255, 255, 38), width=1)
        n = 40; pts = []
        for j in range(n):
            tt = j / (n - 1); v = 0.06 + 0.86 * tt ** 2.1 + 0.035 * math.sin(tt * 14)
            pts.append((x0 + (x1 - x0) * tt, y1 - (y1 - y0) * v))
        mm = max(2, int(n * gp))
        area = Image.new('L', card.size, 0); ImageDraw.Draw(area).polygon(pts[:mm] + [(pts[mm - 1][0], y1), (x0, y1)], fill=110)
        grad = Image.linear_gradient('L').resize(card.size).point(lambda v: 255 - v)
        area = Image.fromarray((np.asarray(area, np.float32) * np.asarray(grad, np.float32) / 255).astype(np.uint8))
        card.alpha_composite(solid(area, acc)); d = ImageDraw.Draw(card)
        glow = Image.new('RGBA', card.size, (0, 0, 0, 0)); ImageDraw.Draw(glow).line(pts[:mm], fill=acc + (200,), width=int(w * 0.025), joint='curve')
        card.alpha_composite(blur_rgba(glow, w * 0.01)); d = ImageDraw.Draw(card)
        d.line(pts[:mm], fill=acc + (255,), width=max(4, int(w * 0.01)), joint='curve')
        ex, ey = pts[mm - 1]; rr = w * 0.014
        d.ellipse([ex - rr * 2.4, ey - rr * 2.4, ex + rr * 2.4, ey + rr * 2.4], fill=acc + (80,)); d.ellipse([ex - rr, ey - rr, ex + rr, ey + rr], fill=(255, 255, 255, 255))
        paste(c.front, card.resize((int(w * s), int(h * s))), W / 2, cy, al)
        # marker arrow + note, pointing at the number
        ap = (lt - 0.75) / 0.45
        if ap > 0:
            note = e.get('note', 'في 30 يوم!' if ar else 'in 30 days!')
            rtl = is_ar(lab)
            nt = sticker_text(note, W * 0.062, stk, angle=-6 if rtl else 6, stroke=(30, 20, 15))
            card_top = cy - h / 2
            # note sits in the corner above the card, on the side away from the face
            right_side = c.fcx < W / 2 if not rtl else c.fcx < W / 2
            nx = (W * 0.97 - nt.size[0] / 2) if right_side else (W * 0.03 + nt.size[0] / 2)
            ny = card_top - nt.size[1] * 0.35
            num_x = (W / 2 + w / 2 - w * 0.3) if rtl else (W / 2 - w / 2 + w * 0.45)
            num_y = card_top + h * 0.27
            sx = nx - nt.size[0] * 0.45 if right_side else nx + nt.size[0] * 0.45
            sy = ny + nt.size[1] * 0.25
            path = bezier((sx, sy), (sx - (W * 0.08 if right_side else -W * 0.08), sy + W * 0.02),
                          (num_x + (W * 0.1 if right_side else -W * 0.1), num_y - W * 0.06), (num_x + (W * 0.03 if right_side else -W * 0.03), num_y - W * 0.01))
            paste(c.front, marker_layer(W, H, [path], stk, W * 0.011, ap, seed=3), W / 2, H / 2, a)
            pk = back_out((lt - 0.7) / 0.3)
            if pk > 0: paste(c.front, nt.resize((max(1, int(nt.size[0] * clamp(pk, 0, 1.2))), max(1, int(nt.size[1] * clamp(pk, 0, 1.2))))), nx, ny, a * clamp(pk))


# ================================================================= 9. شطب / strike
@effect('strike', 'شطب', 'A huge word wipes in behind your head, then a bright marker slash crosses it out; optionally a new word is scribbled in')
class Strike(Base):
    def word(self, c, e):
        if 'w' in e.cache: return e.cache['w']
        s = e.get('text', 'Boring'); ar = is_ar(s)
        f = fit_font('cairo' if ar else 'serif', s, c.W * 0.92, c.W * (0.36 if ar else 0.32), 1000 if ar else 900)
        m, ms = text_masks(s, f, 20, max(2, int(f.size * 0.02)))
        col = hexcol(e.get('word_color'), CREAM)
        im = Image.alpha_composite(solid(ms, (60, 36, 24), 0.9), solid(m, col))
        e.cache['w'] = (im, m, ar); return e.cache['w']
    def camera(self, c, e):
        lt = e.lt(c.t); at = float(e.get('at', 0.75))
        sh = (lt - at - 0.18)
        if 0 < sh < 0.22:
            amp = c.W * 0.012 * (1 - sh / 0.22)
            c.transform(np.array([[1, 0, amp * math.sin(sh * 90)], [0, 1, amp * math.cos(sh * 70)]], np.float32))
    def behind(self, c, e):
        a = e.env(c.t, 0.01, 0.25); lt = e.lt(c.t)
        if a <= 0: return
        W, H = c.W, c.H; im, m, ar = self.word(c, e)
        cy = clamp(c.fy - im.size[1] * 0.15, im.size[1] * 0.5 + H * 0.03, H * 0.42)
        wp = ease_out(lt / 0.4)
        w, h = im.size; cut = int(w * wp)
        if cut < 2: return
        part = im.crop((w - cut, 0, w, h)) if ar else im.crop((0, 0, cut, h))
        px = (W / 2 + w / 2 - cut / 2) if ar else (W / 2 - w / 2 + cut / 2)
        sh = solid(part.getchannel('A').filter(ImageFilter.GaussianBlur(14)), (20, 10, 5), 0.6)
        paste(c.behind, sh, px + 8, cy + 12, a); paste(c.behind, part, px, cy, a)
        at = float(e.get('at', 0.75)); sp = (lt - at) / 0.18
        if sp > 0:
            col = hexcol(e.get('color'), BRIGHT['red'])
            # the slash: slightly tilted, ink extends past the word
            x0, x1 = W / 2 - w * 0.52, W / 2 + w * 0.52; y0, y1 = cy + h * 0.06, cy - h * 0.04
            if ar: x0, x1, y0, y1 = x1, x0, y1, y0
            path = bezier((x0, y0), (x0 + (x1 - x0) * 0.35, y0 - h * 0.05), (x0 + (x1 - x0) * 0.65, y1 + h * 0.03), (x1, y1), 50)
            paste(c.behind, marker_layer(W, H, [path], col, h * 0.11, sp, seed=7, head=False), W / 2, H / 2, a)
        e.cache['cy'] = cy
    def front(self, c, e):
        new = e.get('new')
        if not new: return
        a = e.env(c.t, 0.01, 0.25); lt = e.lt(c.t); at = float(e.get('at', 0.75))
        k = back_out((lt - at - 0.3) / 0.3)
        if a <= 0 or k <= 0: return
        W, H = c.W, c.H; col = hexcol(e.get('new_color'), BRIGHT['pink'])
        im, m, ar = self.word(c, e); cy = e.cache.get('cy', H * 0.2)
        st = sticker_text(new, W * 0.12, col, angle=-7 if not ar else 7, stroke=(255, 255, 255))
        ty = max(st.size[1] / 2 + H * 0.02, cy - im.size[1] * 0.55)
        tx = W * 0.7 if not ar else W * 0.3
        sc = clamp(k, 0, 1.15)
        paste(c.front, st.resize((max(1, int(st.size[0] * sc)), max(1, int(st.size[1] * sc)))), tx, ty, a * clamp(k))


# ================================================================= 10. كولاج / collage
@effect('collage', 'كولاج', 'Black and white you, a giant bright word glowing behind your head, three bold lines slam in with a camera shake and film grain')
class Collage(Base):
    def slams(self, e):
        n = len(self.lines(e)); return [0.0] + [0.35 + 0.25 * i for i in range(n)]
    def lines(self, e):
        return [s.strip() for s in str(e.get('lines', 'خطوة وحدة.|كل المنصات.|بلا حدود.' if is_ar(e.get('text', '')) else 'One clip.|Every platform.|Zero limits.')).split('|') if s.strip()]
    def camera(self, c, e):
        a = e.env(c.t, 0.06, 0.2); lt = e.lt(c.t)
        c.img = grade(c.img, 'bw', a)
        for t0 in self.slams(e):
            sh = lt - t0 - 0.12
            if 0 < sh < 0.18:
                amp = c.W * 0.014 * (1 - sh / 0.18)
                c.transform(np.array([[1, 0, amp * math.sin(sh * 110)], [0, 1, amp * math.cos(sh * 95)]], np.float32))
    def behind(self, c, e):
        a = e.env(c.t, 0.06, 0.2); lt = e.lt(c.t)
        if a <= 0: return
        W, H = c.W, c.H; c.behind[:] = c.behind * (1 - 0.45 * a)
        if 'word' not in e.cache:
            s = e.get('text', 'VIRAL'); col = hexcol(e.get('color'), BRIGHT['pink'])
            f = fit_font('cairo' if is_ar(s) else 'anton', s, W * 0.96, W * 0.42, 1000 if is_ar(s) else None)
            m = text_mask(s, f, pad=int(W * 0.06))
            glow = solid(m.filter(ImageFilter.GaussianBlur(W * 0.03)), col, 0.9)
            e.cache['word'] = (Image.alpha_composite(glow, solid(m, col)), m.size)
        im, (w, h) = e.cache['word']
        k = ease_out(lt / 0.18); sc = 1.35 - 0.35 * k
        cy = clamp(c.fy - h * 0.12, h * 0.42, H * 0.4)
        paste(c.behind, im.resize((int(w * sc), int(h * sc))), W / 2, cy, a * clamp(k * 1.5))
    def front(self, c, e):
        a = e.env(c.t, 0.06, 0.2); lt = e.lt(c.t)
        if a <= 0: return
        W, H = c.W, c.H; lines = self.lines(e); col = hexcol(e.get('color'), BRIGHT['pink'])
        y = H * float(e.get('lines_y', 0.7))
        for i, s in enumerate(lines):
            t0 = 0.35 + 0.25 * i; k = ease_out((lt - t0) / 0.14)
            f = fit_font('cairo' if is_ar(s) else 'inter', s, W * 0.86, W * 0.1, 900)
            m = text_mask(s, f, pad=10); w, h = m.size
            if k > 0:
                fill = col if i == 1 else (255, 255, 255)
                im = Image.alpha_composite(solid(m.filter(ImageFilter.GaussianBlur(10)), (0, 0, 0), 0.7), solid(m, fill))
                sc = 1.6 - 0.6 * k
                x = (W * 0.93 - w / 2) if is_ar(s) else (W * 0.07 + w / 2)
                paste(c.front, im.resize((max(1, int(w * sc)), max(1, int(h * sc)))), x, y, a * clamp(k * 1.4))
            y += h * 0.92
        tag = e.get('tag', '● REC  ·  2026')
        tf = font('inter', W * 0.028, 700)
        paste(c.front, solid(text_mask(tag, tf, pad=4), col), W * 0.07 + text_w(tf, tag) / 2, H * 0.955, a)
        if 'grain' not in e.cache:
            rng = np.random.default_rng(5); e.cache['grain'] = [rng.normal(0, 9, (H // 2, W // 2)).astype(np.float32) for _ in range(4)]
        g = cv2.resize(e.cache['grain'][int(lt * 24) % 4], (W, H), interpolation=cv2.INTER_NEAREST)
        c.front[:] = np.clip(c.front + g[..., None] * a, 0, 255)


# ================================================================= tools: كومنت / comment, ستوديو / studio
@effect('comment', 'كومنت', 'End card: "Comment «WORD»" with your looks popping in as a grid and a marker arrow (covers the video while it shows)')
class Comment(Base):
    def thumbs(self, c, e, tw, th):
        if 'th' in e.cache: return e.cache['th']
        folder = e.get('images'); imgs = []
        if folder and os.path.isdir(folder):
            for f in sorted(os.listdir(folder)):
                if f.lower().endswith(('.png', '.jpg', '.jpeg', '.webp')): imgs.append(np.asarray(Image.open(os.path.join(folder, f)).convert('RGB')))
        if not imgs:
            dur = SOURCE['dur'] or 5; imgs = grab_frames([dur * (0.05 + 0.8 * j / 9) for j in range(10)], 360, 640)
        out = []; looks = ['none', 'bw', 'warm', 'cool', 'pop']
        for j, im in enumerate(imgs[:10]):
            src = im.astype(np.float32); lk = looks[j % 5]
            if lk == 'bw': src = grade(src, 'bw')
            elif lk == 'warm': src = grade(src, 'warm')
            elif lk == 'cool': src = np.clip((src * np.array([0.88, 1.0, 1.15]) - 128) * 1.1 + 128, 0, 255)
            elif lk == 'pop': src = np.clip((src - 128) * 1.3 + 128, 0, 255)
            h0, w0 = src.shape[:2]; zz = 1 + 0.25 * (j % 3)                    # vary the framing too
            ch, cw = int(h0 / zz), int(w0 / zz); y0 = int((h0 - ch) * 0.3); x0 = (w0 - cw) // 2
            t = Image.fromarray(src[y0:y0 + ch, x0:x0 + cw].astype(np.uint8)).resize((tw, th), Image.LANCZOS).convert('RGBA')
            t.putalpha(rrect_mask(tw, th, tw * 0.1)); out.append(t)
        e.cache['th'] = out; return out
    def front(self, c, e):
        lt = e.lt(c.t); a = ease_out(lt / 0.25)
        if a <= 0: return
        W, H = c.W, c.H; word = e.get('text', 'STYLE'); ar = is_ar(word)
        bg = hexcol(e.get('bg'), CREAM); ink = hexcol(e.get('ink'), BROWN); col = hexcol(e.get('color'), BRIGHT['pink'])
        frame = np.empty_like(c.front); frame[:] = np.array(bg, np.float32)
        l1 = e.get('line1', 'اكتبولي' if ar else 'Comment'); l2 = e.get('line2', 'في الكومنت' if ar else '')
        sub = e.get('sub', 'ونبعثلكم الكل بالتفصيل' if ar else "and I'll send you everything")
        dy = (1 - ease_out(lt / 0.35)) * H * 0.02
        f1 = fit_font('cairo' if is_ar(l1) else 'serif', l1, W * 0.86, W * 0.1, 700); paste(frame, solid(text_mask(l1, f1, 6), ink), W / 2, H * 0.1 + dy)
        k = back_out((lt - 0.15) / 0.35)
        f2 = fit_font('cairo' if ar else 'serif-it', f'«{word}»' if ar else f'“{word}”', W * 0.9, W * 0.17, 900 if ar else 800)
        wm = text_mask(f'«{word}»' if ar else f'“{word}”', f2, 10)
        if k > 0:
            wi = solid(wm, col); sc = clamp(k, 0, 1.15)
            paste(frame, wi.resize((max(1, int(wi.size[0] * sc)), max(1, int(wi.size[1] * sc)))), W / 2, H * 0.205, clamp(k))
        y = H * 0.29
        if l2:
            f3 = fit_font('cairo' if is_ar(l2) else 'serif', l2, W * 0.8, W * 0.075, 700); paste(frame, solid(text_mask(l2, f3, 6), ink), W / 2, y + dy); y += H * 0.055
        fs = fit_font('cairo' if is_ar(sub) else 'inter', sub, W * 0.78, W * 0.042, 700)
        pw = text_w(fs, sub) + W * 0.09; ph = W * 0.085
        pill = Image.new('RGBA', (int(pw), int(ph)), (0, 0, 0, 0)); pd = ImageDraw.Draw(pill)
        pd.rounded_rectangle([0, 0, pw - 1, ph - 1], ph / 2, fill=ink + (255,)); pd.text((pw / 2, ph / 2), sub, font=fs, fill=bg + (255,), anchor='mm', **tkw(sub))
        paste(frame, pill, W / 2, y + ph * 0.3 + dy)
        tw, th = int(W * 0.17), int(W * 0.17 * 16 / 9); gap = W * 0.018
        gx = (W - (5 * tw + 4 * gap)) / 2 + tw / 2; gy = y + ph + H * 0.04 + th / 2
        for j, t in enumerate(self.thumbs(c, e, tw, th)):
            p = back_out((lt - 0.3 - j * 0.06) / 0.3)
            if p <= 0: continue
            sc = 0.7 + 0.3 * clamp(p, 0, 1.1); im = t.resize((int(tw * sc), int(th * sc)))
            x = gx + (j % 5) * (tw + gap); yy = gy + (j // 5) * (th + gap)
            sh = Image.new('L', (im.size[0] + 60, im.size[1] + 60), 0); sh.paste(im.getchannel('A'), (30, 30))
            paste(frame, solid(sh.filter(ImageFilter.GaussianBlur(12)), (60, 40, 30), 0.35), x + 4, yy + 10, clamp(p))
            paste(frame, im, x, yy, clamp(p))
        ap = (lt - 0.6) / 0.4
        if ap > 0:
            wx = W / 2 + (wm.size[0] / 2 + W * 0.02) * (-1 if ar else 1)
            sx = W * (0.12 if ar else 0.88); path = bezier((sx, H * 0.33), (sx, H * 0.27), (wx + (-1 if ar else 1) * W * 0.06, H * 0.25), (wx, H * 0.215))
            paste(frame, marker_layer(W, H, [path], hexcol(e.get('arrow_color'), BRIGHT['yellow']), W * 0.013, ap, seed=11), W / 2, H / 2)
        c.front[:] = c.front * (1 - a) + frame * a


@effect('studio', 'ستوديو', 'Typing screen: "the studio", your round photo, and a command typing itself before the next look (covers the video while it shows)')
class Studio(Base):
    def front(self, c, e):
        lt = e.lt(c.t); d = e.d; W, H = c.W, c.H
        if 'bg' not in e.cache:
            g = np.linspace(0, 1, H, dtype=np.float32)[:, None, None]
            bg = np.array(ESPRESSO, np.float32) * (1 - g) + np.array((44, 29, 21), np.float32) * g
            bg = np.repeat(bg, W, axis=1)
            glow = np.zeros((H, W), np.float32); cv2.ellipse(glow, (W // 2, H // 2), (int(W * 0.4), int(H * 0.25)), 0, 0, 360, 1.0, -1)
            glow = cv2.GaussianBlur(glow, (0, 0), W * 0.15)[..., None]
            e.cache['bg'] = bg * (1 - 0.55 * glow) + np.array((120, 78, 45), np.float32) * 0.55 * glow
            e.cache['av'] = face_chip(c, W * 0.14)
        frame = e.cache['bg'].copy(); acc = hexcol(e.get('color'), GOLD)
        title = e.get('title', 'the studio'); tf = font('serif-it' if not is_ar(title) else 'amiri', W * 0.06, 500 if not is_ar(title) else None)
        paste(frame, solid(text_mask(title, tf, 6), acc), W / 2, H * 0.13)
        lab = e.get('label', '')
        if lab: paste(frame, solid(text_mask(lab, font('inter', W * 0.028, 600), 4), (200, 180, 160)), W / 2, H * 0.172)
        cmd = e.get('text', '/style neon'); fs = W * 0.048
        while font('inter', fs, 600).getlength(cmd) > W * 0.5: fs -= 2
        f = font('inter', fs, 600)
        cw, ch = W * 0.84, W * 0.2; k = ease_out(lt / 0.2)
        card = Image.new('RGBA', (int(cw), int(ch)), (0, 0, 0, 0)); cd = ImageDraw.Draw(card)
        cd.rounded_rectangle([0, 0, cw - 1, ch - 1], ch * 0.23, fill=(58, 40, 30, 235), outline=acc + (200,), width=3)
        av = e.cache['av'].resize((int(ch * 0.7), int(ch * 0.7))); card.alpha_composite(av, (int(ch * 0.15), int(ch * 0.15)))
        tk = clamp((lt - 0.12) / max(0.3, d * 0.55)); txt = cmd[:int(round(len(cmd) * tk))]
        tx = ch * 1.0; cd.text((tx, ch / 2), txt, font=f, fill=CREAM + (255,), anchor='lm')
        if tk < 1 or int(lt * 4) % 2 == 0:
            xx = tx + f.getlength(txt) + 6; cd.rectangle([xx, ch / 2 - fs * 0.55, xx + 5, ch / 2 + fs * 0.55], fill=acc + (255,))
        br = ch * 0.22 * (0.88 if d * 0.75 < lt < d * 0.85 else 1); bx, by = cw - ch * 0.38, ch / 2
        cd.ellipse([bx - br, by - br, bx + br, by + br], fill=(acc if tk >= 1 else (120, 100, 80)) + (255,))
        cd.polygon([(bx, by - br * 0.45), (bx - br * 0.38, by + br * 0.05), (bx + br * 0.38, by + br * 0.05)], fill=ESPRESSO + (255,))
        cd.rectangle([bx - br * 0.11, by - br * 0.05, bx + br * 0.11, by + br * 0.48], fill=ESPRESSO + (255,))
        paste(frame, card, W / 2, H / 2 + (1 - k) * H * 0.03)
        fl = clamp((lt - (d - 0.12)) / 0.12)
        if fl > 0: frame = frame * (1 - 0.85 * fl) + np.array(CREAM, np.float32) * 0.85 * fl
        c.front[:] = frame


# ---------------------------------------------------------------- renderer
def probe(path):
    j = json.loads(subprocess.run(['ffprobe', '-v', 'error', '-select_streams', 'v:0', '-show_entries',
                                   'stream=width,height,r_frame_rate:format=duration', '-of', 'json', path],
                                  capture_output=True, check=True).stdout)
    s = j['streams'][0]; n, d = s['r_frame_rate'].split('/')
    return int(s['width']), int(s['height']), float(n) / float(d), float(j['format']['duration'])

def out_size(w, h, short):
    if w <= h: W = short; H = int(round(h * short / w / 2)) * 2
    else: H = short; W = int(round(w * short / h / 2)) * 2
    return W, H

def frames(path, W, H, fps, ss=0.0, dur=None):
    cmd = ['ffmpeg', '-v', 'error']
    if ss > 0: cmd += ['-ss', f'{ss:.3f}']
    cmd += ['-i', path]
    if dur: cmd += ['-t', f'{dur:.3f}']
    cmd += ['-vf', f'fps={fps},scale={W}:{H}:flags=bicubic', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-']
    p = subprocess.Popen(cmd, stdout=subprocess.PIPE, bufsize=10 ** 8)
    n = W * H * 3
    while True:
        b = p.stdout.read(n)
        if len(b) < n: break
        yield np.frombuffer(b, np.uint8).reshape(H, W, 3)
    p.wait()

HANDLERS = {}
def handler(e):
    if id(e) not in HANDLERS: HANDLERS[id(e)] = EFFECTS[e.name]()
    return HANDLERS[id(e)]

def render_frame(vis, fx, frame, t, fps):
    face, mask = vis.update(frame)
    c = Ctx(frame.astype(np.float32), mask, face, t, fps)
    c.person_light = None; c.person_dim = 1.0
    act = [(e, handler(e)) for e in fx if e.active(t)]
    for e, h in act: h.camera(c, e)
    c.behind = c.img.copy()
    for e, h in act: h.behind(c, e)
    person = c.img * c.person_dim
    if c.person_light is not None: person = np.minimum(255, person + c.person_light)
    m = c.mask[..., None]
    c.front = person * m + c.behind * (1 - m)
    for e, h in act: h.front(c, e)
    return np.clip(c.front, 0, 255).astype(np.uint8)

def load_plan(args):
    if args.plan:
        p = json.load(open(args.plan, encoding='utf-8'))
        items = p.get('effects', p) if isinstance(p, dict) else p
    else:
        d = {'fx': args.effect, 'start': args.start or 0, 'end': args.end if args.end is not None else 1e9}
        if args.text: d['text'] = args.text
        for kv in args.opt:
            k, _, v = kv.partition('='); d[k] = v
        items = [d]
    out = []
    for d in items:
        d = dict(d); d['fx'] = resolve(d['fx']); out.append(Fx(d))
    return out

def main():
    ap = argparse.ArgumentParser(description='Arabic-first video effects')
    ap.add_argument('effect', nargs='?'); ap.add_argument('input', nargs='?'); ap.add_argument('output', nargs='?')
    ap.add_argument('--plan'); ap.add_argument('--start', type=float); ap.add_argument('--end', type=float)
    ap.add_argument('--text'); ap.add_argument('--opt', action='append', default=[])
    ap.add_argument('--still'); ap.add_argument('--width', type=int, default=1080); ap.add_argument('--list', action='store_true')
    a = ap.parse_args()
    if a.list:
        for k, c in EFFECTS.items(): print(f'{k:10s} {c.ar:8s} {c.desc}')
        return
    if a.plan: a.input, a.output = a.effect, a.input
    fx = load_plan(a)
    w, h, fps, dur = probe(a.input); W, H = out_size(w, h, a.width)
    for e in fx: e.end = min(e.end, dur)
    SOURCE['path'], SOURCE['dur'] = a.input, dur
    vis = Vision(W, H)
    try:
        run(a, fx, vis, W, H, fps, dur)
    finally:
        try: vis.seg.close()
        except Exception: pass

def run(a, fx, vis, W, H, fps, dur):
    if a.still:
        base, ext = os.path.splitext(a.output)
        for ts in [float(x) for x in a.still.split(',')]:
            ss = max(0, ts - 0.4); last = None
            for i, fr in enumerate(frames(a.input, W, H, fps, ss, ts - ss + 0.5 / fps)):
                last = render_frame(vis, fx, fr, ss + i / fps, fps)
            Image.fromarray(last).save(f'{base}_{ts:.2f}{ext}'); print('Saved', f'{base}_{ts:.2f}{ext}')
        return
    tmp = a.output + '.video.mp4'
    enc = subprocess.Popen(['ffmpeg', '-v', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', f'{W}x{H}', '-r', str(fps),
                            '-i', '-', '-c:v', 'libx264', '-crf', '16', '-preset', 'medium', '-pix_fmt', 'yuv420p', tmp], stdin=subprocess.PIPE)
    total = int(dur * fps)
    for i, fr in enumerate(frames(a.input, W, H, fps)):
        enc.stdin.write(render_frame(vis, fx, fr, i / fps, fps).tobytes())
        if i % int(fps) == 0: print(f'\r{int(100 * i / max(1, total))}%', end='', flush=True)
    enc.stdin.close(); enc.wait()
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', tmp, '-i', a.input, '-map', '0:v', '-map', '1:a?', '-c:v', 'copy',
                    '-c:a', 'aac', '-b:a', '192k', '-shortest', '-movflags', '+faststart', a.output], check=True)
    os.remove(tmp); print('\nDone:', a.output)

if __name__ == '__main__':
    main()
