#!/usr/bin/env python3
"""
bbcsg.py — boolean DE VERDADE (CSG/BSP) em Python puro.

Subtrai volume: fura, vaza, corta, recorta. Nada de "fingir com sobreposição".
Port do algoritmo clássico csg.js (BSP) com **UV por canto preservada** — o corte
carrega a textura da face original e as paredes novas podem ir para uma região
própria, para você pintar o "interior" (sombra de furo) separado.

Uso:
    import bbcsg
    bbcsg.subtract(m, "lamina", "cortador", interior_uv="auto")
    bbcsg.union(m, ["metade_a", "metade_b"], name="lamina")
    bbcsg.intersect(m, "a", "b")

Operações: subtract | union | intersect. Alvo e cortador podem ser nome ou o
próprio elemento (Cube/Mesh). Vários cortadores: lista.

O resultado é uma **Mesh** presa ao MESMO grupo/pivô do alvo (rig e animação
continuam válidos) com os vértices de volta no espaço local do alvo.
"""
import math
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bbmodel as bm  # noqa: E402

EPS = 1e-6
COPLANAR, FRONT, BACK, SPANNING = 0, 1, 2, 3


# ---------------------------------------------------------------------------
# vetores
# ---------------------------------------------------------------------------

def _dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _sub(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def _cross(a, b):
    return (a[1] * b[2] - a[2] * b[1],
            a[2] * b[0] - a[0] * b[2],
            a[0] * b[1] - a[1] * b[0])


def _len(a):
    return math.sqrt(_dot(a, a))


def _norm(a):
    ln = _len(a)
    return (a[0] / ln, a[1] / ln, a[2] / ln) if ln > 1e-12 else (0.0, 0.0, 1.0)


def _lerp(a, b, t):
    return (a[0] + (b[0] - a[0]) * t,
            a[1] + (b[1] - a[1]) * t,
            a[2] + (b[2] - a[2]) * t)


def _lerp_uv(a, b, t):
    return (a[0] + (b[0] - a[0]) * t,
            a[1] + (b[1] - a[1]) * t)


def _lerp_vert(va, vb, t):
    """vert = ((x,y,z), (u,v)) — interpola posição E UV no ponto de corte."""
    return (_lerp(va[0], vb[0], t), _lerp_uv(va[1], vb[1], t))


# ---------------------------------------------------------------------------
# polígono com plano
# ---------------------------------------------------------------------------

class Poly:
    """Polígono convexo = lista de (posição, uv) + plano (normal, w)."""

    __slots__ = ("verts", "normal", "w", "tag")

    def __init__(self, verts, normal=None, w=None, tag="a"):
        self.verts = verts
        self.tag = tag
        if normal is None or w is None:
            n, d = _plane_from_verts([v[0] for v in verts])
            self.normal, self.w = n, d
        else:
            self.normal, self.w = normal, w

    def flipped(self):
        vs = [(p, uv) for (p, uv) in reversed(self.verts)]
        return Poly(vs, (-self.normal[0], -self.normal[1], -self.normal[2]),
                    -self.w, self.tag)

    def area(self):
        """Área (Newell) — usada para descartar fragmento degenerado."""
        acc = 0.0
        n = len(self.verts)
        for i in range(n):
            a = self.verts[i][0]
            b = self.verts[(i + 1) % n][0]
            cx = a[1] * b[2] - a[2] * b[1]
            cy = a[2] * b[0] - a[0] * b[2]
            cz = a[0] * b[1] - a[1] * b[0]
            acc += cx * self.normal[0] + cy * self.normal[1] + cz * self.normal[2]
        return acc * 0.5


def _plane_from_verts(pts):
    """Newell: normal estável mesmo com vértices quase colineares."""
    nx = ny = nz = 0.0
    n = len(pts)
    for i in range(n):
        x1, y1, z1 = pts[i]
        x2, y2, z2 = pts[(i + 1) % n]
        nx += (y1 - y2) * (z1 + z2)
        ny += (z1 - z2) * (x1 + x2)
        nz += (x1 - x2) * (y1 + y2)
    ln = math.sqrt(nx * nx + ny * ny + nz * nz)
    if ln < 1e-12:
        return (0.0, 0.0, 1.0), 0.0
    nrm = (nx / ln, ny / ln, nz / ln)
    return nrm, _dot(nrm, pts[0])


def _split_polygon(poly, plane_n, plane_w, cf, cb, fr, bk):
    """Divide `poly` pelo plano; devolve em cf/cb (coplanar) ou fr/bk."""
    poly_type = COPLANAR
    types = []
    for pos, _uv in poly.verts:
        t = _dot(plane_n, pos) - plane_w
        typ = BACK if t < -EPS else (FRONT if t > EPS else COPLANAR)
        poly_type |= typ
        types.append(typ)

    if poly_type == COPLANAR:
        (cf if _dot(plane_n, poly.normal) > 0 else cb).append(poly)
    elif poly_type == FRONT:
        fr.append(poly)
    elif poly_type == BACK:
        bk.append(poly)
    else:
        fv, bv = [], []
        n = len(poly.verts)
        for i in range(n):
            j = (i + 1) % n
            ti, tj = types[i], types[j]
            vi, vj = poly.verts[i], poly.verts[j]
            if ti != BACK:
                fv.append(vi)
            if ti != FRONT:
                bv.append(vi)
            if (ti | tj) == SPANNING:
                denom = _dot(plane_n, _sub(vj[0], vi[0]))
                if abs(denom) > 1e-12:
                    t = (plane_w - _dot(plane_n, vi[0])) / denom
                    v = _lerp_vert(vi, vj, t)
                    fv.append(v)
                    bv.append(v)
        if len(fv) >= 3:
            fr.append(Poly(fv, poly.normal, poly.w, poly.tag))
        if len(bv) >= 3:
            bk.append(Poly(bv, poly.normal, poly.w, poly.tag))


# ---------------------------------------------------------------------------
# BSP
# ---------------------------------------------------------------------------

class _Node:
    def __init__(self, polygons=None):
        self.plane_n = None
        self.plane_w = None
        self.front = None
        self.back = None
        self.polygons = []
        if polygons:
            self.build(polygons)

    def invert(self):
        self.polygons = [p.flipped() for p in self.polygons]
        if self.plane_n is not None:
            self.plane_n = (-self.plane_n[0], -self.plane_n[1], -self.plane_n[2])
            self.plane_w = -self.plane_w
        if self.front:
            self.front.invert()
        if self.back:
            self.back.invert()
        self.front, self.back = self.back, self.front

    def clip_polygons(self, polygons):
        if self.plane_n is None:
            return list(polygons)
        fr, bk = [], []
        for p in polygons:
            _split_polygon(p, self.plane_n, self.plane_w, fr, bk, fr, bk)
        if self.front:
            fr = self.front.clip_polygons(fr)
        if self.back:
            bk = self.back.clip_polygons(bk)
        else:
            bk = []
        return fr + bk

    def clip_to(self, bsp):
        self.polygons = bsp.clip_polygons(self.polygons)
        if self.front:
            self.front.clip_to(bsp)
        if self.back:
            self.back.clip_to(bsp)

    def all_polygons(self):
        out = list(self.polygons)
        if self.front:
            out.extend(self.front.all_polygons())
        if self.back:
            out.extend(self.back.all_polygons())
        return out

    def build(self, polygons):
        if not polygons:
            return
        if self.plane_n is None:
            self.plane_n = polygons[0].normal
            self.plane_w = polygons[0].w
        fr, bk = [], []
        for p in polygons:
            _split_polygon(p, self.plane_n, self.plane_w,
                           self.polygons, self.polygons, fr, bk)
        if fr:
            if self.front is None:
                self.front = _Node()
            self.front.build(fr)
        if bk:
            if self.back is None:
                self.back = _Node()
            self.back.build(bk)


def _union_polys(a, b):
    a = _Node(a)
    b = _Node(b)
    a.clip_to(b)
    b.clip_to(a)
    b.invert()
    b.clip_to(a)
    b.invert()
    a.build(b.all_polygons())
    return a.all_polygons()


def _subtract_polys(a, b):
    a = _Node(a)
    b = _Node(b)
    a.invert()
    a.clip_to(b)
    b.clip_to(a)
    b.invert()
    b.clip_to(a)
    b.invert()
    a.build(b.all_polygons())
    a.invert()
    return a.all_polygons()


def _intersect_polys(a, b):
    a = _Node(a)
    b = _Node(b)
    a.invert()
    b.clip_to(a)
    b.invert()
    a.clip_to(b)
    b.clip_to(a)
    a.build(b.all_polygons())
    a.invert()
    return a.all_polygons()


# ---------------------------------------------------------------------------
# elemento (Cube/Mesh) -> polígonos em espaço MUNDO
# ---------------------------------------------------------------------------

def _cube_polys(model, el):
    world = model._element_world_transform(el)
    infl = float(el.inflate)
    frm = [el.frm[i] - infl for i in range(3)]
    to = [el.to[i] + infl for i in range(3)]
    verts = [world(v) for v in bm.cube_vertex_table(frm, to)]
    out = []
    for d in bm.DIRECTIONS:
        fs = el.faces[d]
        if not fs.enabled:
            continue
        idx = bm.FACE_VERTICES[d]
        corners = bm.face_uv_corners(fs.uv, fs.rotation)
        # ordem invertida = normal para FORA (mesma convenção do bake)
        vs = [(verts[idx[k]], corners[k]) for k in (3, 2, 1, 0)]
        out.append(Poly(vs, tag="a"))
    return out


def _mesh_polys(model, el):
    world = model._element_world_transform(el)
    verts = [world(v) for v in el.vertices]
    out = []
    for f in el.faces:
        vis = f["vertices"]
        uvs = f["uv"] if f["uv"] else [(0.0, 0.0)] * len(vis)
        vs = [(verts[i], tuple(uvs[k])) for k, i in enumerate(vis)]
        out.append(Poly(vs, tag="a"))
    return out


def element_polygons(model, el):
    return _cube_polys(model, el) if isinstance(el, bm.Cube) else _mesh_polys(model, el)


# ---------------------------------------------------------------------------
# transformação inversa (para gravar o resultado de volta no espaço local)
# ---------------------------------------------------------------------------

def _inverse_world(model, el):
    chain = [(list(g.rotation), g.origin) for g in model._ancestor_chain(el)]
    el_rot, el_origin = list(el.rotation), el.origin

    def inv(v):
        for rot, org in reversed(chain):
            v = bm._rotate_around([-r for r in rot], org, v)
        return bm._rotate_around([-r for r in el_rot], el_origin, v)

    return inv


# ---------------------------------------------------------------------------
# UV das paredes novas (interior do furo)
# ---------------------------------------------------------------------------

def _planar_rect_uv(poly, rect):
    """Mapeia o polígono inteiro num retângulo de UV (face plana projetada)."""
    u1, v1, u2, v2 = [float(x) for x in rect]
    n = poly.normal
    ax = max(range(3), key=lambda i: abs(n[i]))
    a, b = (ax + 1) % 3, (ax + 2) % 3
    pts = [p for p, _uv in poly.verts]
    pa = [p[a] for p in pts]
    pb = [p[b] for p in pts]
    amin, amax = min(pa), max(pa)
    bmin, bmax = min(pb), max(pb)
    da = (amax - amin) or 1e-9
    db = (bmax - bmin) or 1e-9
    out = []
    for p, uv in poly.verts:
        u = u1 + (p[a] - amin) / da * (u2 - u1)
        v = v1 + (p[b] - bmin) / db * (v2 - v1)
        out.append((p, (u, v)))
    return Poly(out, poly.normal, poly.w, poly.tag)


def _auto_interior_rect(model, polygons):
    """Aloca UMA ilha quadrada para as paredes do furo (para pintar depois)."""
    if model.alloc is None:
        raise ValueError("modelo carregado não tem alocador de UV: passe interior_uv=[u1,v1,u2,v2]")
    side = max(4, int(round(4 * float(model.density))))
    return model.alloc.alloc("csg:interior", side, side)


# ---------------------------------------------------------------------------
# polígonos -> Mesh
# ---------------------------------------------------------------------------

def _polys_to_mesh(model, name, polys, group, origin, rotation, tol=1e-4):
    verts = []
    index = {}
    faces = []
    for poly in polys:
        if len(poly.verts) < 3 or abs(poly.area()) < 1e-9:
            continue
        idxs, uvs = [], []
        for pos, uv in poly.verts:
            key = (round(pos[0] / tol), round(pos[1] / tol), round(pos[2] / tol))
            i = index.get(key)
            if i is None:
                i = len(verts)
                index[key] = i
                verts.append((round(pos[0], 4), round(pos[1], 4), round(pos[2], 4)))
            idxs.append(i)
            uvs.append((round(uv[0], 3), round(uv[1], 3)))
        if len(set(idxs)) < 3:
            continue
        faces.append({"vertices": tuple(idxs), "uv": uvs})
    if not faces:
        raise ValueError(f"CSG: {name!r} ficou sem geometria (cortador engoliu o alvo)")
    return model.mesh(name, verts, faces, group=group, origin=origin,
                      rotation=list(rotation), uv=None)


def _detach(model, el):
    if el in model.elements:
        model.elements.remove(el)
    if el.parent is not None and el in el.parent.children:
        el.parent.children.remove(el)
    if el in model.root_nodes:
        model.root_nodes.remove(el)


def _resolve(model, ref):
    if isinstance(ref, (bm.Cube, bm.Mesh)):
        return ref
    for el in model.elements:
        if el.name == ref:
            return el
    raise ValueError(f"elemento {ref!r} não existe (nomes: {[e.name for e in model.elements]})")


# ---------------------------------------------------------------------------
# API pública
# ---------------------------------------------------------------------------

def subtract(model, target, cutter, name=None, remove_cutter=True,
             interior_uv=None, keep_uncovered=False):
    """Fura/corta o `target` com o `cutter` (boolean de verdade).

    target/cutter: nome ou elemento. cutter pode ser lista (corta com todos).
    interior_uv: UV das PAREDES NOVAS (o "dentro" do furo).
        None          mantém a UV do cortador (parede some se a textura do
                      cortador estiver vazia — passe "auto")
        "auto"        aloca uma ilha quadrada nova no atlas (pinte depois:
                      `c.rect(region, cor)` — interior não pega luz, é sombra)
        [u1,v1,u2,v2] usa essa região (para reaproveitar um tom escuro da paleta)
    remove_cutter: apaga o cortador do modelo (padrão; ele era ferramenta).
    keep_uncovered: se o cortador não tocar o alvo, devolve o alvo intacto em
        vez de erro (padrão False = levanta erro, porque quase sempre é bug).

    Devolve a Mesh resultante (mesmo nome do alvo, mesma group/pivô). Ela carrega
    `mesh.csg_interior_uv` = região das paredes novas (None se não pediu).
    """
    tgt = _resolve(model, target)
    cutters = cutter if isinstance(cutter, (list, tuple)) else [cutter]
    cut_els = [_resolve(model, c) for c in cutters]

    a_polys = element_polygons(model, tgt)
    b_polys = []
    for el in cut_els:
        for p in element_polygons(model, el):
            p.tag = "b"
            b_polys.append(p)

    result = _subtract_polys(a_polys, b_polys)
    if not result:
        if keep_uncovered:
            result = a_polys
        else:
            raise ValueError(
                f"subtract({tgt.name!r}): o cortador REMOVEU tudo (alvo dentro do cortador?) "
                "— encolha o cortador, ou use keep_uncovered=True se o alvo não deve ser tocado."
            )

    inv = _inverse_world(model, tgt)
    rect = None
    if interior_uv is not None:
        rect = _auto_interior_rect(model, result) if interior_uv == "auto" else interior_uv

    final = []
    for p in result:
        if rect is not None and p.tag == "b":
            p = _planar_rect_uv(p, rect)
        vs = [(inv(pos), uv) for pos, uv in p.verts]
        final.append(Poly(vs, tag=p.tag))

    group, origin, rotation = tgt.parent, list(tgt.origin), list(tgt.rotation)
    old_name = tgt.name
    _detach(model, tgt)
    for el in cut_els:
        if remove_cutter:
            _detach(model, el)
    mesh = _polys_to_mesh(model, name or old_name, final, group, origin, rotation)
    mesh.csg_interior_uv = rect   # pintar: c.panel(res.csg_interior_uv, sombra)
    return mesh


def union(model, targets, name="csg_union", remove_sources=True):
    """Funde peças que se sobrepõem numa só Mesh água-tight (some a costura)."""
    els = [_resolve(model, t) for t in targets]
    if len(els) < 2:
        raise ValueError("union precisa de 2+ elementos")
    if len({id(e.parent) for e in els}) > 1:
        raise ValueError("union: todos os elementos precisam estar no MESMO grupo "
                         "(senão o pivô não é único)")

    sets = [element_polygons(model, el) for el in els]
    acc = sets[0]
    for nxt in sets[1:]:
        acc = _union_polys(acc, nxt)

    parent = els[0].parent
    origin, rotation = list(els[0].origin), list(els[0].rotation)
    inv = _inverse_world(model, els[0])
    final = [Poly([(inv(p), uv) for p, uv in po.verts], tag=po.tag) for po in acc]
    if remove_sources:
        for el in els:
            _detach(model, el)
    return _polys_to_mesh(model, name, final, parent, origin, rotation)


def intersect(model, a, b, name=None, remove_b=True):
    """Mantém só o volume comum (a interseção) — recorte por outro sólido."""
    ta = _resolve(model, a)
    tb = _resolve(model, b)
    pa = element_polygons(model, ta)
    pb = element_polygons(model, tb)
    for p in pb:
        p.tag = "b"
    result = _intersect_polys(pa, pb)
    if not result:
        raise ValueError("intersect: os elementos não se tocam")
    inv = _inverse_world(model, ta)
    final = [Poly([(inv(p), uv) for p, uv in po.verts], tag=po.tag) for po in result]
    group, origin, rotation = ta.parent, list(ta.origin), list(ta.rotation)
    old = ta.name
    _detach(model, ta)
    if remove_b:
        _detach(model, tb)
    return _polys_to_mesh(model, name or old, final, group, origin, rotation)


def pierce(model, target, cutter, **kw):
    """Alias explícito do caso "gema atravessa a lâmina": subtract com buraco real."""
    return subtract(model, target, cutter, **kw)


def dent(model, target, center, radius=3.0, depth=0.8, sides=16, rings=8,
         normal=None, interior_uv="auto", name=None, remove_cutter=True):
    """CRATERA: afunda com PAREDE real (subtract parcial), sem atravessar.

    A esfera do `bbform.dent` empurra a casca; aqui o volume da esfera é
    REMOVIDO, então a cova ganha parede interna, borda viva e leitura de
    "levou uma bolada" — outro material, mesmo lugar.

    center: onde a esfera bate (coordenadas do `Model.cube`).
    radius: raio da BOCA da cratera (na superfície).
    depth:  profundidade da cratera (default 0.8).
    normal: direção do impacto; None = descobre pela face mais próxima.
    sides/rings: resolução da esfera cortadora (sides >= 10 p/ cova redonda).

    A parede interna sai com UV própria: pinte `res.csg_interior_uv` de sombra.
    Devolve a Mesh (mesmo nome/grupo/pivô do alvo).
    """
    import bbkit
    from bbform import surface_hit, _local_faces

    tgt = _resolve(model, target)
    p_local, n_local = surface_hit(model, tgt.name, center)
    world = model._element_world_transform(tgt)
    hit = world(p_local)
    if normal is not None:
        given = _norm(tuple(float(c) for c in normal))
        probe = world(tuple(p_local[i] + n_local[i] for i in range(3)))
        n = given if _dot(given, _norm(_sub(probe, hit))) >= 0 else _mul(given, -1.0)
        n = tuple(n)
    else:
        n = _norm(_sub(world(tuple(p_local[i] + n_local[i] for i in range(3))), hit))

    mouth = float(radius)
    dep = float(depth)
    if mouth <= 0 or dep <= 0:
        raise ValueError("dent: radius e depth devem ser > 0")
    if dep >= mouth:
        raise ValueError("dent: depth >= radius vira hemisfério/furo — reduza depth")
    # espessura da peça na direção do impacto: cratera que chega na face de trás
    # deixa o cortador raspando o plano oposto (vira polígono degenerado)
    v_loc, _f_loc = _local_faces(tgt)
    ax = max(range(3), key=lambda i: abs(n[i]))
    pw = [world(v) for v in v_loc]
    thick = max(p[ax] for p in pw) - min(p[ax] for p in pw)
    if thick > 0 and dep > 0.85 * thick:
        dep = max(0.2, 0.85 * thick)
        print(f"[bbcsg.dent] aviso: depth maior que a espessura ({thick:g}) — "
              f"ajustado p/ {dep:g} (cratera não pode atravessar; use subtract "
              f"se quer furo).", file=sys.stderr)
    # esfera cujo CAP tem boca=mouth e profundidade=dep
    R = (mouth * mouth + dep * dep) / (2.0 * dep)
    c = tuple(hit[i] + n[i] * (R - dep) for i in range(3))
    cutter = bbkit.sphere(model, f"{tgt.name}__dent_cut", c, R,
                          rings=max(3, int(rings)), sides=max(6, int(sides)), uv=None)
    return subtract(model, tgt, cutter, name=name, interior_uv=interior_uv,
                    remove_cutter=remove_cutter)


# ---------------------------------------------------------------------------
# demo / smoke
# ---------------------------------------------------------------------------

def _demo():
    """Fura uma lâmina de verdade (boolean) e confere o buraco por dentro."""
    import bbtex
    import bbrender
    import tempfile

    m = bm.Model("csg_demo", tex_w=256, tex_h=256, density=2)
    g = m.group("raiz")
    m.cube("lamina", [6, 0, 0], [10, 16, 1.2], group=g)
    m.cube("cortador", [4, 6, -1], [12, 10, 3], group=g)
    tris_antes = 12  # cubo = 12 tris

    res = subtract(m, "lamina", "cortador", interior_uv="auto")
    assert res.name == "lamina" and res.parent is g, "nome/grupo perdidos"
    assert not any(e.name == "cortador" for e in m.elements), "cortador devia sumir"
    tris_depois = len(m.bake()["tris"])
    assert tris_depois > tris_antes, f"boolean devia criar paredes novas ({tris_antes}->{tris_depois})"

    # buraco REAL: existe parede interna (face com normal em Y dentro do vão)
    walls = [f for f in res.faces
             if all(abs(res.vertices[i][1] - 6) < 1e-6 or abs(res.vertices[i][1] - 10) < 1e-6
                    for i in f["vertices"])]
    assert len(walls) >= 2, "faltou a parede do furo (virou sobreposição?)"

    # nenhuma face do alvo passa por dentro do vão y in (6,10) com z 0..1.2:
    # ou seja, o miolo foi REMOVIDO, não coberto
    for f in res.faces:
        ys = [res.vertices[i][1] for i in f["vertices"]]
        assert not (min(ys) < 6 - 1e-6 and max(ys) > 10 + 1e-6), "face atravessa o vão (não cortou)"

    c = bbtex.Canvas(256, 256, fill=(0, 0, 0, 0))
    for key, rect in m.uv_regions().items():
        c.panel(rect, "#8a8f99", light="#b9bec7", dark="#5b6069")
    c.panel(m.uv_regions()[("lamina", "f10")], "#3b3f46", ao_color="#22252a")
    m.attach_texture_bytes(c.to_png())

    tmp = tempfile.gettempdir()
    bbrender.render_flat(m, os.path.join(tmp, "csg_flat.png"), "front", 192)
    bbrender.render(m, os.path.join(tmp, "csg_lit.png"), "front", 192)
    print(f"bbcsg smoke OK — {tris_antes} -> {tris_depois} tris, "
          f"buraco real com {len(walls)} paredes")


if __name__ == "__main__":
    if len(sys.argv) == 1 or sys.argv[1] == "--demo":
        _demo()
    else:
        print(__doc__)
