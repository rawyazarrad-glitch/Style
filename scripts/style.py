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

def hexcol(s, default):
    if not s: return default
    s = s.lstrip('#')
    return tuple(int(s[i:i + 2], 16) for i in (0, 2, 4)) if len(s) == 6 else default

# ---------------------------------------------------------------- maths
def clamp(x, a=0.0, b=1.0): return max(a, min(b, x))
def ease_out(t): t = clamp(t); return 1 - (1 - t) ** 3
def ease_inout(t): t = clamp(t); return t * t * (3 - 2 * t)
def back_out(t, s=1.6): t = clamp(t) - 1; return 1 + t * t * ((s + 1) * t + s)

# ---------------------------------------------------------------- fonts & text
FONT_FILES = {'cairo': 'Cairo.ttf', 'kufi': 'ReemKufi.ttf', 'amiri': 'Amiri-Bold.ttf', 'amiri-reg': 'Amiri-Regular.ttf',
              'ruqaa': 'ArefRuqaa-Bold.ttf', 'inter': 'Inter.ttf', 'serif-it': 'PlayfairDisplay-Italic.ttf', 'serif': 'PlayfairDisplay.ttf'}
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
