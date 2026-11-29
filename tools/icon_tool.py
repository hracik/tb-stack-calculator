#!/usr/bin/env python3
"""Icon tool for the Krappy Calculator: takes unit / epic icons from game screenshots the same way every time.

  python3 tools/icon_tool.py find SHOT.png
        finds the tier badges (the round II / III / ... circles) in a screenshot, prints them numbered and writes SHOT_find.png
        with the numbers drawn on, so you can see which one is which.

  python3 tools/icon_tool.py unit SHOT.png --badge 2 --style army  --to epicunit:candle:1      # one stack of an epic (the 1 = type: 0 melee, 1 ranged, 2 mounted, 3 flying)
  python3 tools/icon_tool.py unit SHOT.png --badge 1 --style sales --to merc:"Elder Witch"     # a mercenary / unit picture
        --badge  = the number from `find`, or x,y,r (centre and radius of the tier badge in pixels)
        --style  = which screen the card comes from: list (the troop list), army (the Start march screen, the number sits on a dark band at the bottom of the art)
                   or sales (the Sales / shop screen, the number sits on the art and the card has a parchment frame)
        --crop   = optional, "x0,x1,y0,y1" in units of the badge radius, measured from the badge centre (to override the style)
        The picture is cut from the art only (the number is left out), put into the standard frame (dark gold, 112 x 112) and gets the tier badge of
        the screenshot in the top left corner - the same as every other unit picture in the app. SHOT_<name>.png is written next to the app for a look.

  python3 tools/icon_tool.py epic SHOT.png --box x0,y0,x1,y1 --key candle
        the epic monster: the box is the golden frame of the epic picture (with its level badge). Writes the framed picture (120 px, the battle report)
        and the plain art (72 px, the picker and the summary).

  python3 tools/icon_tool.py event SHOT.png --box x0,y0,x1,y1 --name "Gold Rush"
        an event picture (a square picture in a thin gold frame, no badge: e.g. the title of a tournament in the game's Titles list, or a forest event):
        the box is the outer edge of the frame. Writes the plain art (the frame cut off, 72 px) into EVIC[name] of app.js.

  python3 tools/icon_tool.py res SHOT.png --box x0,y0,x1,y1 --name Silver
        a resource / reward picture (e.g. the silver coin of a battle report's "The attacker received"): the box goes round the item only (not its number).
        The item is cut out of its dark tile (GrabCut, the box edge as the background), so it gets a see-through background; written as a 72 px WebP with
        transparency into RESIC[name] of app.js. --ellipse: a round item (a coin) - its outline is the best fitting ellipse, drawn smooth.
        --stack: a pile of coins (the silver of a battle report) - the top coin's ellipse sliding down to the lowest coin of the pile.

All results go straight into app.js (ICD for mercenaries, EPIC_FR / EPIC_IC for epics) or pics.js (IC for troops, EPIC_UN for the epic troops) - nothing to paste. Needs Pillow (with AVIF), numpy, opencv.
"""
import sys, re, io, os, base64, argparse
import numpy as np
from PIL import Image, ImageDraw
import cv2

APP = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'app.js')
PICS = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'pics.js')      # 23.9.38 IC (troop pictures of the screenshot reader) and EPIC_UN (epic troop pictures) live in pics.js
OUT = 112
# the frame of the existing unit pictures, outside in, as they are in the app (sampled from them): RGBA - the two outer lines are (nearly) see-through,
# the picture is 6 px inside; so there is no black rim on a dark or light background
FRAME = [(4, 0, 0, 4), (6, 0, 0, 0), (17, 9, 0, 133), (42, 29, 10, 212), (88, 63, 33, 244), (101, 78, 36, 253)]
# art window, from the badge centre, in badge radii: x0, x1, y0, y1 (the part of the card that is only picture - no number, no frame)
STYLES = {'army': (0.29, 5.06, -0.19, 3.61), 'sales': (0.41, 4.78, -0.47, 3.91), 'list': (0.1, 5.0, -0.3, 4.75)}      # list = the troop list of the game (one troop per line, the name to the right of the picture)


def b64(im, fmt='AVIF', **k):
    o = io.BytesIO(); im.save(o, fmt, **k); return base64.b64encode(o.getvalue()).decode()


def find_badges(img):
    """The tier badges: a round, fully saturated coloured disc (green II, blue III ...) with a gold ring. Found by colour (circles in the colour mask) and checked
    for the gold ring around the disc, so round things inside the pictures do not fool it."""
    a = np.array(img.convert('RGB')); W = a.shape[1]
    hsv = cv2.cvtColor(a, cv2.COLOR_RGB2HSV)
    mask = ((hsv[..., 1] > 200) & (hsv[..., 2] > 40)).astype(np.uint8) * 255
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, np.ones((7, 7), np.uint8))
    cs = cv2.HoughCircles(cv2.GaussianBlur(mask, (5, 5), 0), cv2.HOUGH_GRADIENT, dp=1, minDist=int(W * 0.05), param1=100, param2=14,
                          minRadius=int(W * 0.016), maxRadius=int(W * 0.03))
    out = []
    yy, xx = np.mgrid[0:a.shape[0], 0:a.shape[1]]
    for x, y, r in (cs[0] if cs is not None else []):
        x, y, r = int(x), int(y), int(r)
        y0, y1, x0, x1 = max(y - 2 * r, 0), y + 2 * r, max(x - 2 * r, 0), x + 2 * r
        d = np.hypot(xx[y0:y1, x0:x1] - x, yy[y0:y1, x0:x1] - y)
        fill = (mask[y0:y1, x0:x1][d < r * 0.8] > 0).mean()
        ring = hsv[y0:y1, x0:x1][(d > r * 1.12) & (d < r * 1.4)]            # the ring: gold / yellow-brown, strongly lit
        gold = ((ring[:, 0] > 10) & (ring[:, 0] < 30) & (ring[:, 1] > 100)).mean() if len(ring) else 0
        if fill > 0.6 and gold > 0.4: out.append((x, y, int(round(r / 0.72))))
    # one badge can give several circles: keep the first of every group that overlaps
    keep = []
    for c in out:
        if all(np.hypot(c[0] - k[0], c[1] - k[1]) > c[2] * 0.8 for k in keep): keep.append(c)
    keep.sort(key=lambda c: (round(c[1] / (W * 0.1)), c[0]))
    return keep


def cmd_find(a):
    im = Image.open(a.shot).convert('RGB'); bs = find_badges(im)
    d = ImageDraw.Draw(im)
    for i, (x, y, r) in enumerate(bs, 1):
        print(f'{i}: x={x} y={y} r={r}')
        d.ellipse((x - r, y - r, x + r, y + r), outline=(255, 0, 255), width=3); d.text((x + r + 4, y - r), str(i), fill=(255, 255, 0))
    p = os.path.splitext(a.shot)[0] + '_find.png'; im.save(p); print('written', p)


def get_badge(im, spec):
    if ',' in spec:
        x, y, r = [int(float(v)) for v in spec.split(',')]; return x, y, r
    bs = find_badges(im); return bs[int(spec) - 1]


def circle(im, x, y, r):
    c = im.crop((x - r, y - r, x + r, y + r)); m = Image.new('L', (c.width * 4, c.height * 4), 0)
    ImageDraw.Draw(m).ellipse((0, 0, m.width - 1, m.height - 1), fill=255); return c, m.resize(c.size, Image.LANCZOS)


def clean_badge(im, x, y, r):                    # takes the old badge out of the picture so no ring peeks from under the new one
    arr = np.array(im); m = np.zeros(arr.shape[:2], np.uint8); cv2.circle(m, (x, y), int(r * 1.2), 255, -1)
    return Image.fromarray(cv2.inpaint(arr, m, 6, cv2.INPAINT_TELEA))


def make_unit(im, x, y, r, style, crop=None):
    x0, x1, y0, y1 = crop or STYLES[style]
    art = clean_badge(im, x, y, r).crop((round(x + x0 * r), round(y + y0 * r), round(x + x1 * r), round(y + y1 * r)))
    c = Image.new('RGBA', (OUT, OUT), (0, 0, 0, 0)); d = ImageDraw.Draw(c); n = len(FRAME)
    c.paste(art.resize((OUT - 2 * n, OUT - 2 * n), Image.LANCZOS).convert('RGBA'), (n, n))
    for i, col in enumerate(FRAME): d.rectangle((i, i, OUT - 1 - i, OUT - 1 - i), outline=col)
    b, m = circle(im, x, y, int(r * 0.88)); R = 15
    c.paste(b.resize((2 * R, 2 * R), Image.LANCZOS), (1, 1), m.resize((2 * R, 2 * R), Image.LANCZOS))
    return c


def put(js, pat, new):
    js2, n = re.subn(pat, lambda m: m.group(1) + new, js, 1)
    if n != 1: raise SystemExit('could not place it in app.js: ' + pat)
    return js2


def cmd_unit(a):
    im = Image.open(a.shot).convert('RGB'); x, y, r = get_badge(im, a.badge)
    crop = [float(v) for v in a.crop.split(',')] if a.crop else None
    ic = make_unit(im, x, y, r, a.style, crop); data = 'data:image/avif;base64,' + b64(ic, quality=75)
    kind, *rest = a.to.split(':'); FILE = PICS if kind in ('troop', 'epicunit') else APP
    js = open(FILE, encoding='utf-8').read()
    if kind == 'preview':                         # only the picture (PNG, 112 px, see-through edge), nothing is written into app.js
        p = os.path.splitext(a.shot)[0] + '_' + re.sub(r'\W+', '_', rest[0]) + '.png'; ic.save(p); print('written', p); return
    if kind == 'merc':                            # a mercenary / unit picture: ICD
        name = rest[0]
        if f'"{name}":"data:image' in js: js = re.sub(r'("%s":")data:image/[^"]+' % re.escape(name), lambda m: m.group(1) + data, js, 1)
        else: js = js.replace('const ICD={', 'const ICD={"%s":"%s",' % (name, data), 1)
    elif kind == 'troop':                         # a regular troop picture: IC
        name = rest[0]
        if re.search(r'"%s": ?"data:image' % re.escape(name), js): js = re.sub(r'("%s": ?")data:image/[^"]+' % re.escape(name), lambda m: m.group(1) + data, js, 1)
        else: js = js.replace('const IC={', 'const IC={"%s": "%s",' % (name, data), 1)
    elif kind == 'epicunit':                      # one stack of an epic: EPIC_UN[epic][type]
        key, ty = rest[0], rest[1]
        m = re.search(r'(const EPIC_UN=\{(?:.*?,)?%s:\{)([^}]*)\}' % re.escape(key), js)
        if m:
            parts = dict(re.findall(r'(\d):("data:image/[^"]+")', m.group(2))); parts[ty] = '"%s"' % data
            body = ','.join('%s:%s' % (k, parts[k]) for k in sorted(parts))
            js = js[:m.start()] + m.group(1) + body + '}' + js[m.end():]
        else: js = js.replace('const EPIC_UN={', 'const EPIC_UN={%s:{%s:"%s"},' % (key, ty, data), 1)
    else: raise SystemExit('--to must be merc:NAME, troop:NAME or epicunit:KEY:TYPE')
    open(FILE, 'w', encoding='utf-8').write(js)
    p = os.path.splitext(a.shot)[0] + '_' + re.sub(r'\W+', '_', a.to) + '.png'; bg = Image.new('RGBA', (224, 224), (60, 60, 60, 255)); bg.alpha_composite(ic.resize((224, 224), Image.LANCZOS)); bg.convert('RGB').save(p)
    print('put into app.js:', a.to, '| preview', p)


def cmd_epic(a):
    im = Image.open(a.shot).convert('RGB'); x0, y0, x1, y1 = [int(v) for v in a.box.split(',')]
    box = im.crop((x0, y0, x1, y1)); w, h = box.size
    fr = box.resize((120, 120), Image.LANCZOS)
    ic = box.crop((int(w * .17), int(h * .21), int(w * .79), int(h * .83))).resize((72, 72), Image.LANCZOS)      # the plain art inside the frame, no badge
    js = open(APP, encoding='utf-8').read()
    for var, im2, fmt, mime in (('EPIC_FR', fr, 'AVIF', 'avif'), ('EPIC_IC', ic, 'JPEG', 'jpeg')):
        d = 'data:image/%s;base64,%s' % (mime, b64(im2, fmt, quality=80))
        if re.search(r'const %s=\{(?:.*?,)?%s:"' % (var, a.key), js): js = re.sub(r'(const %s=\{(?:.*?,)?%s:")[^"]+' % (var, a.key), lambda m: m.group(1) + d, js, 1)
        else: js = js.replace('const %s={' % var, 'const %s={%s:"%s",' % (var, a.key, d), 1)
    open(APP, 'w', encoding='utf-8').write(js)
    p = os.path.splitext(a.shot)[0] + '_epic_' + a.key + '.png'
    c = Image.new('RGB', (260, 130), (40, 40, 40)); c.paste(fr, (0, 5)); c.paste(ic.resize((120, 120)), (135, 5)); c.save(p); print('put into app.js: epic', a.key, '| preview', p)


def cmd_event(a):
    im = Image.open(a.shot).convert('RGB'); x0, y0, x1, y1 = [int(v) for v in a.box.split(',')]
    box = im.crop((x0, y0, x1, y1)); w, h = box.size; k = 0.05      # the frame: about 5 % of the picture on every side
    ic = box.crop((round(w * k), round(h * k), round(w * (1 - k)), round(h * (1 - k)))).resize((72, 72), Image.LANCZOS)
    d = 'data:image/jpeg;base64,' + b64(ic, 'JPEG', quality=82)
    js = open(APP, encoding='utf-8').read(); n = a.name
    if re.search(r'const EVIC=\{(?:.*?,)?"%s":"' % re.escape(n), js): js = re.sub(r'(const EVIC=\{(?:.*?,)?"%s":")[^"]+' % re.escape(n), lambda m: m.group(1) + d, js, 1)
    elif 'const EVIC={' in js: js = js.replace('const EVIC={', 'const EVIC={"%s":"%s",' % (n, d), 1)
    else: raise SystemExit('const EVIC={...} not found in app.js')
    open(APP, 'w', encoding='utf-8').write(js)
    p = os.path.splitext(a.shot)[0] + '_event_' + re.sub(r'\W+', '_', n) + '.png'
    c = Image.new('RGB', (260, 130), (40, 40, 40)); c.paste(box.resize((120, 120), Image.LANCZOS), (0, 5)); c.paste(ic.resize((120, 120)), (135, 5)); c.save(p); print('put into app.js: event', n, '| preview', p)


def cmd_res(a):
    im = cv2.imread(a.shot); x0, y0, x1, y1 = [int(v) for v in a.box.split(',')]
    box = im[y0:y1, x0:x1].copy(); h, w = box.shape[:2]
    mask = np.zeros((h, w), np.uint8); bgd = np.zeros((1, 65), np.float64); fgd = np.zeros((1, 65), np.float64)
    cv2.grabCut(box, mask, (2, 2, w - 4, h - 4), bgd, fgd, 8, cv2.GC_INIT_WITH_RECT)
    fg = np.where((mask == cv2.GC_FGD) | (mask == cv2.GC_PR_FGD), 255, 0).astype(np.uint8)
    n, lab, st, _ = cv2.connectedComponentsWithStats(fg)
    if n > 1: big = 1 + int(np.argmax(st[1:, cv2.CC_STAT_AREA])); fg = np.where(lab == big, 255, 0).astype(np.uint8)      # the item only: the biggest piece
    fg = cv2.morphologyEx(fg, cv2.MORPH_CLOSE, np.ones((3, 3), np.uint8))
    if a.ellipse or a.stack:      # a round item (a coin): the outline is the ellipse that fits the cut-out best, drawn smooth (8x) - no ragged edge, no crumbs
        cs, _ = cv2.findContours(fg, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE); (cx, cy), (ea, eb), ang = cv2.fitEllipse(max(cs, key=cv2.contourArea)); ea += 2; eb += 2      # + the bright rim
        dx = dy = 0
        if a.stack:      # a pile of coins: the coins below show as lit rims to the lower right of the top coin (brighter than the tile); the pile is the top coin sliding down to the lowest coin
            L = cv2.cvtColor(box, cv2.COLOR_BGR2GRAY).astype(float); bl = np.median(np.concatenate([L[:2].ravel(), L[:, :2].ravel(), L[:, -2:].ravel()]))
            te = np.zeros((h, w), np.uint8); cv2.ellipse(te, ((cx, cy), (ea, eb), ang), 1, -1)
            br = ((L > bl + 28) & (te == 0)).astype(np.uint8); br[:3, :] = 0; br[-3:, :] = 0; br[:, :3] = 0; br[:, -3:] = 0      # not the tile's edge
            n2, lab2, st2, _ = cv2.connectedComponentsWithStats(br * 255); keep = np.isin(lab2, [k for k in range(1, n2) if st2[k, cv2.CC_STAT_AREA] >= 4])
            if keep.any():
                ys, xs = np.where(keep); pe = cv2.ellipse2Poly((int(cx * 16), int(cy * 16)), (int(ea * 8), int(eb * 8)), int(ang), 0, 360, 2) / 16.0
                dx = max(0.0, xs.max() + 0.5 - pe[:, 0].max()); dy = max(0.0, ys.max() + 0.5 - pe[:, 1].max())
        big8 = np.zeros((h * 8, w * 8), np.uint8)
        for k in np.linspace(0, 1, 12 if (dx or dy) else 1): cv2.ellipse(big8, (((cx + dx * k) * 8, (cy + dy * k) * 8), (ea * 8, eb * 8), ang), 255, -1, cv2.LINE_AA)
        al = cv2.resize(big8, (w, h), interpolation=cv2.INTER_AREA)
    else: al = cv2.GaussianBlur(fg, (3, 3), 0)      # soft edge
    ys, xs = np.where(al > 8); ty, by, lx, rx = ys.min(), ys.max() + 1, xs.min(), xs.max() + 1
    rgba = cv2.cvtColor(box, cv2.COLOR_BGR2RGBA); rgba[:, :, 3] = al; rgba = rgba[ty:by, lx:rx]
    hh, ww = rgba.shape[:2]; S = max(hh, ww); sq = np.zeros((S, S, 4), np.uint8); sq[(S - hh) // 2:(S - hh) // 2 + hh, (S - ww) // 2:(S - ww) // 2 + ww] = rgba
    ic = Image.fromarray(sq, 'RGBA').resize((72, 72), Image.LANCZOS)
    d = 'data:image/webp;base64,' + b64(ic, 'WEBP', quality=88)
    js = open(APP, encoding='utf-8').read(); n = a.name
    if re.search(r'const RESIC=\{(?:.*?,)?"%s":"' % re.escape(n), js): js = re.sub(r'(const RESIC=\{(?:.*?,)?"%s":")[^"]+' % re.escape(n), lambda m: m.group(1) + d, js, count=1)
    elif 'const RESIC={' in js: js = js.replace('const RESIC={', 'const RESIC={"%s":"%s",' % (n, d), 1)
    else: raise SystemExit('const RESIC={...} not found in app.js')
    open(APP, 'w', encoding='utf-8').write(js)
    p = os.path.splitext(a.shot)[0] + '_res_' + re.sub(r'\W+', '_', n) + '.png'
    c = Image.new('RGBA', (390, 130), (40, 40, 40, 255)); c.paste(Image.fromarray(cv2.cvtColor(box, cv2.COLOR_BGR2RGB)).resize((120, 120), Image.LANCZOS), (0, 5))
    big = ic.resize((120, 120), Image.LANCZOS); c.alpha_composite(big, (135, 5)); lt = Image.new('RGBA', (120, 120), (240, 232, 214, 255)); lt.alpha_composite(big); c.paste(lt, (265, 5))
    c.convert('RGB').save(p); print('put into app.js: res', n, '| preview', p, '(original, on dark, on light)')


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); sp = ap.add_subparsers(dest='c', required=True)
    f = sp.add_parser('find'); f.add_argument('shot'); f.set_defaults(fn=cmd_find)
    u = sp.add_parser('unit'); u.add_argument('shot'); u.add_argument('--badge', required=True); u.add_argument('--style', choices=list(STYLES), default='army')
    u.add_argument('--to', required=True); u.add_argument('--crop'); u.set_defaults(fn=cmd_unit)
    e = sp.add_parser('epic'); e.add_argument('shot'); e.add_argument('--box', required=True); e.add_argument('--key', required=True); e.set_defaults(fn=cmd_epic)
    v = sp.add_parser('event'); v.add_argument('shot'); v.add_argument('--box', required=True); v.add_argument('--name', required=True); v.set_defaults(fn=cmd_event)
    r = sp.add_parser('res'); r.add_argument('shot'); r.add_argument('--box', required=True); r.add_argument('--name', required=True); r.add_argument('--ellipse', action='store_true'); r.add_argument('--stack', action='store_true'); r.set_defaults(fn=cmd_res)
    a = ap.parse_args(); a.fn(a)
