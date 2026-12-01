#!/usr/bin/env python3
"""
bbrender.py — renderizador software em Python puro para pré-visualizar o modelo
(sem abrir o Blockbench). Ortográfico, z-buffer, textura NEAREST, luz flat.

Assim o agente "vê" o resultado: renders de frente/lado/iso + folha de contato.

Uso:
    from bbrender import render, render_sheet
    render(model, "preview.png", view="iso", size=384)
    render_sheet(model, "sheet.png")          # frente + iso + lado

    # prova de pintura (SEM luz própria — texel cru):
    from bbrender import render_flat, render_flat_sheet
    render_flat(model, "cor.png", view="iso", size=384)
    render_flat_sheet(model, "cor_sheet.png")  # mesmas views, unlit

Views: front, back, side (leste), left, top, iso, hero (3/4 baixo).

Regra: forma/volume -> render + render_wire | cor/pintura -> render_flat.
O `render` aplica lambert e ACHATA degraus de valor; preview com luz não é
prova de pintura.
"""

import math
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bbtex  # noqa: E402

VIEWS = {
    # nome: (direção modelo->câmera, up hint)
    "front": ((0.0, 0.0, -1.0), (0.0, 1.0, 0.0)),
    "back": ((0.0, 0.0, 1.0), (0.0, 1.0, 0.0)),
    "side": ((1.0, 0.0, 0.0), (0.0, 1.0, 0.0)),
    "left": ((-1.0, 0.0, 0.0), (0.0, 1.0, 0.0)),
    "top": ((0.0, 1.0, 0.0), (0.0, 0.0, -1.0)),
    "iso": ((0.8, 0.7, -1.0), (0.0, 1.0, 0.0)),
    "hero": ((0.7, -0.35, -1.0), (0.0, 1.0, 0.0)),
}


def _norm(v):
    ln = math.sqrt(v[0] * v[0] + v[1] * v[1] + v[2] * v[2])
    return (v[0] / ln, v[1] / ln, v[2] / ln) if ln > 1e-12 else (0.0, 0.0, 1.0)


def _cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def _dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _sub(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def _baked(model_or_baked):
    if hasattr(model_or_baked, "bake"):
        return model_or_baked.bake()
    return model_or_baked


def _tex_from_baked(baked):
    png = baked.get("png")
    if not png:
        return None
    return bbtex.decode_png(png)


def _light_dir():
    return _norm((0.35, 0.85, 0.45))


def render(model_or_baked, path, view="iso", size=384, bg=(0, 0, 0, 0), zoom=1.0,
           ambient=0.58, key=0.45, fill=0.18, supersample=2, outline=False,
           perspective=None):
    """Renderiza uma view para PNG. bg: RGBA (padrão transparente).

    perspective: None = ortográfica (padrão, boa p/ conferir proporção).
    Um número (ex.: 2.5 × altura do modelo) liga projeção em perspectiva — é o
    que mostra se a silhueta "lê" de verdade e revela volume que a ortográfica
    achata. Use 8–20 para um modelo de 16u.
    """
    baked = _baked(model_or_baked)
    tris = baked["tris"]
    tex_w = baked.get("tex_w") or 16
    tex_h = baked.get("tex_h") or 16
    tex = _tex_from_baked(baked)
    cam, up_hint = VIEWS[view]
    back = _norm(cam)
    right = _norm(_cross(up_hint, back))
    up = _norm(_cross(back, right))

    # superseample pra bordas menos serrilhadas
    ss = max(1, int(supersample))
    W = size * ss
    H = size * ss

    zc = None
    if perspective:
        pts0 = [p for (p0, p1, p2, *_uv) in tris for p in (p0, p1, p2)]
        if pts0:
            zc = sum(_dot(p, back) for p in pts0) / len(pts0)

    def proj(p):
        x, y, z = _dot(p, right), _dot(p, up), _dot(p, back)
        if perspective:
            k = perspective / max(perspective + (z - zc), 1e-3)
            return (x * k, y * k, z)
        return (x, y, z)

    # fit
    pts = []
    for (p0, p1, p2, *_uv) in tris:
        pts.extend((proj(p0), proj(p1), proj(p2)))
    if not pts:
        raise ValueError("modelo vazio")
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    span_x = max(max(xs) - min(xs), 1e-6)
    span_y = max(max(ys) - min(ys), 1e-6)
    margin = 0.06
    scale = min(W * (1 - 2 * margin) / span_x, H * (1 - 2 * margin) / span_y) * zoom
    cx = (min(xs) + max(xs)) / 2
    cy = (min(ys) + max(ys)) / 2
    ox = W / 2 - cx * scale
    oy = H / 2 + cy * scale

    def to_screen(p):
        sx, sy, d = proj(p)
        return (sx * scale + ox, oy - sy * scale, d)

    zbuf = [-1e30] * (W * H)
    color = bytearray(bytes(bg) * (W * H))
    L1 = _norm((0.45, 0.8, -0.55))
    L2 = _norm((-0.5, 0.25, -0.6))

    for (p0, p1, p2, uv0, uv1, uv2) in tris:
        x0, y0, d0 = to_screen(p0)
        x1, y1, d1 = to_screen(p1)
        x2, y2, d2 = to_screen(p2)
        n = _norm(_cross(_sub(p1, p0), _sub(p2, p0)))
        lam = (ambient
               + key * max(0.0, _dot(n, L1))
               + fill * max(0.0, _dot(n, L2)))
        lam = min(1.15, lam)
        minx = max(0, int(min(x0, x1, x2)))
        maxx = min(W - 1, int(max(x0, x1, x2)) + 1)
        miny = max(0, int(min(y0, y1, y2)))
        maxy = min(H - 1, int(max(y0, y1, y2)) + 1)
        if minx > maxx or miny > maxy:
            continue
        area = (x1 - x0) * (y2 - y0) - (x2 - x0) * (y1 - y0)
        if abs(area) < 1e-9:
            continue
        inv = 1.0 / area
        for py in range(miny, maxy + 1):
            row = py * W
            for px_ in range(minx, maxx + 1):
                w0 = ((x1 - px_) * (y2 - py) - (x2 - px_) * (y1 - py)) * inv
                w1 = ((x2 - px_) * (y0 - py) - (x0 - px_) * (y2 - py)) * inv
                w2 = 1.0 - w0 - w1
                if w0 < -1e-6 or w1 < -1e-6 or w2 < -1e-6:
                    continue
                depth = w0 * d0 + w1 * d1 + w2 * d2
                if depth <= zbuf[row + px_]:
                    continue
                u = w0 * uv0[0] + w1 * uv1[0] + w2 * uv2[0]
                v = w0 * uv0[1] + w1 * uv1[1] + w2 * uv2[1]
                if tex:
                    tx = min(tex_w - 1, max(0, int(u)))
                    ty = min(tex_h - 1, max(0, int(v)))
                    t = (ty * tex_w + tx) * 4
                    r, g, b, a = tex["rgba"][t:t + 4]
                    if a == 0:
                        continue
                else:
                    r, g, b, a = 200, 200, 200, 255
                i = (row + px_) * 4
                color[i] = min(255, int(r * lam))
                color[i + 1] = min(255, int(g * lam))
                color[i + 2] = min(255, int(b * lam))
                color[i + 3] = 255
                zbuf[row + px_] = depth

    if outline:
        # desenha arestas dos triângulos (contorno/toon)
        def plot(px_, py_, depth, col_):
            if px_ < 0 or py_ < 0 or px_ >= W or py_ >= H:
                return
            idx = py_ * W + px_
            if depth >= zbuf[idx] - 1e-4:
                i4 = idx * 4
                color[i4:i4 + 4] = bytes(col_)

        for (p0, p1, p2, *_uv) in tris:
            for a, b in ((p0, p1), (p1, p2), (p2, p0)):
                x0, y0, d0 = to_screen(a)
                x1, y1, d1 = to_screen(b)
                # Bresenham
                xi, yi = int(round(x0)), int(round(y0))
                xj, yj = int(round(x1)), int(round(y1))
                dx = abs(xj - xi); dy = abs(yj - yi)
                sx = 1 if xi < xj else -1
                sy = 1 if yi < yj else -1
                err = dx - dy
                steps = max(dx, dy, 1)
                for _ in range(steps + 1):
                    t = _ / steps if steps else 0.0
                    dd = d0 + (d1 - d0) * t
                    plot(xi, yi, dd, (0, 0, 0, 255))
                    if xi == xj and yi == yj:
                        break
                    e2 = 2 * err
                    if e2 > -dy:
                        err -= dy
                        xi += sx
                    if e2 < dx:
                        err += dx
                        yi += sy

    if ss > 1:
        color = _downsample(color, W, H, ss)
    bbtex_bytes = bbtex.encode_png(size, size, color)
    if path:
        with open(path, "wb") as fh:
            fh.write(bbtex_bytes)
    return bbtex_bytes


def _downsample(src, W, H, ss):
    size = W // ss
    out = bytearray(size * size * 4)
    for y in range(size):
        for x in range(size):
            r = g = b = a = 0
            for dy in range(ss):
                for dx in range(ss):
                    i = ((y * ss + dy) * W + (x * ss + dx)) * 4
                    r += src[i]
                    g += src[i + 1]
                    b += src[i + 2]
                    a += src[i + 3]
            n = ss * ss
            o = (y * size + x) * 4
            out[o] = r // n
            out[o + 1] = g // n
            out[o + 2] = b // n
            out[o + 3] = a // n
    return out


def render_wire(model_or_baked, path, view="iso", size=384, bg=(18, 20, 26, 255),
                color=(240, 240, 245, 255), perspective=None, zoom=1.0,
                supersample=1, hidden=False):
    """Wireframe (topologia) — o QC que o render chapado não dá.

    Mostra a grade de tris/quads: serve para ver se o `loft` está com a malha
    torcida, se o `subdiv` densificou demais, ou se o `bevel` cortou o canto
    errado. `hidden=False` testa profundidade (esconde aresta de trás);
    `hidden=True` desenha tudo (raio-X da malha).
    """
    baked = _baked(model_or_baked)
    tris = baked["tris"]
    cam, up_hint = VIEWS[view]
    back = _norm(cam)
    right = _norm(_cross(up_hint, back))
    up = _norm(_cross(back, right))
    ss = max(1, int(supersample))
    W = H = size * ss

    pts0 = [p for (p0, p1, p2, *_uv) in tris for p in (p0, p1, p2)]
    if not pts0:
        raise ValueError("modelo vazio")
    zc = sum(_dot(p, back) for p in pts0) / len(pts0)

    def proj(p):
        x, y, z = _dot(p, right), _dot(p, up), _dot(p, back)
        if perspective:
            k = perspective / max(perspective + (z - zc), 1e-3)
            return (x * k, y * k, z)
        return (x, y, z)

    ps = [proj(p) for p in pts0]
    xs = [p[0] for p in ps]
    ys = [p[1] for p in ps]
    span_x = max(max(xs) - min(xs), 1e-6)
    span_y = max(max(ys) - min(ys), 1e-6)
    margin = 0.08
    scale = min(W * (1 - 2 * margin) / span_x, H * (1 - 2 * margin) / span_y) * zoom
    ox = W / 2 - (min(xs) + max(xs)) / 2 * scale
    oy = H / 2 + (min(ys) + max(ys)) / 2 * scale

    def to_screen(p):
        x, y, d = proj(p)
        return (x * scale + ox, oy - y * scale, d)

    zbuf = [-1e30] * (W * H)
    buf = bytearray(bytes(bg) * (W * H))
    col = bytes(color)

    def put(px, py, depth):
        if px < 0 or py < 0 or px >= W or py >= H:
            return
        i = py * W + px
        if not hidden and depth < zbuf[i] - 1e-4:
            return
        buf[i * 4:i * 4 + 4] = col
        if depth > zbuf[i]:
            zbuf[i] = depth

    for (p0, p1, p2, *_uv) in tris:
        for a, b in ((p0, p1), (p1, p2), (p2, p0)):
            x0, y0, d0 = to_screen(a)
            x1, y1, d1 = to_screen(b)
            xi, yi = int(round(x0)), int(round(y0))
            xj, yj = int(round(x1)), int(round(y1))
            dx, dy = abs(xj - xi), -abs(yj - yi)
            sx, sy = (1 if xi < xj else -1), (1 if yi < yj else -1)
            err = dx + dy
            steps = max(abs(xj - xi), abs(yj - yi), 1)
            for k in range(steps + 1):
                put(xi, yi, d0 + (d1 - d0) * (k / steps))
                if xi == xj and yi == yj:
                    break
                e2 = 2 * err
                if e2 >= dy:
                    err += dy
                    xi += sx
                if e2 <= dx:
                    err += dx
                    yi += sy

    if ss > 1:
        buf = _downsample(buf, W, H, ss)
    data = bbtex.encode_png(size, size, buf)
    if path:
        with open(path, "wb") as fh:
            fh.write(data)
    return data


def render_sheet(model_or_baked, path, views=("front", "iso", "side"), size=256,
                 bg=(235, 236, 240, 255), perspective=None):
    """Folha de contato com várias views lado a lado."""
    n = len(views)
    total_w = size * n
    sheet = bytearray(bytes(bg) * (total_w * size))
    for i, view in enumerate(views):
        png = render(model_or_baked, None, view=view, size=size, bg=bg,
                     perspective=perspective)
        dec = bbtex.decode_png(png)
        for y in range(size):
            src = y * size * 4
            dst = (y * total_w + i * size) * 4
            sheet[dst:dst + size * 4] = dec["rgba"][src:src + size * 4]
        for y in range(size):
            x = i * size
            dst = (y * total_w + x) * 4
            sheet[dst:dst + 4] = bytes(bg)
    out = bbtex.encode_png(total_w, size, sheet)
    if path:
        with open(path, "wb") as fh:
            fh.write(out)
    return out


def render_flat(model_or_baked, path, view="iso", size=384, bg=(0, 0, 0, 0), zoom=1.0,
                supersample=2, outline=False, perspective=None, alpha=False):
    """Render de COR (unlit) — a prova de pintura. SEM luz própria.

    O `render` normal aplica lambert (ambient 0.58 + key 0.45 + fill 0.18):
    isso clareia tudo e ACHATA os degraus de valor pintados na textura — um
    `panel(base, light, dark)` de 3 tons pode ler como 2, e um `dither` some.
    Este render mostra o TEXEL EXATO (NEAREST, sem shade, sem AO de luz),
    então é o único preview que prova paleta, contorno, dither, AO pintado,
    sangria (bleed) e nº de cores.

    Regra de ouro:
      - julgar FORMA/volume  -> `render` (com luz) + `render_wire`
      - julgar PINTURA/cor   -> `render_flat` (este)
    Nunca aprove um asset olhando só o render com luz.

    Args:
        alpha: False (padrão) = opaco, ignora alpha da textura mas pula texel
               transparente (a == 0); True = copia o alpha da textura no PNG.
        outline: contorno preto nas arestas dos tris (toon) — por cima da cor
                 pura, sem escurecer nada.
    """
    baked = _baked(model_or_baked)
    tris = baked["tris"]
    tex_w = baked.get("tex_w") or 16
    tex_h = baked.get("tex_h") or 16
    tex = _tex_from_baked(baked)
    cam, up_hint = VIEWS[view]
    back = _norm(cam)
    right = _norm(_cross(up_hint, back))
    up = _norm(_cross(back, right))

    ss = max(1, int(supersample))
    W = size * ss
    H = size * ss

    zc = None
    if perspective:
        pts0 = [p for (p0, p1, p2, *_uv) in tris for p in (p0, p1, p2)]
        if pts0:
            zc = sum(_dot(p, back) for p in pts0) / len(pts0)

    def proj(p):
        x, y, z = _dot(p, right), _dot(p, up), _dot(p, back)
        if perspective:
            k = perspective / max(perspective + (z - zc), 1e-3)
            return (x * k, y * k, z)
        return (x, y, z)

    pts = []
    for (p0, p1, p2, *_uv) in tris:
        pts.extend((proj(p0), proj(p1), proj(p2)))
    if not pts:
        raise ValueError("modelo vazio")
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    span_x = max(max(xs) - min(xs), 1e-6)
    span_y = max(max(ys) - min(ys), 1e-6)
    margin = 0.06
    scale = min(W * (1 - 2 * margin) / span_x, H * (1 - 2 * margin) / span_y) * zoom
    cx = (min(xs) + max(xs)) / 2
    cy = (min(ys) + max(ys)) / 2
    ox = W / 2 - cx * scale
    oy = H / 2 + cy * scale

    def to_screen(p):
        sx, sy, d = proj(p)
        return (sx * scale + ox, oy - sy * scale, d)

    zbuf = [-1e30] * (W * H)
    color = bytearray(bytes(bg) * (W * H))

    for (p0, p1, p2, uv0, uv1, uv2) in tris:
        x0, y0, d0 = to_screen(p0)
        x1, y1, d1 = to_screen(p1)
        x2, y2, d2 = to_screen(p2)
        minx = max(0, int(min(x0, x1, x2)))
        maxx = min(W - 1, int(max(x0, x1, x2)) + 1)
        miny = max(0, int(min(y0, y1, y2)))
        maxy = min(H - 1, int(max(y0, y1, y2)) + 1)
        if minx > maxx or miny > maxy:
            continue
        area = (x1 - x0) * (y2 - y0) - (x2 - x0) * (y1 - y0)
        if abs(area) < 1e-9:
            continue
        inv = 1.0 / area
        for py in range(miny, maxy + 1):
            row = py * W
            for px_ in range(minx, maxx + 1):
                w0 = ((x1 - px_) * (y2 - py) - (x2 - px_) * (y1 - py)) * inv
                w1 = ((x2 - px_) * (y0 - py) - (x0 - px_) * (y2 - py)) * inv
                w2 = 1.0 - w0 - w1
                if w0 < -1e-6 or w1 < -1e-6 or w2 < -1e-6:
                    continue
                depth = w0 * d0 + w1 * d1 + w2 * d2
                if depth <= zbuf[row + px_]:
                    continue
                u = w0 * uv0[0] + w1 * uv1[0] + w2 * uv2[0]
                v = w0 * uv0[1] + w1 * uv1[1] + w2 * uv2[1]
                if tex:
                    tx = min(tex_w - 1, max(0, int(u)))
                    ty = min(tex_h - 1, max(0, int(v)))
                    t = (ty * tex_w + tx) * 4
                    r, g, b, a = tex["rgba"][t:t + 4]
                    if a == 0:
                        continue
                else:
                    r, g, b, a = 200, 200, 200, 255
                i = (row + px_) * 4
                color[i] = r          # sem lambert: cor do texel, crua
                color[i + 1] = g
                color[i + 2] = b
                color[i + 3] = a if alpha else 255
                zbuf[row + px_] = depth

    if outline:
        def plot(px_, py_, depth, col_):
            if px_ < 0 or py_ < 0 or px_ >= W or py_ >= H:
                return
            idx = py_ * W + px_
            if depth >= zbuf[idx] - 1e-4:
                i4 = idx * 4
                color[i4:i4 + 4] = bytes(col_)

        for (p0, p1, p2, *_uv) in tris:
            for a, b in ((p0, p1), (p1, p2), (p2, p0)):
                x0, y0, d0 = to_screen(a)
                x1, y1, d1 = to_screen(b)
                xi, yi = int(round(x0)), int(round(y0))
                xj, yj = int(round(x1)), int(round(y1))
                dx = abs(xj - xi); dy = abs(yj - yi)
                sx = 1 if xi < xj else -1
                sy = 1 if yi < yj else -1
                err = dx - dy
                steps = max(dx, dy, 1)
                for k in range(steps + 1):
                    t = k / steps if steps else 0.0
                    plot(xi, yi, d0 + (d1 - d0) * t, (0, 0, 0, 255))
                    if xi == xj and yi == yj:
                        break
                    e2 = 2 * err
                    if e2 > -dy:
                        err -= dy
                        xi += sx
                    if e2 < dx:
                        err += dx
                        yi += sy

    if ss > 1:
        color = _downsample(color, W, H, ss)
    data = bbtex.encode_png(size, size, color)
    if path:
        with open(path, "wb") as fh:
            fh.write(data)
    return data


# nome-aliases para quem lê o diagnóstico e procura "render de cor"
render_color = render_flat
render_proof = render_flat


def render_flat_sheet(model_or_baked, path, views=("front", "iso", "side"), size=256,
                      bg=(235, 236, 240, 255), perspective=None, alpha=False,
                      outline=False):
    """Folha de contato UNLIT (mesmas views) — a prova de pintura multi-view.

    Rode junto com `render_sheet` (com luz): a diferença entre as duas é
    exatamente a mentira que a luz conta sobre os seus valores.
    """
    n = len(views)
    total_w = size * n
    sheet = bytearray(bytes(bg) * (total_w * size))
    for i, view in enumerate(views):
        png = render_flat(model_or_baked, None, view=view, size=size, bg=bg,
                          perspective=perspective, alpha=alpha, outline=outline)
        dec = bbtex.decode_png(png)
        for y in range(size):
            src = y * size * 4
            dst = (y * total_w + i * size) * 4
            sheet[dst:dst + size * 4] = dec["rgba"][src:src + size * 4]
        for y in range(size):
            x = i * size
            dst = (y * total_w + x) * 4
            sheet[dst:dst + 4] = bytes(bg)
    out = bbtex.encode_png(total_w, size, sheet)
    if path:
        with open(path, "wb") as fh:
            fh.write(out)
    return out


def _demo():
    import bbmodel as bm
    m = bm.Model("demo_render", tex_w=128, tex_h=128, density=2)
    g = m.group("raiz")
    m.cube("pernas", [2, 0, 2], [14, 6, 14], group=g)
    m.cube("cabeca", [1, 6, 1], [15, 16, 15], group=g)
    m.cube("bico", [6, 9, 0], [10, 11, 3], group=g)

    c = bbtex.Canvas(128, 128, fill=(0, 0, 0, 0))
    for name, d in m.uv_regions().items():
        c.panel(d, "#e8b04a", ao_color="#b57f2e")
    png = c.to_png()
    m.attach_texture_bytes(png)
    import tempfile
    out = os.path.join(tempfile.gettempdir(), "bbrender_demo.png")
    render_sheet(m, out, size=192)
    data = open(out, "rb").read()
    dec = bbtex.decode_png(data)
    assert dec["width"] == 192 * 3 and dec["height"] == 192
    solid = sum(1 for i in range(0, len(dec["rgba"]), 4 * 37) if dec["rgba"][i + 3] > 0)
    assert solid > 50, "render saiu vazio?"
    one = render(m, os.path.join(tempfile.gettempdir(), "bbrender_iso.png"), "iso", 192)
    assert len(one) > 500
    print(f"bbrender smoke OK — sheet 3 views + iso ({len(data)} bytes)")


def _demo_flat():
    """Self-test do render de COR: o texel tem que sair EXATO (sem luz)."""
    import bbmodel as bm
    m = bm.Model("demo_flat", tex_w=128, tex_h=128, density=2)
    g = m.group("raiz")
    m.cube("bloco", [2, 0, 2], [14, 12, 14], group=g)
    c = bbtex.Canvas(128, 128, fill=(0, 0, 0, 0))
    for name, d in m.uv_regions().items():
        c.panel(d, "#e8b04a", light="#ffd27a", dark="#b57f2e")
    m.attach_texture_bytes(c.to_png())

    import tempfile
    iso_flat = render_flat(m, os.path.join(tempfile.gettempdir(), "bbrender_flat_iso.png"),
                           "iso", 192, supersample=1)
    assert len(iso_flat) > 500
    # supersample ligado não pode quebrar nem estourar
    assert len(render_flat(m, None, "iso", 96)) > 500
    dec = bbtex.decode_png(iso_flat)
    # cores pintadas (6–8) devem aparecer SEM mistura de lambert
    allowed = set()
    for hexc in ("#e8b04a", "#ffd27a", "#b57f2e"):
        h = hexc.lstrip("#")
        allowed.add((int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)))
    seen = set()
    for i in range(0, len(dec["rgba"]), 4):
        if dec["rgba"][i + 3] == 0:
            continue
        seen.add((dec["rgba"][i], dec["rgba"][i + 1], dec["rgba"][i + 2]))
    assert seen, "render flat saiu vazio?"
    extra = seen - allowed
    assert not extra, f"render flat inventou cor (luz ligada?): {sorted(extra)[:3]}"

    # o render COM luz tem que ter MAIS cores que a paleta (prova de que a luz mente)
    lit = bbtex.decode_png(render(m, None, "iso", 96))
    lit_colors = {(lit["rgba"][i], lit["rgba"][i + 1], lit["rgba"][i + 2])
                  for i in range(0, len(lit["rgba"]), 4) if lit["rgba"][i + 3]}
    assert len(lit_colors) > len(seen), "render com luz deveria gerar mais tons"

    sheet = render_flat_sheet(m, None, size=96)
    assert len(sheet) > 500
    print(f"bbrender flat OK — {len(seen)} cores cruas, luz gerou {len(lit_colors)} tons")


if __name__ == "__main__":
    argv = [a for a in sys.argv[1:] if a != "--flat"]
    flat = "--flat" in sys.argv[1:]
    if len(argv) >= 1 and argv[0] not in ("--demo", "--demo-flat"):
        # CLI: bbrender.py modelo.bbmodel saida.png [view] [size] [--flat]
        import bbmodel as bm
        model = bm.Model.load(argv[0])
        out = argv[1] if len(argv) > 1 else "preview.png"
        view = argv[2] if len(argv) > 2 else "iso"
        size = int(argv[3]) if len(argv) > 3 else 384
        draw = render_flat if flat else render
        draw(model, out, view=view, size=size)
        mode = "COR/unlit" if flat else "com luz"
        print(f"render salvo em {out} ({view}, {size}px, {mode})")
    elif not argv or argv[0] == "--demo":
        _demo()
    elif argv[0] == "--demo-flat":
        _demo_flat()
    else:
        print(__doc__)
