#!/usr/bin/env python3
"""
bbform.py — FORMAS POR PERFIL: a liberdade além do cubo.

O `bbkit` chanfra e detalha uma massa retangular. Este módulo constrói geometria
a partir de PERFIL/CURVA — o vocabulário que evita "tudo é caixa":

    loft(m, "cauda", secoes)           pele entre seções (membro, cauda, chifre, asa, capa)
    sweep(m, "cabo", caminho, raio)    tubo por caminho (corda, raiz, veia, tentáculo)
    revolve(m, "sino", perfil)         perfil girado no eixo (capacete, pote, cogumelo, troféu)
    extrude_poly(m, "engrenagem", pts) polígono 2D (CÔNCAVO também) extrudado (escudo, engrenagem)
    rock(m, "pedra", ...)              icosaedro subdividido + jitter (pedra, cristal, detrito)
    subdiv(m, "bloco")                 subdivide a malha (arredonda um bloco em massa orgânica)
    deform(m, "chifre", bend=...)      entorta/torce/afina uma Mesh já existente
    triangulate(pts)                   ear clipping (usado nas tampas côncavas; exportado)

Diferença de atitude: aqui você NÃO descreve caixas — descreve o eixo, o perfil e
como ele muda ao longo do caminho. Uma cauda é 4 seções; uma garra é 3; um sino é
um perfil de 6 pontos.

UV: todas as formas nascem com UMA ILHA por elemento (banda contínua no loft/sweep,
projeção no extrude, esférica na rock). Resultado prático: pintar é um `panel()` /
`fill_poly()` só, e o mesh curvo não estoura a textura como o `uv="planar"` fazia.

Convenções: Y-up, 16u = 1 bloco, pés em y=0. `sections`/`caminho`/`perfil` em
coordenadas de MUNDO (as mesmas do `Model.cube`). Determinismo: jitter usa seed.
"""

import math
import random
import sys

# ------------------------------------------------------------------ utilidades


def _r6(p):
    return tuple(round(x, 6) for x in p)


def _sub(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def _add(a, b):
    return (a[0] + b[0], a[1] + b[1], a[2] + b[2])


def _mul(a, k):
    return (a[0] * k, a[1] * k, a[2] * k)


def _cross(a, b):
    return (a[1] * b[2] - a[2] * b[1],
            a[2] * b[0] - a[0] * b[2],
            a[0] * b[1] - a[1] * b[0])


def _dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _len(a):
    return math.sqrt(_dot(a, a))


def _norm(a, fallback=(0.0, 1.0, 0.0)):
    ln = _len(a)
    return _mul(a, 1.0 / ln) if ln > 1e-9 else fallback


def _centroid(pts):
    n = max(len(pts), 1)
    return (sum(p[0] for p in pts) / n,
            sum(p[1] for p in pts) / n,
            sum(p[2] for p in pts) / n)


def _newell(pts):
    """Normal de um polígono planar por Newell (qualquer n, estável)."""
    nx = ny = nz = 0.0
    n = len(pts)
    for i in range(n):
        a, b = pts[i], pts[(i + 1) % n]
        nx += (a[1] - b[1]) * (a[2] + b[2])
        ny += (a[2] - b[2]) * (a[0] + b[0])
        nz += (a[0] - b[0]) * (a[1] + b[1])
    return (nx, ny, nz)


def _orient(idxs, verts, inside):
    """Devolve `idxs` com winding CCW para FORA (referência: ponto interno)."""
    pts = [verts[i] for i in idxs]
    n = _newell(pts)
    c = _centroid(pts)
    if _dot(n, _sub(c, inside)) < 0:
        return list(reversed(idxs))
    return list(idxs)


def _orient_uv(face, uvs, verts, inside):
    """Como `_orient`, mas mantém UV e vértice pareados quando inverte o winding."""
    out = _orient(face, verts, inside)
    if out != list(face):
        uvs = list(reversed(uvs))
    return out, uvs


def _flip_to(face, uvs, verts, expected):
    """Garante normal para fora quando a direção externa é conhecida analiticamente."""
    pts = [verts[i] for i in face]
    if _dot(_newell(pts), expected) < 0:
        return list(reversed(face)), list(reversed(uvs))
    return list(face), list(uvs)


def _split_quad(quad, uvs, verts, tol=0.019):
    """Quad torto vira 2 triângulos: face não-planar faz o bbcheck avisar sem parar.

    A tolerância usa a MESMA normal do validador (tripla p0,p1,p2), senão o
    bbform deixa passar desvio que o bbcheck reprova.
    """
    pts = [verts[i] for i in quad]
    n = _cross(_sub(pts[1], pts[0]), _sub(pts[2], pts[0]))
    ln = _len(n)
    if ln < 1e-12:
        return [(list(quad), list(uvs))]
    n = _mul(n, 1.0 / ln)
    dmax = max(abs(_dot(_sub(p, pts[0]), n)) for p in pts[1:])
    if dmax <= tol:
        return [(list(quad), list(uvs))]
    return [([quad[0], quad[1], quad[2]], [uvs[0], uvs[1], uvs[2]]),
            ([quad[0], quad[2], quad[3]], [uvs[0], uvs[2], uvs[3]])]


def _basis_perp(t):
    """Dois vetores unitários perpendiculares a t (frame local de UMA seção)."""
    ref = (0.0, 1.0, 0.0) if abs(t[1]) < 0.98 else (1.0, 0.0, 0.0)
    u = _norm(_cross(ref, t))
    v = _norm(_cross(t, u))
    return u, v


def _rot_axis(vec, axis, ang):
    """Rodrigues: gira `vec` em torno de `axis` unitário por `ang` radianos."""
    c, s = math.cos(ang), math.sin(ang)
    d = _dot(axis, vec)
    cr = _cross(axis, vec)
    k = d * (1.0 - c)
    return (vec[0] * c + cr[0] * s + axis[0] * k,
            vec[1] * c + cr[1] * s + axis[1] * k,
            vec[2] * c + cr[2] * s + axis[2] * k)


def _transport(u, v, t0, t1):
    """Leva o frame (u, v) de t0 para t1 pela rotação MÍNIMA (RMF).

    `_basis_perp` é recalculado a partir de um referencial fixo (Y): quando a
    tangente chega perto de Y ou a curva passa de ~90°, o frame VIRA de um anel
    para o outro, o quad torce e o winding sai invertido (a cauda da raposa
    acusava 24 faces inconsistentes). Transportar o frame resolve na origem.
    """
    ax = _cross(t0, t1)
    s = _len(ax)
    if s < 1e-9:
        return u, v
    ax = _mul(ax, 1.0 / s)
    ang = math.atan2(s, _dot(t0, t1))
    return _rot_axis(u, ax, ang), _rot_axis(v, ax, ang)


# ------------------------------------------------------------------- ear clip

def _signed_area(pts2d):
    s = 0.0
    n = len(pts2d)
    for i in range(n):
        x1, y1 = pts2d[i]
        x2, y2 = pts2d[(i + 1) % n]
        s += x1 * y2 - x2 * y1
    return s / 2.0


def _point_in_tri(p, a, b, c, eps=1e-9):
    def side(p1, p2, p3):
        return (p1[0] - p3[0]) * (p2[1] - p3[1]) - (p2[0] - p3[0]) * (p1[1] - p3[1])
    d1, d2, d3 = side(p, a, b), side(p, b, c), side(p, c, a)
    neg = (d1 < -eps) or (d2 < -eps) or (d3 < -eps)
    pos = (d1 > eps) or (d2 > eps) or (d3 > eps)
    return not (neg and pos)


def triangulate(pts, ccw=True):
    """Ear clipping de um polígono 2D simples (aceita CÔNCAVO e furado não).

    Devolve [(i,j,k), ...] índices do polígono de entrada, em CCW. Se o polígono
    for degenerado/auto-intersectado, cai num leque (fan) — sempre devolve algo
    utilizável em vez de levantar exceção.
    """
    n = len(pts)
    if n < 3:
        return []
    idx = list(range(n))
    if (n > 3) and ((_signed_area(pts) > 0) != bool(ccw)):
        idx.reverse()
    out = []
    guard = 0
    while len(idx) > 3 and guard < n * n + 10:
        guard += 1
        ear = None
        m = len(idx)
        for k in range(m):
            i0, i1, i2 = idx[(k - 1) % m], idx[k], idx[(k + 1) % m]
            a, b, c = pts[i0], pts[i1], pts[i2]
            cr = (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])
            if cr <= 1e-12:  # reflexo ou colinear
                continue
            ok = True
            for j in idx:
                if j in (i0, i1, i2):
                    continue
                if _point_in_tri(pts[j], a, b, c):
                    ok = False
                    break
            if ok:
                ear = (i0, i1, i2, k)
                break
        if ear is None:
            # sem orelha (auto-interseção/colinear): corta o primeiro triângulo
            ear = (idx[0], idx[1], idx[2], 1)
        i0, i1, i2, k = ear
        out.append((i0, i1, i2))
        idx.pop(k % len(idx))
    if len(idx) == 3:
        out.append((idx[0], idx[1], idx[2]))
    return out


# -------------------------------------------------------------- UV banda única

def _band(model, mesh, face_uv01, w_units, h_units):
    """Mapeia UVs normalizados (0..1 por face) numa ÚNICA região alocada."""
    rect = model._shared_rect(f"{mesh.name}:band", max(w_units, 0.01), max(h_units, 0.01))
    rw, rh = rect[2] - rect[0], rect[3] - rect[1]
    for f, uvs in zip(mesh.faces, face_uv01):
        f["uv"] = [(rect[0] + u * rw, rect[1] + v * rh) for (u, v) in uvs]
    return rect


def _caps_island(model, mesh, cap_uvs, w_units):
    """Tampas (círculo UV) em região PRÓPRIA — senão elas caem em cima da banda.

    Sem isso, o círculo da tampa fica sobre o retângulo do corpo e o bbcheck
    reporta centenas de "UV sobreposta" (o pintor também borra o corpo).
    """
    if not cap_uvs:
        return None
    side = max(w_units, 0.01)
    n = len(cap_uvs)
    rect = model._shared_rect(f"{mesh.name}:caps", side, side * n)
    rw = rect[2] - rect[0]
    slice_h = (rect[3] - rect[1]) / n
    base = len(mesh.faces) - n
    for k, uvs in enumerate(cap_uvs):
        oy = rect[1] + k * slice_h
        mesh.faces[base + k]["uv"] = [(rect[0] + u * rw, oy + v * slice_h)
                                      for (u, v) in uvs]
    return rect


def _circle_uv(n, cx=0.5, cy=0.5, r=0.5):
    """UVs de um n-gon em círculo (tampa não vira 1 texel)."""
    return [(cx + r * math.cos(2 * math.pi * k / n),
             cy + r * math.sin(2 * math.pi * k / n)) for k in range(n)]


# ----------------------------------------------------------------------- loft

def loft(model, name, sections, sides=8, group=None, cap=True, uv="band",
         uv_axis=1, color=None):
    """Pele entre SEÇÕES — a forma que destrava membro, cauda, chifre, asa, capa.

    sections: lista de (centro, largura, altura) ou (centro, largura, altura, twist°).
      centro  = (x, y, z) do eixo naquela seção
      largura = diâmetro no eixo local U   |  altura = diâmetro no eixo local V
      twist   = giro da seção em torno do próprio eixo (graus)
    A seção é sempre perpendicular à direção do caminho (tangente), então uma
    cauda que sobe e curva não fica "torta": os anéis acompanham a curva.

    sides: lados do anel (4 = cruciforme/estilizado, 6–8 = membro, 12 = liso)
    cap:   fecha as pontas (n-gon). Use False se for encaixar em outra peça.
    uv:    "band" (uma tira contínua: u dá a volta, v é o comprimento) ou None.
    """
    secs = []
    for s in sections:
        if len(s) == 4:
            c, w, h, tw = s
        else:
            (c, w, h), tw = s, 0.0
        secs.append((tuple(float(x) for x in c), float(w), float(h), float(tw)))
    if len(secs) < 2:
        raise ValueError("loft: precisa de 2+ seções")

    centers = [s[0] for s in secs]
    # tangente por diferença central (ponta: diferença simples)
    tangents = []
    for i in range(len(secs)):
        if i == 0:
            t = _sub(centers[1], centers[0])
        elif i == len(secs) - 1:
            t = _sub(centers[-1], centers[-2])
        else:
            t = _sub(centers[i + 1], centers[i - 1])
        tangents.append(_norm(t))

    n_side = max(3, int(sides))
    # frames por transporte paralelo: anel acompanha a curva sem inverter
    bases = []
    u, v = _basis_perp(tangents[0])
    for i, t in enumerate(tangents):
        if i:
            u, v = _transport(u, v, tangents[i - 1], t)
        bases.append((u, v))
    verts = []
    for (c, w, h, tw), (u, v) in zip(secs, bases):
        for k in range(n_side):
            a = 2 * math.pi * k / n_side + math.radians(tw)
            off = _add(_mul(u, math.cos(a) * w / 2.0), _mul(v, math.sin(a) * h / 2.0))
            verts.append(_r6(_add(c, off)))

    inside = _centroid([s[0] for s in secs])
    faces, fuv = [], []
    for i in range(len(secs) - 1):
        base_a, base_b = i * n_side, (i + 1) * n_side
        a_c, b_c = secs[i][0], secs[i + 1][0]
        mid_c = ((a_c[0] + b_c[0]) / 2, (a_c[1] + b_c[1]) / 2, (a_c[2] + b_c[2]) / 2)
        for k in range(n_side):
            k2 = (k + 1) % n_side
            quad = [base_a + k, base_a + k2, base_b + k2, base_b + k]
            if uv == "band":
                u0, u1 = k / n_side, (k + 1) / n_side
                v0, v1 = i / (len(secs) - 1), (i + 1) / (len(secs) - 1)
                quv = [(u0, v0), (u1, v0), (u1, v1), (u0, v1)]
            else:
                quv = [(0.0, 0.0)] * 4
            for piece, puv in _split_quad(quad, quv, verts):
                # normal externa = radial (o anel é perpendicular ao caminho):
                # imune a caminho que dobra de volta, ao contrário de "ponto dentro"
                pc = _centroid([verts[i] for i in piece])
                exp = _norm(_sub(pc, mid_c))
                f2, uv2 = _flip_to(piece, puv, verts, exp)
                faces.append(f2)
                if uv == "band":
                    fuv.append(uv2)
    if cap:
        first = list(range(n_side))
        last = list(range((len(secs) - 1) * n_side, len(secs) * n_side))
        t0 = _norm(_sub(secs[0][0], secs[1][0]))
        t1 = _norm(_sub(secs[-1][0], secs[-2][0]))
        for ring, exp, cuv in ((first, t0, _circle_uv(n_side)),
                               (last, t1, _circle_uv(n_side))):
            f2, uv2 = _flip_to(ring, cuv, verts, exp)
            faces.append(f2)
            if uv == "band":
                fuv.append(uv2)

    faces = [list(f) for f in faces]
    m = model.mesh(name, verts, faces, group=group, uv=None, color=color)
    if uv == "band":
        n_caps = 2 if cap else 0
        r = sum(math.hypot(s[1], s[2]) for s in secs) / len(secs) * math.pi
        length = sum(_len(_sub(centers[i + 1], centers[i])) for i in range(len(secs) - 1))
        _band(model, m, fuv[:len(fuv) - n_caps], r, length)
        _caps_island(model, m, fuv[len(fuv) - n_caps:], r)
    elif uv == "cylindrical":
        model._uv_one_island(m, verts, "cylindrical", uv_axis)
    return m


def sweep(model, name, path, radius, sides=6, group=None, cap=True, uv="band", color=None):
    """Tubo por CAMINHO com raio variável (corda, cabo, raiz, veia, tentáculo).

    path:   [(x,y,z), ...] pontos do caminho
    radius: número (raio fixo) ou lista com um raio por ponto do caminho
    """
    pts = [tuple(float(c) for c in p) for p in path]
    if len(pts) < 2:
        raise ValueError("sweep: precisa de 2+ pontos no caminho")
    if isinstance(radius, (int, float)):
        radii = [float(radius)] * len(pts)
    else:
        radii = [float(r) for r in radius]
        if len(radii) != len(pts):
            raise ValueError("sweep: len(radius) deve ser 1 ou igual a len(path)")
    sections = [(p, 2.0 * r, 2.0 * r) for p, r in zip(pts, radii)]
    return loft(model, name, sections, sides=sides, group=group, cap=cap, uv=uv, color=color)


# -------------------------------------------------------------------- revolve

def revolve(model, name, profile, sides=10, axis=1, center=(0.0, 0.0, 0.0),
            arc=360.0, cap=True, uv="band", group=None, color=None):
    """PERFIL girado no eixo — capacete, sino, pote, cogumelo, troféu, roda.

    profile: [(raio, altura), ...] — raio 0 = polo (vira um único vértice).
    axis:    1 = gira em torno de Y (padrão), 0 = X, 2 = Z.
    arc:     < 360 gera um arco aberto (concha, meia-lua, telha).
    cap:     fecha as bordas onde o perfil não termina em polo.
    """
    prof = [(float(r), float(h)) for (r, h) in profile]
    if len(prof) < 2:
        raise ValueError("revolve: perfil precisa de 2+ pontos")
    n = max(3, int(sides))
    full = abs(arc - 360.0) < 1e-6
    n_ang = n if full else n + 1
    cx, cy, cz = [float(c) for c in center]

    def place(r, h, a):
        ca, sa = math.cos(a) * r, math.sin(a) * r
        if axis == 1:
            return (cx + ca, cy + h, cz + sa)
        if axis == 0:
            return (cx + h, cy + ca, cz + sa)
        return (cx + ca, cy + sa, cz + h)

    axis_pt = ((cx, cy, cz) if axis == 1 else ((cx, cz, cy) if axis == 0 else (cx, cy, cz)))
    axis_unit = ((0.0, 1.0, 0.0) if axis == 1 else
                 ((1.0, 0.0, 0.0) if axis == 0 else (0.0, 0.0, 1.0)))
    # ponto no eixo, na altura de um anel (referência "para dentro")
    def inside_ref(h):
        if axis == 1:
            return (cx, cy + h, cz)
        if axis == 0:
            return (cx + h, cy, cz)
        return (cx, cy, cz + h)

    def expected_normal(face, nr, nh):
        """Normal analítica do perfil girado (não depende de "ponto dentro").

        No plano (raio, altura) a normal de fora é (dh, -dr) — exata para
        revolução, inclusive em tampas planas onde o teste por ponto é ambíguo.
        """
        c = _centroid([verts[i] for i in face])
        rel = [0.0, 0.0, 0.0]
        if axis == 1:
            rel = [c[0] - cx, 0.0, c[2] - cz]
        elif axis == 0:
            rel = [0.0, c[1] - cy, c[2] - cz]
        else:
            rel = [c[0] - cx, c[1] - cy, 0.0]
        rl = _len(tuple(rel))
        er = _mul(tuple(rel), 1.0 / rl) if rl > 1e-9 else (1.0, 0.0, 0.0)
        return _norm(_add(_mul(er, nr), _mul(axis_unit, nh)))

    verts, rings = [], []
    for (r, h) in prof:
        if r <= 1e-6:
            verts.append(_r6(inside_ref(h)))
            rings.append(("pole", [len(verts) - 1]))
            continue
        ids = []
        for k in range(n_ang):
            a = 2 * math.pi * k / n
            ids.append(len(verts))
            verts.append(_r6(place(r, h, a)))
        rings.append(("ring", ids))

    faces, fuv = [], []
    n_faces = len(rings) - 1
    for i in range(n_faces):
        kind_a, ia = rings[i]
        kind_b, ib = rings[i + 1]
        # normal externa do segmento de perfil: (dh, -dr) em (raio, altura)
        nr, nh = prof[i + 1][1] - prof[i][1], -(prof[i + 1][0] - prof[i][0])
        nl = math.hypot(nr, nh)
        if nl > 1e-12:
            nr, nh = nr / nl, nh / nl
        v0, v1 = i / n_faces, (i + 1) / n_faces
        if kind_a == "ring" and kind_b == "ring":
            cnt = len(ia)
            for k in range(cnt):
                k2 = (k + 1) % cnt
                quad = [ia[k], ia[k2], ib[k2], ib[k]]
                quv = ([(k / cnt, v0), ((k + 1) / cnt, v0),
                        ((k + 1) / cnt, v1), (k / cnt, v1)]
                       if uv == "band" else [(0.0, 0.0)] * 4)
                for piece, puv in _split_quad(quad, quv, verts):
                    f2, uv2 = _flip_to(piece, puv, verts, expected_normal(piece, nr, nh))
                    faces.append(f2)
                    if uv == "band":
                        fuv.append(uv2)
        elif kind_a == "pole" and kind_b == "ring":
            cnt = len(ib)
            for k in range(cnt):
                k2 = (k + 1) % cnt
                tri = [ia[0], ib[k2], ib[k]]
                tuv = ([(0.5, v0), ((k + 1) / cnt, v1), (k / cnt, v1)]
                       if uv == "band" else [(0.0, 0.0)] * 3)
                f2, uv2 = _flip_to(tri, tuv, verts, expected_normal(tri, nr, nh))
                faces.append(f2)
                if uv == "band":
                    fuv.append(uv2)
        elif kind_a == "ring" and kind_b == "pole":
            cnt = len(ia)
            for k in range(cnt):
                k2 = (k + 1) % cnt
                tri = [ia[k], ia[k2], ib[0]]
                tuv = ([(k / cnt, v0), ((k + 1) / cnt, v0), (0.5, v1)]
                       if uv == "band" else [(0.0, 0.0)] * 3)
                f2, uv2 = _flip_to(tri, tuv, verts, expected_normal(tri, nr, nh))
                faces.append(f2)
                if uv == "band":
                    fuv.append(uv2)

    if cap:
        for pos, ref_h in ((0, prof[1][1]), (-1, prof[-2][1])):
            kind, ids = rings[pos]
            if kind == "pole":
                continue
            cuv = _circle_uv(len(ids)) if uv == "band" else [(0.0, 0.0)] * len(ids)
            sinal = 1.0 if prof[pos][1] > ref_h else -1.0
            f2, uv2 = _flip_to(list(ids), cuv, verts, _mul(axis_unit, sinal))
            faces.append(f2)
            if uv == "band":
                fuv.append(uv2)

    faces = [list(f) for f in faces]
    m = model.mesh(name, verts, faces, group=group, uv=None, color=color)
    if uv == "band":
        rmax = max(r for (r, _) in prof)
        hspan = max(h for (_, h) in prof) - min(h for (_, h) in prof)
        n_caps = sum(1 for pos in (0, -1) if rings[pos][0] == "ring") if cap else 0
        _band(model, m, fuv[:len(fuv) - n_caps], 2 * math.pi * max(rmax, 0.01),
              max(hspan, 0.01))
        _caps_island(model, m, fuv[len(fuv) - n_caps:], 2 * max(rmax, 0.01))
    elif uv == "cylindrical":
        model._uv_one_island(m, verts, "cylindrical", axis)
    return m


# --------------------------------------------------------------- extrude_poly

def extrude_poly(model, name, pts, depth, axis=2, base=0.0, group=None,
                 uv="project", color=None):
    """POLÍGONO 2D extrudado — aceita CÔNCAVO (engrenagem, escudo, chave, folha).

    pts:  [(a, b), ...] no plano perpendicular a `axis`, em coordenadas de mundo.
          axis=2 (Z) → pts são (x, y);  axis=1 (Y) → pts são (x, z);  axis=0 → (y, z).
    depth: espessura ao longo de `axis` (positivo).
    base:  coordenada do plano de trás (o sólido ocupa base .. base+depth).
    As tampas são trianguladas por ear clipping, então recorte côncavo funciona
    (o `bbkit._poly` clássico só aceitava face convexa).
    """
    pts2 = []
    for p in pts:
        if len(p) != 2:
            raise ValueError("extrude_poly: cada ponto é (a, b)")
        pts2.append((float(p[0]), float(p[1])))
    if len(pts2) > 3 and abs(pts2[0][0] - pts2[-1][0]) < 1e-9 and abs(pts2[0][1] - pts2[-1][1]) < 1e-9:
        pts2 = pts2[:-1]  # tolera polígono "fechado" (primeiro == último)
    if len(pts2) < 3:
        raise ValueError("extrude_poly: polígono precisa de 3+ pontos")
    if depth <= 0:
        raise ValueError("extrude_poly: depth deve ser > 0")

    def to3(a, b, d):
        if axis == 2:
            return (a, b, d)
        if axis == 1:
            return (a, d, b)
        return (d, a, b)

    n = len(pts2)
    verts = [_r6(to3(a, b, base)) for (a, b) in pts2]
    verts += [_r6(to3(a, b, base + depth)) for (a, b) in pts2]
    center2 = (sum(p[0] for p in pts2) / n, sum(p[1] for p in pts2) / n)
    solid_ref = to3(center2[0], center2[1], base + depth / 2.0)  # dentro do sólido

    faces = []
    tris = triangulate(pts2, ccw=True)
    for (i, j, k) in tris:
        faces.append(_orient([i, j, k], verts, solid_ref))
        faces.append(_orient([n + i, n + j, n + k], verts, solid_ref))
    for i in range(n):
        i2 = (i + 1) % n
        quad = [i, i2, n + i2, n + i]
        faces.append(_orient(quad, verts, solid_ref))
    faces = [list(f) for f in faces]

    if uv not in ("project", "planar"):
        raise ValueError("extrude_poly: uv deve ser 'project' ou 'planar'")
    m = model.mesh(name, verts, faces, group=group, uv=None, color=color)
    ext = [max(v[i] for v in verts) - min(v[i] for v in verts) for i in range(3)]
    others = [a for a in range(3) if a != axis]
    du, dv = max(ext[others[0]], 0.01), max(ext[others[1]], 0.01)
    rect = model._shared_rect(f"{name}:project", du, dv)
    if uv == "project":
        model._uv_into_rect(m, verts, rect, axis)
    elif uv == "planar":
        for fi, f in enumerate(m.faces):
            f["uv"] = model._planar_face_rect(name, fi, f["vertices"], verts)
    return m


# ----------------------------------------------------------------------- rock

def _icosahedron():
    t = (1.0 + math.sqrt(5.0)) / 2.0
    v = [(-1, t, 0), (1, t, 0), (-1, -t, 0), (1, -t, 0),
         (0, -1, t), (0, 1, t), (0, -1, -t), (0, 1, -t),
         (t, 0, -1), (t, 0, 1), (-t, 0, -1), (-t, 0, 1)]
    v = [_norm(tuple(x)) for x in v]
    f = [(0, 11, 5), (0, 5, 1), (0, 1, 7), (0, 7, 10), (0, 10, 11),
         (1, 5, 9), (5, 11, 4), (11, 10, 2), (10, 7, 6), (7, 1, 8),
         (3, 9, 4), (3, 4, 2), (3, 2, 6), (3, 6, 8), (3, 8, 9),
         (4, 9, 5), (2, 4, 11), (6, 2, 10), (8, 6, 7), (9, 8, 1)]
    return v, f


def rock(model, name, center, size=4.0, detail=1, seed=0, jitter=0.22,
         squash=(1.0, 1.0, 1.0), group=None, uv="spherical", color=None):
    """Pedra/cristal/detrito: icosaedro subdividido + jitter determinístico.

    size:   raio médio.  detail: 0 = 20 tris, 1 = 80, 2 = 320.
    jitter: 0 = esfera facetada, 0.35 = pedra irregular, 0.6 = cascalho.
    squash: escala por eixo — (1, 0.6, 1) achata, (0.5, 1.6, 0.5) vira cristal.
    """
    base_v, base_f = _icosahedron()
    verts = list(base_v)
    faces = [list(f) for f in base_f]

    def midpoint(i, j, cache):
        key = (min(i, j), max(i, j))
        if key in cache:
            return cache[key]
        p = _norm(_mul(_add(verts[i], verts[j]), 0.5))
        verts.append(p)
        cache[key] = len(verts) - 1
        return cache[key]

    for _ in range(max(0, int(detail))):
        cache = {}
        new_faces = []
        for (a, b, c) in faces:
            ab, bc, ca = midpoint(a, b, cache), midpoint(b, c, cache), midpoint(c, a, cache)
            new_faces += [[a, ab, ca], [b, bc, ab], [c, ca, bc], [ab, bc, ca]]
        faces = new_faces

    rnd = random.Random(seed)
    out = []
    for p in verts:
        k = 1.0 + rnd.uniform(-jitter, jitter)
        out.append(_r6((center[0] + p[0] * k * size * squash[0],
                        center[1] + p[1] * k * size * squash[1],
                        center[2] + p[2] * k * size * squash[2])))
    # reorienta (o jitter pode inverter faces pequenas)
    faces = [_orient(f, out, tuple(center)) for f in faces]
    return model.mesh(name, out, [list(f) for f in faces], group=group,
                      uv=uv, uv_axis=1, color=color)


# --------------------------------------------------------------------- deforms

def deform(model, name, bend=(0.0, 0.0), twist=0.0, taper=(1.0, 1.0),
           axis=1, pivot=None):
    """Entorta/torce/afina uma **Mesh** existente (pose orgânica pós-build).

    bend:  (graus_U, graus_V) — curva a peça nos dois eixos perpendiculares ao eixo.
    twist: giro total (graus) ao longo do eixo (ponta gira em relação à base).
    taper: (fator_U, fator_V) na ponta — (0.3, 0.3) afina, (2, 1) alarga.
    axis:  1 = comprimento em Y, 0 = X, 2 = Z.
    Ordem: taper → twist → bend. Funciona em Mesh (Cube não dobra: use `loft` ou
    converta a peça em `bevel_box`, que já é Mesh).
    """
    el = None
    for e in model.elements:
        if e.name == name:
            el = e
            break
    if el is None:
        raise KeyError(f"elemento {name!r} não existe no modelo")
    if not hasattr(el, "vertices"):
        raise TypeError(
            f"{name!r} é um Cube: cubo não entorta. Use bbform.loft/sweep para a peça "
            f"nova, ou bbkit.bevel_box (Mesh) e depois deform."
        )

    vs = [list(v) for v in el.vertices]
    others = [a for a in range(3) if a != axis]
    lo = min(v[axis] for v in vs)
    hi = max(v[axis] for v in vs)
    span = max(hi - lo, 1e-9)
    mid_u = pivot[others[0]] if pivot else (min(v[others[0]] for v in vs) +
                                            max(v[others[0]] for v in vs)) / 2.0
    mid_v = pivot[others[1]] if pivot else (min(v[others[1]] for v in vs) +
                                            max(v[others[1]] for v in vs)) / 2.0

    tu, tv = float(taper[0]), float(taper[1])
    tw = math.radians(float(twist))
    bu, bv = math.radians(float(bend[0])), math.radians(float(bend[1]))
    # raio de curvatura para cada bend (evita divisão por zero)
    ru = span / bu if abs(bu) > 1e-6 else 0.0
    rv = span / bv if abs(bv) > 1e-6 else 0.0

    out = []
    for v in vs:
        t = (v[axis] - lo) / span
        # 1) taper (afina a ponta em torno da linha central)
        du = (v[others[0]] - mid_u) * (1.0 + (tu - 1.0) * t)
        dv = (v[others[1]] - mid_v) * (1.0 + (tv - 1.0) * t)
        # 2) twist
        if abs(tw) > 1e-9:
            a = tw * t
            ca, sa = math.cos(a), math.sin(a)
            du, dv = du * ca - dv * sa, du * sa + dv * ca
        s = v[axis]  # 3) bend: arco em torno de cada eixo perpendicular
        if abs(bu) > 1e-6:
            ang = (s - lo) / ru
            du, s_ = (ru + du) * math.sin(ang), lo + ru - (ru + du) * math.cos(ang)
            s = s_
        if abs(bv) > 1e-6:
            ang = (s - lo) / rv
            dv, s_ = (rv + dv) * math.sin(ang), lo + rv - (rv + dv) * math.cos(ang)
            s = s_
        p = [0.0, 0.0, 0.0]
        p[axis] = s
        p[others[0]] = mid_u + du
        p[others[1]] = mid_v + dv
        out.append(_r6(p))
    el.vertices = out
    _planarize_faces(el)  # entortar quad deixa ele não-plano: dobra em triângulos
    return el


# ----------------------------------------------------------------------- dent

def _find(model, name):
    for e in model.elements:
        if e.name == name:
            return e
    raise KeyError(
        f"elemento {name!r} não existe no modelo (nomes: {[e.name for e in model.elements]})"
    )


def _detach(model, el):
    if el in model.elements:
        model.elements.remove(el)
    if el.parent is not None and el in el.parent.children:
        el.parent.children.remove(el)
    if el in model.root_nodes:
        model.root_nodes.remove(el)


def _local_faces(el):
    """(vértices, [índices por face]) em coordenadas autorais, winding p/ fora."""
    if hasattr(el, "vertices"):
        return ([tuple(v) for v in el.vertices],
                [list(f["vertices"]) for f in el.faces])
    import bbmodel as bm
    verts = [tuple(v) for v in bm.cube_vertex_table(el.frm, el.to)]
    faces = [list(reversed(bm.FACE_VERTICES[d])) for d in bm.DIRECTIONS
             if el.faces[d].enabled]
    return verts, faces


def _el_center(verts):
    n = float(len(verts)) or 1.0
    return tuple(sum(v[i] for v in verts) / n for i in range(3))


def surface_hit(model, name, point):
    """Ponto da superfície + normal (para FORA) mais próximos de `point`.

    Coordenadas autorais (as mesmas do `Model.cube`). É o que permite dizer
    "a esfera encostou aqui" sem adivinhar a face: escolhe o plano de face mais
    próximo que ainda esteja por fora do sólido.
    """
    el = _find(model, name)
    verts, faces = _local_faces(el)
    c_el = _el_center(verts)
    out_side, any_side = None, None
    for vis in faces:
        pts = [verts[i] for i in vis]
        n = _norm(_newell(pts))
        cen = _centroid(pts)
        if _dot(n, _sub(cen, c_el)) < 0:  # garante normal para fora
            n = _mul(n, -1.0)
        d = _dot(_sub(point, cen), n)
        if any_side is None or d > any_side[0]:
            any_side = (d, n)
        if d >= -1e-6 and (out_side is None or d < out_side[0]):
            out_side = (d, n)
    d, n = out_side if out_side is not None else any_side
    return tuple(point[i] - n[i] * d for i in range(3)), n


def _as_mesh(model, el):
    """Cube → Mesh (mantendo nome, uuid, grupo, pivô, rotação e UV por face)."""
    if hasattr(el, "vertices"):
        return el
    import bbmodel as bm

    verts = [tuple(v) for v in bm.cube_vertex_table(el.frm, el.to)]
    faces = []
    for d in bm.DIRECTIONS:
        fs = el.faces[d]
        if not fs.enabled:
            continue
        idx = bm.FACE_VERTICES[d]                       # winding do CUBO (p/ dentro)
        corners = bm.face_uv_corners(fs.uv, fs.rotation)  # k-ésimo vértice -> canto
        faces.append({"vertices": tuple(reversed(idx)),  # Mesh = CCW p/ fora
                      "uv": list(reversed(corners))})
    name, uuid = el.name, el.uuid
    parent, origin, rotation = el.parent, list(el.origin), list(el.rotation)
    color = getattr(el, "color", None)
    _detach(model, el)
    m = model.mesh(name, verts, faces, group=parent, origin=origin,
                   rotation=rotation, uv=None, color=color)
    m.uuid = uuid  # animações/rig continuam apontando para o mesmo osso
    return m


def _quad_grid(verts, vis, uvs, su, sv):
    """Grade bilinear sobre UM quad com parâmetros `su`/`sv` (0..1, ordenados).

    Lista de parâmetros não-uniforme = densidade onde importa (dent: concentra
    linhas no impacto e deixa o resto grosso). Reusa sempre os 4 cantos.
    Devolve [(quad4, uv4), ...] na ordem do winding.
    """
    p = [verts[i] for i in vis]
    uv = list(uvs) if uvs and len(uvs) == 4 else [(0.0, 0.0)] * 4
    ni, nj = len(su) - 1, len(sv) - 1

    def bil(arr, s, t):
        a, b, c, d = arr
        k = ((1 - s) * (1 - t), s * (1 - t), s * t, (1 - s) * t)
        return tuple(a[i] * k[0] + b[i] * k[1] + c[i] * k[2] + d[i] * k[3]
                     for i in range(len(a)))

    grid = {}
    for j in range(len(sv)):
        for i in range(len(su)):
            s, t = su[i], sv[j]
            corner = {(0, 0): 0, (ni, 0): 1, (ni, nj): 2, (0, nj): 3}.get((i, j))
            if corner is not None:
                grid[(i, j)] = (vis[corner], uv[corner])
            else:
                idx = len(verts)
                verts.append(bil(p, s, t))
                grid[(i, j)] = (idx, bil(uv, s, t))
    out = []
    for j in range(nj):
        for i in range(ni):
            q = [grid[(i, j)], grid[(i + 1, j)], grid[(i + 1, j + 1)], grid[(i, j + 1)]]
            out.append(([a for a, _ in q], [b for _, b in q]))
    return out


def _seg_dist(p, a, b):
    """Distância do ponto p ao SEGMENTO a-b."""
    ab = _sub(b, a)
    L2 = _dot(ab, ab)
    if L2 < 1e-12:
        return _len(_sub(p, a))
    t = max(0.0, min(1.0, _dot(_sub(p, a), ab) / L2))
    return _len(_sub(p, tuple(a[i] + ab[i] * t for i in range(3))))


def _hit_face(el, p, R):
    """(face do impacto, seguro?) — seguro = o raio cabe nela com folga.

    Seguro significa que nenhum vértice da BORDA da face entra no raio: dá para
    densificar só ela sem que a borda se mexa (portanto sem T-junction/fenda).
    """
    best_fi, best_d = None, None
    for fi, f in enumerate(el.faces):
        vis = list(f["vertices"])
        if len(vis) < 3:
            continue
        pts = [el.vertices[i] for i in vis]
        d = abs(_dot(_sub(p, pts[0]), _norm(_newell(pts))))
        if best_d is None or d < best_d:
            best_fi, best_d = fi, d
    if best_fi is None or best_d is None or best_d > 1e-3:
        return (best_fi or 0), False
    pts = [el.vertices[i] for i in el.faces[best_fi]["vertices"]]
    m = len(pts)
    mind = min(_seg_dist(p, pts[k], pts[(k + 1) % m]) for k in range(m))
    return best_fi, mind > R * 1.02


def _quad_params(pts, point):
    """(s,t) do ponto no quad — projeção no paralelogramo formado pelos cantos."""
    p0, p1, p3 = pts[0], pts[1], pts[3]
    e1, e2 = _sub(p1, p0), _sub(p3, p0)
    d = _sub(point, p0)
    l1 = max(_dot(e1, e1), 1e-12)
    l2 = max(_dot(e2, e2), 1e-12)
    return _dot(d, e1) / l1, _dot(d, e2) / l2


def _warped_params(focus, span, radius, cells=6.0, growth=1.45, cap=8):
    """Parâmetros 0..1: UNIFORMES dentro do raio (a cova e a borda pedem detalhe)
    e geométricos fora dele (parede lisa não precisa de malha).

    `span` = tamanho da face naquele eixo; `cells` = células por raio dentro da
    cova. `cap` limita as amostras por lado (orçamento de tris).
    """
    focus = min(1.0, max(0.0, float(focus)))
    step = min(0.5, (float(radius) / float(cells)) / max(float(span), 1e-9))
    params = {0.0, 1.0, focus}
    for d in (-1.0, 1.0):
        s, st = focus, step
        for _ in range(max(2, int(cap))):
            nxt = s + d * st
            if nxt <= 0.0 or nxt >= 1.0:
                break
            s = nxt
            params.add(nxt)
            if abs(s - focus) * float(span) > float(radius) * 1.05:
                st *= float(growth)  # saiu da cova: célula cresce geometricamente
    return sorted(params)


def _weld_vertices(el, nd=5):
    """Funde vértices na MESMA posição (grade nova cria ponto repetido em cada
    face vizinha — sem fundir, a aresta compartilhada vira duas e a malha abre).
    Mantém a UV do primeiro que chega e descarta faces com < 3 pontos.
    Devolve o remap (índice antigo -> novo) ou None se nada mudou.
    """
    key, remap, verts = {}, [], []
    for v in el.vertices:
        k = (round(v[0], nd), round(v[1], nd), round(v[2], nd))
        i = key.get(k)
        if i is None:
            i = len(verts)
            key[k] = i
            verts.append(tuple(v))
        remap.append(i)
    if len(verts) == len(el.vertices):
        return None
    out = []
    for f in el.faces:
        vis, uvs = [], []
        uvf = f.get("uv")
        for n, i in enumerate(f["vertices"]):
            j = remap[i]
            if vis and vis[-1] == j:
                continue
            vis.append(j)
            if uvf:
                uvs.append(uvf[n])
        if len(vis) > 1 and vis[0] == vis[-1]:
            vis.pop()
            if uvs:
                uvs.pop()
        if len(vis) < 3:
            continue
        out.append({"vertices": tuple(vis), "uv": uvs if uvf else None})
    el.vertices = [_r6(v) for v in verts]
    el.faces = out
    return remap


def _stitch_tjunctions(el, cand, eps=1e-3):
    """Costura T-junction: insere no vizinho os vértices novos que caíram sobre a
    aresta dele. Roda ANTES de deslocar (aí o ponto está exatamente na reta).

    Sem isso, densificar um quad e não o vizinho deixa a aresta com contagem de
    pontos diferente — e, quando o amassado move esses pontos, abre fenda.
    """
    verts = [tuple(v) for v in el.vertices]
    cand = [int(c) for c in (cand or ()) if 0 <= int(c) < len(verts)]
    if not cand:
        return el
    out = []
    for f in el.faces:
        vis = list(f["vertices"])
        uvs = list(f["uv"]) if f.get("uv") else None
        n = len(vis)
        ins = {}
        for k in range(n):
            a, b = vis[k], vis[(k + 1) % n]
            pa, pb = verts[a], verts[b]
            ab = _sub(pb, pa)
            L2 = _dot(ab, ab)
            if L2 < 1e-12:
                continue
            lo = [min(pa[i], pb[i]) - eps for i in range(3)]
            hi = [max(pa[i], pb[i]) + eps for i in range(3)]
            for c in cand:
                if c in vis:
                    continue
                pc = verts[c]
                if (pc[0] < lo[0] or pc[0] > hi[0] or pc[1] < lo[1]
                        or pc[1] > hi[1] or pc[2] < lo[2] or pc[2] > hi[2]):
                    continue  # fora da caixa da aresta (rejeição barata)
                d = _sub(pc, pa)
                t = _dot(d, ab) / L2
                if t <= 1e-4 or t >= 1 - 1e-4:
                    continue
                perp = _sub(d, _mul(ab, t))
                if _dot(perp, perp) > eps * eps:
                    continue
                ins.setdefault(k, []).append((t, c))
        if not ins:
            out.append(f)
            continue
        nvis, nuv = [], []
        for k in range(n):
            nvis.append(vis[k])
            if uvs:
                nuv.append(uvs[k])
            for t, c in sorted(ins.get(k, [])):
                nvis.append(c)
                if uvs:
                    ua, ub = uvs[k], uvs[(k + 1) % n]
                    nuv.append((ua[0] + (ub[0] - ua[0]) * t,
                                ua[1] + (ub[1] - ua[1]) * t))
        out.append({"vertices": tuple(nvis), "uv": nuv if uvs else None})
    el.faces = out
    return el


def _relax(el, idxs, amount=0.35, rounds=1):
    """Suaviza SÓ um subconjunto de vértices (mata pico de amassado, não achata
    o resto da peça). Laplaciano simples 1-ring."""
    idxs = set(int(i) for i in idxs)
    for _ in range(max(1, int(rounds))):
        adj = {}
        for f in el.faces:
            vis = f["vertices"]
            n = len(vis)
            for k in range(n):
                a, b = vis[k], vis[(k + 1) % n]
                adj.setdefault(a, set()).add(b)
                adj.setdefault(b, set()).add(a)
        verts = list(el.vertices)
        for i in idxs:
            nb = adj.get(i)
            if not nb:
                continue
            avg = [sum(verts[j][c] for j in nb) / len(nb) for c in range(3)]
            verts[i] = tuple(verts[i][c] * (1 - amount) + avg[c] * amount
                             for c in range(3))
        el.vertices = [_r6(v) for v in verts]
    return el


def dent(model, name, center, radius, depth=None, normal=None, rim=0.18,
         subdiv="auto", max_cuts=12, slab=None, detail=6.0, soften=0.35):
    """AMASSA a superfície com uma esfera — afunda sem furar nem separar a malha.

    Diferente de `bbcsg.subtract` (que FURA), aqui a casca é empurrada para
    dentro: o muro fica com cova, a parede continua fechada.

    center: centro da esfera que amassa (mesmas coordenadas do `Model.cube`).
    radius: raio da pegada do amassado na superfície.
    depth:  quanto afunda (default 0.35 × radius). Acima de 0.8 × radius avisa:
            o fundo pode cruzar a parede — aí o certo é `bbcsg.dent` (cratera).
    normal: direção do impacto; None = descobre pela face mais próxima de center.
            (0,0,-1) = empurrar para -Z, etc. Sempre normalizada p/ dentro.
    rim:    borda levantada em volta do amassado (0 = nenhuma; 0.18 = metal
            amassado de verdade; negativo afunda a borda em vez de levantar).
    subdiv: "auto" (default). Num Cube densifica só o que o impacto toca: a
            face do amassado, se ele couber inteiro nela (grade graduada, barato);
            se encostar na borda, a peça toda em grade uniforme (sem fenda).
            Numa malha já pronta só desloca os vértices existentes — redensificar
            malha pronta abriria fenda; pra mais detalhe chame `bbform.subdiv`
            ANTES. 0/False = não densifica; int = grade fixa (só faz sentido em
            Cube, é ignorado em malha).
    detail: células por raio no impacto (default 6). Menos = mais faceta.
    soften: suavização dos vértices que se moveram (0..1, default 0.35) — tira o
            pico/estilhaço do amassado sem achatar o resto da peça.
    slab:   quanto da espessura acompanha o amassado.
            None (default) = só a casca de impacto (parede afunda na frente e o
            verso fica — o certo para muro/parede);
            "through"      = a coluna inteira move junto (chapa fina: a espessura
            se conserva e o verso estufa);
            número         = espessura da casca afetada (ex.: 0.6 × espessura).

    Devolve a Mesh (o Cube de destino é convertido, mantendo nome/uuid/pivô/UV).
    A textura acompanha: a UV é interpolada, então o texel estica dentro da cova.
    """
    tgt = _find(model, name)
    was_cube = not hasattr(tgt, "vertices")
    el = _as_mesh(model, tgt)
    R = float(radius)
    if R <= 0:
        raise ValueError("dent: radius deve ser > 0 (pegada do amassado em unidades)")
    p, n_auto = surface_hit(model, el.name, center)
    if normal is not None:
        given = _norm(tuple(float(c) for c in normal))
        n = given if _dot(given, n_auto) >= 0 else _mul(given, -1.0)
    else:
        n = n_auto
    D = float(depth) if depth is not None else 0.35 * R
    if D <= 0:
        raise ValueError("dent: depth deve ser > 0")
    if D > 0.8 * R:
        print(f"[bbform.dent] aviso: depth={D:g} > 0.8*radius={0.8 * R:g} — o fundo "
              f"pode furar/cruzar a parede; use bbcsg.dent se quiser cratera.",
              file=sys.stderr)

    # alcance da casca, calculado ANTES de densificar: face 100% fora do alcance
    # não precisa de malha nova (economiza metade dos tris da parede).
    t0s = [_dot(_sub(v, p), n) for v in el.vertices]
    deepest0 = max(0.0, -min(t0s)) if t0s else 0.0
    if slab == "through":
        reach = None
    elif slab is None:
        reach = R if deepest0 <= 1e-6 else min(R, 0.9 * deepest0)
    else:
        reach = max(float(slab), 1e-6)

    # 1) densifica SEM abrir fenda. Só existem duas situações seguras:
    #    a) o amassado cai INTEIRO dentro de uma face -> densifica só ela, com
    #       grade graduada (a borda dela fica fora do raio, então não se move e
    #       não aparece T-junction);
    #    b) encosta na borda da face -> densifica TODAS as faces com a MESMA
    #       grade (aresta compartilhada bate ponto a ponto).
    plan = {}
    if subdiv not in (0, False, None):
        fi, safe = _hit_face(el, p, R)
        face = el.faces[fi]
        if subdiv == "auto" and safe and was_cube and len(face["vertices"]) == 4:
            pts = [el.vertices[i] for i in face["vertices"]]
            s0, t0 = _quad_params(pts, p)
            wu = _len(_sub(pts[1], pts[0]))
            hv = _len(_sub(pts[3], pts[0]))
            cap = max(4, int(max_cuts) // 2)
            plan[fi] = (_warped_params(s0, wu, R, cells=detail, cap=cap),
                        _warped_params(t0, hv, R, cells=detail, cap=cap))
        elif not was_cube:
            print(f"[bbform.dent] aviso: {el.name!r} já é malha — amassado aplicado "
                  f"nos vértices que existem (redensificar malha pronta abre fenda). "
                  f"Pra mais detalhe, chame bbform.subdiv({el.name!r}, cuts=N) antes.",
                  file=sys.stderr)
        else:
            # cubo e o amassado encosta na borda: grade UNIFORME em todas as
            # faces (aresta compartilhada bate ponto a ponto, sem fenda)
            if isinstance(subdiv, int) and not isinstance(subdiv, bool):
                cuts = max(1, int(subdiv))
            else:
                edge = 0.0
                for f in el.faces:
                    vis = list(f["vertices"])
                    for k in range(len(vis)):
                        edge = max(edge, _len(_sub(el.vertices[vis[k]],
                                                   el.vertices[vis[(k + 1) % len(vis)]])))
                cuts = max(2, int(math.ceil(edge / max(R / float(detail), 1e-9))))
            cuts = min(cuts, max(1, int(max_cuts)))
            uni = [i / cuts for i in range(cuts + 1)]
            for fj, f in enumerate(el.faces):
                if len(f["vertices"]) == 4:
                    plan[fj] = (uni, uni)
    if plan:
        first_new = len(el.vertices)
        verts = [tuple(v) for v in el.vertices]
        new_faces = []
        for fi2, f in enumerate(el.faces):
            pp = plan.get(fi2)
            if not pp:
                new_faces.append(f)
                continue
            for q, quv in _quad_grid(verts, list(f["vertices"]), f.get("uv"),
                                     pp[0], pp[1]):
                new_faces.append({"vertices": tuple(q), "uv": quv})
        el.vertices = [_r6(v) for v in verts]
        el.faces = new_faces
        remap = _weld_vertices(el)          # pontos repetidos entre vizinhos
        if remap:
            cand = sorted({remap[i] for i in range(first_new, len(remap))})
        else:
            cand = list(range(first_new, len(el.vertices)))
        _stitch_tjunctions(el, cand)        # antes de mover: fecha a costura
    elif len(el.vertices) < 16:
        print(f"[bbform.dent] aviso: {el.name!r} tem {len(el.vertices)} vértices e "
              f"não foi densificado — o amassado vai só empurrar os cantos. "
              f"Use subdiv='auto'.", file=sys.stderr)

    # 2) empurra os vértices da coluna contra a normal (com queda suave + borda)
    #    `slab` = quanto da espessura acompanha. Default: só a casca de impacto
    #    (parede amassa na frente e mantém o verso) — "through" move a coluna
    #    inteira junto (chapa fina, a espessura se conserva e o verso estufa).
    moved = 0
    out = []
    rimk = float(rim or 0.0)
    hit_ids = []
    for i, v in enumerate(el.vertices):
        rel = _sub(v, p)
        t = _dot(rel, n)
        w = 1.0 if reach is None else 1.0 - min(1.0, max(0.0, -t) / reach)
        if w <= 0.0:
            out.append(v)
            continue
        r = math.sqrt(max(_dot(rel, rel) - t * t, 0.0))
        u = r / R
        if u >= 1.0:
            out.append(v)
            continue
        f = (1.0 - u * u) ** 2
        bump = 0.0
        if abs(rimk) > 1e-9 and u > 0.45:
            bump = math.sin(math.pi * (u - 0.45) / 0.55) ** 2
        d = (-D * f + rimk * D * bump) * w
        out.append(_r6(tuple(v[i2] + n[i2] * d for i2 in range(3))))
        hit_ids.append(i)
        moved += 1
    el.vertices = out
    if moved and soften:
        _relax(el, hit_ids, float(soften), 1)
    if moved:
        _planarize_faces(el)
    el.dent = {"center": _r6(p), "normal": _r6(n), "radius": R, "depth": D,
               "rim": rimk, "moved": moved,
               "grid": {fi: (len(a), len(b)) for fi, (a, b) in plan.items()}}
    return el


# --------------------------------------------------------------------- subdiv

def subdiv(model, name, cuts=1, smooth=0.0, rounds=1):
    """Subdivide a malha (quad → cuts² quads) com UV interpolada.

    cuts:   1 = dobra cada quad em 4; 2 = em 9.
    smooth: 0 = só densifica (mantém facetas); 0.3–0.6 = arredonda (Laplaciano).
            1.0 = bem "derretido". Use 2–3 `rounds` para suavizar mais.
    """
    el = None
    for e in model.elements:
        if e.name == name:
            el = e
            break
    if el is None:
        raise KeyError(f"elemento {name!r} não existe no modelo")
    if not hasattr(el, "vertices"):
        raise TypeError(f"{name!r} é um Cube — converta para Mesh (bbkit.bevel_box) "
                        f"ou use loft/subdiv num mesh")
    cuts = max(1, int(cuts))
    verts = [tuple(v) for v in el.vertices]
    n_old = len(verts)
    new_faces, new_uvs = [], []
    for f in el.faces:
        vis = list(f["vertices"])
        uvs = f["uv"]
        if len(vis) != 4:
            # não-quad: mantém (triângulos/n-gon) — só reprojeta se perder UV
            new_faces.append(vis)
            new_uvs.append(uvs)
            continue
        # grade bilinear no quad: p(s,t) = (1-s)(1-t)a + s(1-t)b + st c + (1-s)t d
        def bilinear(a, b, c, d, s, t):
            return (a[0] * (1 - s) * (1 - t) + b[0] * s * (1 - t) + c[0] * s * t + d[0] * (1 - s) * t,
                    a[1] * (1 - s) * (1 - t) + b[1] * s * (1 - t) + c[1] * s * t + d[1] * (1 - s) * t,
                    a[2] * (1 - s) * (1 - t) + b[2] * s * (1 - t) + c[2] * s * t + d[2] * (1 - s) * t)
        p = [verts[i] for i in vis]
        uv = list(uvs) if uvs else [(0.0, 0.0)] * 4
        grid = {}
        for j in range(cuts + 1):
            for i in range(cuts + 1):
                s, t = i / cuts, j / cuts
                key = (i, j)
                if key in ((0, 0), (cuts, 0), (cuts, cuts), (0, cuts)):
                    idx = {(0, 0): 0, (cuts, 0): 1, (cuts, cuts): 2, (0, cuts): 3}[key]
                    grid[key] = (vis[idx], uv[idx], p[idx])
                else:
                    grid[key] = (None, (uv[0][0] * (1 - s) * (1 - t) + uv[1][0] * s * (1 - t)
                                        + uv[2][0] * s * t + uv[3][0] * (1 - s) * t,
                                        uv[0][1] * (1 - s) * (1 - t) + uv[1][1] * s * (1 - t)
                                        + uv[2][1] * s * t + uv[3][1] * (1 - s) * t),
                                  bilinear(*p, s, t))
        for j in range(cuts):
            for i in range(cuts):
                quad, quads_uv = [], []
                for (ii, jj) in ((i, j), (i + 1, j), (i + 1, j + 1), (i, j + 1)):
                    vid, uvv, pos = grid[(ii, jj)]
                    if vid is None:
                        vid = len(verts)
                        verts.append(pos)
                        grid[(ii, jj)] = (vid, uvv, pos)
                    quad.append(vid)
                    quads_uv.append(tuple(uvv))
                new_faces.append(quad)
                new_uvs.append(quads_uv)
    el.vertices = [_r6(v) for v in verts]
    el.faces = [{"vertices": tuple(v), "uv": u} for v, u in zip(new_faces, new_uvs)]
    first_new = n_old
    remap = _weld_vertices(el)  # a grade cria o mesmo ponto em cada face vizinha: funde
    if remap:
        cand = sorted({remap[i] for i in range(first_new, len(remap))})
    else:
        cand = list(range(first_new, len(el.vertices)))
    _stitch_tjunctions(el, cand)  # fecha a aresta onde quad denso encosta em tri
    if smooth > 0:
        _smooth(el, float(smooth), int(rounds))
        _planarize_faces(el)
    return el


def _planarize_faces(el):
    """Depois de suavizar, quad torto vira 2 triângulos (evita aviso do bbcheck)."""
    verts = list(el.vertices)
    out = []
    for f in el.faces:
        vis = list(f["vertices"])
        uvs = f["uv"] or [(0.0, 0.0)] * len(vis)
        if len(vis) == 4:
            if _len(_newell([verts[i] for i in vis])) <= 1e-9:
                continue  # quad de área zero (pontos colineares): não entra
            for piece, puv in _split_quad(vis, uvs, verts):
                if len(piece) == 3:
                    p0, p1, p2 = verts[piece[0]], verts[piece[1]], verts[piece[2]]
                    if _len(_cross(_sub(p1, p0), _sub(p2, p0))) <= 1e-9:
                        continue
                out.append({"vertices": tuple(piece), "uv": puv})
        elif len(vis) > 4:
            # n-gon (quad + pontos de costura, ou face suavizada): abre em
            # triângulos SEM criar triângulo degenerado — em leque a partir do
            # v0 os pontos colineares da aresta viram tri de área zero.
            poly = list(range(len(vis)))
            tris = []
            for _ in range(len(vis)):
                if len(poly) <= 3:
                    break
                for k in range(len(poly)):
                    i0 = poly[k - 1]
                    i1 = poly[k]
                    i2 = poly[(k + 1) % len(poly)]
                    p0, p1, p2 = verts[vis[i0]], verts[vis[i1]], verts[vis[i2]]
                    if _len(_cross(_sub(p1, p0), _sub(p2, p0))) > 1e-9:
                        tris.append((i0, i1, i2))
                        poly.pop(k)
                        break
                else:
                    break
            if len(poly) <= 3:
                if len(poly) == 3:
                    p = [verts[vis[i]] for i in poly]
                    if _len(_cross(_sub(p[1], p[0]), _sub(p[2], p[0]))) > 1e-9:
                        tris.append(tuple(poly))
                for i0, i1, i2 in tris:
                    out.append({"vertices": (vis[i0], vis[i1], vis[i2]),
                                "uv": [uvs[i0], uvs[i1], uvs[i2]]})
            else:  # polígono impossível de fatiar: leque de segurança
                for i in range(1, len(vis) - 1):
                    p0, p1, p2 = verts[vis[0]], verts[vis[i]], verts[vis[i + 1]]
                    if _len(_cross(_sub(p1, p0), _sub(p2, p0))) <= 1e-9:
                        continue  # triângulo de área zero não entra no arquivo
                    out.append({"vertices": (vis[0], vis[i], vis[i + 1]),
                                "uv": [uvs[0], uvs[i], uvs[i + 1]]})
        else:
            out.append({"vertices": tuple(vis), "uv": f["uv"]})
    el.faces = out
    return el


def _smooth(el, amount, rounds):
    """Laplaciano simples (média com vizinhos) — arredonda sem sair do low poly."""
    for _ in range(max(1, rounds)):
        adj = {}
        for f in el.faces:
            vis = f["vertices"]
            n = len(vis)
            for k in range(n):
                a, b = vis[k], vis[(k + 1) % n]
                adj.setdefault(a, set()).add(b)
                adj.setdefault(b, set()).add(a)
        new = []
        for i, v in enumerate(el.vertices):
            nb = adj.get(i)
            if not nb:
                new.append(v)
                continue
            avg = [sum(el.vertices[j][a] for j in nb) / len(nb) for a in range(3)]
            new.append(tuple(v[a] * (1 - amount) + avg[a] * amount for a in range(3)))
        el.vertices = [_r6(v) for v in new]
    return el


# ---------------------------------------------------------------- smoke test

def _smoke_test():
    import os
    import sys
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import bbcheck
    import bbmodel
    import bbtex

    m = bbmodel.Model("bbform_smoke", tex_w=256, tex_h=256, density=2)
    g = m.group("raiz", origin=(8, 8, 8))

    loft(m, "cauda", [((8, 4, 8), 2.0, 2.0), ((9, 7, 9), 1.4, 1.6, 20),
                      ((11, 10, 10), 0.6, 0.9, 40)], sides=8, group=g)
    sweep(m, "corda", [(2, 0, 2), (3, 3, 3), (6, 6, 4)], radius=[0.6, 0.5, 0.4], group=g)
    revolve(m, "sino", [(0, 0), (3, 0), (3.4, 2), (1.6, 6), (0, 8)], sides=10, group=g)
    extrude_poly(m, "engrenagem",
                 [(0, 0), (4, 1), (5, 0), (6.5, 1.5), (8, 1), (8, 8), (0, 8)],
                 depth=1.5, axis=2, group=g)
    rock(m, "pedra", (12, 1.5, 12), size=1.6, detail=1, seed=7, group=g)
    bx = loft(m, "bloco", [((0, 0, 0), 3, 3), ((0, 4, 0), 3, 3)], sides=4, group=g)
    subdiv(m, "bloco", cuts=1, smooth=0.35)
    deform(m, "bloco", bend=(15, 0), twist=10, taper=(0.7, 0.7))

    m.cube("parede", (0, 0, 0), (10, 8, 1.2))
    dent(m, "parede", center=(5, 4, 0.0), radius=2.0, depth=0.6)

    c = bbtex.Canvas.for_model(m)
    for (el, face), reg in m.uv_regions().items():
        c.fill_region(reg, "#8a7f6a")
    png = c.to_png()
    m.attach_texture_bytes(png)
    rep = bbcheck.check(m.to_dict(), style=True, detail=True, tipo="prop", topology=True)
    assert not rep["errors"], rep["errors"]
    print("bbform smoke OK —", m.stats(), "| avisos:", len(rep["warnings"]))


if __name__ == "__main__":
    _smoke_test()
