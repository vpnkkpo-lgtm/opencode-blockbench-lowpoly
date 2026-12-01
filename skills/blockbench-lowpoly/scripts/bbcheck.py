#!/usr/bin/env python3
"""
bbcheck.py — validador de arquivos .bbmodel (formato 5.0, tolerante a 4.x).

Checa invariantes que quebram no Blockbench ou no motor de jogo:
uuids, outliner, refs de textura, UVs fora dos limites, faces degeneradas,
stretch de texel, meshes não-planos/virados, e lint de estilo
(preto/branco puro, paleta grande demais) com --style.

O lint vale para QUALQUER estilo (cute, terror, sombrio, realista):
preto/branco puros reprovam em todos — sombra tem matiz, luz tem matiz.

`--detail` mede FIDELIDADE (o gap entre "blockout de caixas" e uma referência):
peça fina demais ausente, tudo alinhado aos eixos, nenhuma forma com bevel.
Mesh entra na conta pelo bbox dos vértices — modelo 100% orgânico também é medido
(antes o lint pulava mesh e um modelo todo curvo passava sem nenhuma checagem).

`--topology` (opt-in) audita a MALHA: vértice solto, vértice coincidente não
soldado, aresta de borda (malha aberta), aresta não-manifold e n-gon grande.
Só aviso/info: geometria aberta é legítima (asa, capa).

Uso:
    python3 bbcheck.py modelo.bbmodel [--style] [--detail] [--type mob|prop|veiculo|diorama]
                                  [--topology] [--tex textura.png]

Saída: linhas [E]/[W]/[I] e resumo. Exit code 1 se houver erro.
Uso como módulo:
    from bbcheck import check
    r = check("m.bbmodel", style=True)
    assert not r["errors"]
"""

import base64
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bbtex  # noqa: E402

UUID_RE = re.compile(r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$")
KNOWN_FORMATS = {"free", "java_block", "bedrock", "bedrock_old", "modded_entity",
                 "optifine_entity", "optifine_jpm", "skin", "image", "generic"}
KNOWN_FACES = {"north", "east", "south", "west", "up", "down"}
PROP_TRI_BUDGET = 800
CHAR_TRI_BUDGET = 3000


class Report:
    def __init__(self):
        self.errors = []
        self.warnings = []
        self.infos = []

    def E(self, code, msg):
        self.errors.append((code, msg))

    def W(self, code, msg):
        self.warnings.append((code, msg))

    def I(self, code, msg):
        self.infos.append((code, msg))

    @property
    def ok(self):
        return not self.errors

    def print(self, verbose=True):
        for level, items in (("E", self.errors), ("W", self.warnings), ("I", self.infos)):
            for code, msg in items:
                print(f"[{level}] {code}: {msg}")
        c = f"{len(self.errors)} erro(s), {len(self.warnings)} aviso(s), {len(self.infos)} info(s)"
        print(c)
        return self.ok


def _num3(v):
    return isinstance(v, (list, tuple)) and len(v) == 3 and all(isinstance(x, (int, float)) for x in v)


def _num(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool)


DETAIL_TYPES = {
    # tipo: (fracção p/ "micro", fracção p/ "sem peça fina", alerta de alinhamento)
    "mob": (0.20, 0.05, 0.85),
    "personagem": (0.20, 0.05, 0.85),
    "prop": (0.30, 0.10, 1.01),
    "veiculo": (0.15, 0.06, 0.90),
    "diorama": (0.25, 0.08, 0.95),
}


def _detail_lint(rep, elements, tipo="padrao"):
    """Fidelidade: detalhe fino presente, silhueta com rotação, formas com bevel.

    tipo = mob|prop|veiculo|diorama calibra os limiares; "padrao" usa os valores
    genéricos (micro ≤25% da maior dimensão, sem peça fina >8%).

    Mesh entra na conta pelo bbox dos vértices: antes o lint IGNORAVA mesh, e um
    modelo todo orgânico passava sem NENHUMA checagem de fidelidade.
    """
    micro, min_frac, align_max = DETAIL_TYPES.get(tipo, (0.25, 0.08, 1.01))
    dims = []
    aligned = total = meshes = 0
    for el in elements:
        name = el.get("name", "?")
        if el.get("type", "cube") == "mesh":
            meshes += 1
            vs = el.get("vertices")
            if not isinstance(vs, dict) or len(vs) < 3:
                continue
            pts = [p for p in vs.values() if _num3(p)]
            if len(pts) < 3:
                continue
            d = [max(p[i] for p in pts) - min(p[i] for p in pts) for i in range(3)]
            if min(d) <= 1e-6:
                continue
            dims.append((name, min(d), max(d)))
            total += 1  # mesh não conta como "alinhado" (a forma já quebra a caixa)
            continue
        frm, to = el.get("from"), el.get("to")
        if not (_num3(frm) and _num3(to)):
            continue
        d = [abs(to[i] - frm[i]) for i in range(3)]
        if min(d) <= 1e-6:
            continue
        dims.append((name, min(d), max(d)))
        total += 1
        rot = el.get("rotation") or [0, 0, 0]
        if all(abs(float(r)) < 1e-6 for r in rot):
            aligned += 1
    if not dims:
        return
    scale = max(d[2] for d in dims)
    min_edge = min(d[1] for d in dims)
    fine = [n for (n, mn, mx) in dims if mn <= micro * scale]
    if min_edge > min_frac * scale:
        rep.W("detail", f"[{tipo}] nenhuma peça pequena: menor aresta {min_edge:.2f}u = "
                        f"{100 * min_edge / scale:.0f}% da maior dimensão ({scale:.1f}u); "
                        f"micro deve ser ≤{100 * micro:.0f}% — use bbkit.on_face/grid_of")
    else:
        rep.I("detail", f"[{tipo}] {len(fine)} peças de detalhe (≤{100 * micro:.0f}%); "
                        f"menor aresta {min_edge:.2f}u em escala {scale:.1f}u")
    if aligned and total >= 5 and aligned / total >= align_max:
        rep.W("detail", f"[{tipo}] {aligned}/{total} cubos alinhados aos eixos — silhueta "
                        f"genérica; incline peça-chave (5-15°) ou use bbkit.bevel_box/taper_box")
    if meshes == 0 and total >= 5:
        rep.W("detail", f"[{tipo}] nenhuma forma com bevel/taper/cilindro — 100% caixas "
                        f"retas lê como blockout (bbkit.bevel_box mata esse ar)")


def _topology_lint(rep, elements):
    """Topologia de mesh (opt-in): verts soltos/duplicados, arestas abertas, n-gon.

    Só avisos/infos: geometria aberta é legítima (asa fina, capa) e o Blockbench
    aceita. A ideia é o agente VER o que deixou para trás, não reprovar o asset.
    """
    for el in elements:
        if el.get("type", "cube") != "mesh":
            continue
        label = el.get("name", "?")
        vs = el.get("vertices") or {}
        faces = el.get("faces") or {}
        keys = {k: tuple(round(float(c), 4) for c in v)
                for k, v in vs.items() if _num3(v)}
        # vértices duplicados (malha "rasgada" sem querer)
        seen = {}
        dupes = 0
        for k, p in keys.items():
            if p in seen:
                dupes += 1
            else:
                seen[p] = k
        if dupes:
            rep.I("topology", f"{label}: {dupes} vértice(s) coincidentes (não soldados) — "
                              f"ok se for costura de UV, senão bbform.subdiv duplica")
        used = set()
        edges = {}
        for f in faces.values():
            if not isinstance(f, dict):
                continue
            vis = [str(x) for x in (f.get("vertices") or [])]
            n = len(vis)
            if n > 4:
                rep.I("topology", f"{label}: face com {n} vértices (n-gon) — triangule "
                                  f"em quads/tris se a superfície enrugar")
            for i in range(n):
                a, b = vis[i], vis[(i + 1) % n]
                used.add(a)
                used.add(b)
                edges[tuple(sorted((a, b)))] = edges.get(tuple(sorted((a, b))), 0) + 1
        loose = [k for k in vs if str(k) not in used]
        if loose:
            rep.W("topology", f"{label}: {len(loose)} vértice(s) solto(s) sem face — "
                              f"puxa UV e infla o arquivo")
        border = sum(1 for c in edges.values() if c == 1)
        nonman = sum(1 for c in edges.values() if c > 2)
        if border:
            rep.I("topology", f"{label}: {border} aresta(s) de borda (malha aberta)")
        if nonman:
            rep.W("topology", f"{label}: {nonman} aresta(s) compartilhada(s) por 3+ faces "
                              f"(não-manifold) — parece geometria sobreposta")


def check(path_or_dict, style=False, tex_override=None, detail=False, tipo="padrao",
          topology=False):
    rep = Report()
    if isinstance(path_or_dict, dict):
        model = path_or_dict
        name = "<dict>"
    else:
        name = os.path.basename(str(path_or_dict))
        with open(path_or_dict, encoding="utf-8") as fh:
            try:
                model = json.load(fh)
            except json.JSONDecodeError as exc:
                rep.E("json", f"JSON inválido: {exc}")
                return {"errors": rep.errors, "warnings": rep.warnings, "infos": rep.infos, "report": rep}

    meta = model.get("meta") or {}
    fv = str(meta.get("format_version", "?"))
    fmt = meta.get("model_format", "free")
    if fv == "?":
        rep.W("meta", "sem meta.format_version (Blockbench assume antigo e pode migrar errado)")
    if fmt not in KNOWN_FORMATS:
        rep.W("meta", f"model_format {fmt!r} desconhecido")

    tex_w = tex_h = None
    res = model.get("resolution")
    if isinstance(res, dict):
        tex_w, tex_h = res.get("width"), res.get("height")
    elif model.get("textures"):
        rep.W("resolution", "sem resolution{width,height} com texturas presentes")

    # --- texturas -----------------------------------------------------------
    textures = model.get("textures") or []
    tex_pngs = {}
    for i, t in enumerate(textures):
        if not isinstance(t, dict):
            rep.E("tex", f"textures[{i}] não é objeto")
            continue
        if not isinstance(t.get("id"), str):
            rep.W("tex", f"textures[{i}].id deveria ser string, veio {t.get('id')!r}")
        src = t.get("source") or ""
        if src.startswith("data:image/png;base64,"):
            try:
                png = base64.b64decode(src.split(",", 1)[1])
                dec = bbtex.decode_png(png)
                tex_pngs[i] = dec
                if tex_w and tex_h and (dec["width"] != tex_w or dec["height"] != tex_h):
                    rep.W("tex", f"textures[{i}] é {dec['width']}x{dec['height']} "
                                 f"mas resolution é {tex_w}x{tex_h}")
            except Exception as exc:
                rep.E("tex", f"textures[{i}].source não decodifica como PNG: {exc}")
        elif src:
            rep.W("tex", f"textures[{i}].source é caminho externo (não portátil); embuta em base64")
        else:
            rep.W("tex", f"textures[{i}] sem source")

    # --- elementos ----------------------------------------------------------
    elements = model.get("elements") or model.get("cubes") or []
    by_uuid = {}
    for i, el in enumerate(elements):
        if not isinstance(el, dict):
            rep.E("el", f"elements[{i}] não é objeto")
            continue
        u = el.get("uuid")
        label = el.get("name") or f"elements[{i}]"
        if not u:
            rep.E("uuid", f"{label}: sem uuid")
        elif not UUID_RE.match(str(u)):
            rep.W("uuid", f"{label}: uuid fora do padrão: {u}")
        elif u in by_uuid:
            rep.E("uuid", f"uuid duplicado em {label} e {by_uuid[u]}")
        by_uuid[u] = label

        etype = el.get("type", "cube")
        if etype == "cube":
            _check_cube(rep, el, label, tex_w, tex_h, len(textures), textures, fmt)
        elif etype == "mesh":
            _check_mesh(rep, el, label, tex_w, tex_h, len(textures))
        else:
            rep.I("el", f"{label}: tipo {etype!r} ignorado pelo validador")

    # --- groups / outliner --------------------------------------------------
    groups = model.get("groups") or []
    group_uuids = set()
    for i, g in enumerate(groups):
        u = g.get("uuid")
        if not u:
            rep.E("group", f"groups[{i}] ({g.get('name')!r}) sem uuid")
        elif not UUID_RE.match(str(u)):
            rep.W("uuid", f"grupo {g.get('name')!r}: uuid fora do padrão")
        else:
            group_uuids.add(u)
        if "children" in g:
            rep.W("group", f"grupo {g.get('name')!r} tem children em groups[] "
                           f"(formato 5.0 separa outliner; children vai no outliner)")

    outliner = model.get("outliner") or []
    referenced = set()

    def walk_outliner(node, depth=0):
        if depth > 16:
            rep.E("outliner", "profundidade > 16 (provável ciclo)")
            return
        if isinstance(node, str):
            referenced.add(node)
            if node not in by_uuid and node not in group_uuids:
                rep.E("outliner", f"outliner referencia uuid inexistente: {node}")
        elif isinstance(node, dict):
            u = node.get("uuid")
            referenced.add(u)
            if u not in group_uuids:
                rep.E("outliner", f"nó de grupo com uuid {u} não está em groups[]")
            if "name" in node:
                rep.W("outliner", f"nó de grupo {u} repete 'name' (redundante no 5.0)")
            for c in node.get("children") or []:
                walk_outliner(c, depth + 1)
        else:
            rep.E("outliner", f"nó inválido: {node!r}")

    for node in outliner:
        walk_outliner(node)

    for u, label in by_uuid.items():
        if u not in referenced:
            rep.W("outliner", f"elemento {label} existe mas não está no outliner (invisível no BB)")

    # --- estilo -------------------------------------------------------------
    tri_count = _tri_count(elements)
    if tri_count > CHAR_TRI_BUDGET:
        rep.W("budget", f"{tri_count} triângulos — acima do teto de personagem ({CHAR_TRI_BUDGET})")
    elif tri_count > PROP_TRI_BUDGET:
        rep.I("budget", f"{tri_count} triângulos — ok para personagem, alto para prop")

    if style:
        _style_lint(rep, elements, tex_pngs, tex_override, tex_w, tex_h, fv)

    if detail:
        _detail_lint(rep, elements, tipo)

    if topology:
        _topology_lint(rep, elements)

    _uv_overlap_check(rep, elements)
    _zfight_check(rep, elements)

    return {"errors": rep.errors, "warnings": rep.warnings, "infos": rep.infos, "report": rep}


def _check_cube(rep, el, label, tex_w, tex_h, n_tex, textures, fmt):
    for key in ("from", "to"):
        if not _num3(el.get(key)):
            rep.E("cube", f"{label}: campo '{key}' deve ser [x,y,z] numérico, veio {el.get(key)!r}")
    if _num3(el.get("from")) and _num3(el.get("to")):
        frm, to = el["from"], el["to"]
        for ax in range(3):
            if frm[ax] == to[ax]:
                rep.E("cube", f"{label}: espessura ZERO no eixo {'xyz'[ax]} — face invisível/degenerada")
            elif abs(to[ax] - frm[ax]) > 8:
                rep.I("cube", f"{label}: {abs(to[ax]-frm[ax]):g} unidades no eixo {'xyz'[ax]} é bem grande")
            if to[ax] < frm[ax]:
                rep.W("cube", f"{label}: tamanho negativo no eixo {'xyz'[ax]} (from>to) — confuso, prefira inverter")
        if fmt == "java_block":
            for v in list(frm) + list(to):
                if v != int(v):
                    rep.E("cube", f"{label}: java_block exige coordenadas inteiras ({v})")
                elif not (-16 <= v <= 32):
                    rep.W("cube", f"{label}: {v} fora do range clássico -16..32 de java_block")
    if el.get("origin") is not None and not _num3(el.get("origin")):
        rep.E("cube", f"{label}: origin deve ser [x,y,z]")
    if el.get("rotation") is not None and not _num3(el.get("rotation")):
        rep.E("cube", f"{label}: rotation deve ser [x,y,z] em graus")

    faces = el.get("faces")
    if not isinstance(faces, dict):
        rep.E("cube", f"{label}: sem faces")
        return
    for missing in KNOWN_FACES - set(faces):
        rep.W("cube", f"{label}: face {missing} ausente (Blockbench desenha como se fosse null)")
    for fkey, f in faces.items():
        where = f"{label}.{fkey}"
        if fkey not in KNOWN_FACES:
            rep.W("cube", f"{where}: nome de face desconhecido")
            continue
        if not isinstance(f, dict):
            rep.E("cube", f"{where}: não é objeto")
            continue
        uv = f.get("uv")
        if uv is not None:
            if not (isinstance(uv, list) and len(uv) == 4 and all(_num(x) for x in uv)):
                rep.E("cube", f"{where}: uv deve ser [u1,v1,u2,v2] numérico, veio {uv!r}")
            else:
                u1, v1, u2, v2 = uv
                if u1 == u2 or v1 == v2:
                    rep.E("cube", f"{where}: região UV com área zero {uv} (face não desenha textura)")
                if tex_w and tex_h:
                    lo_u, hi_u = min(u1, u2), max(u1, u2)
                    lo_v, hi_v = min(v1, v2), max(v1, v2)
                    if lo_u < 0 or lo_v < 0 or hi_u > tex_w or hi_v > tex_h:
                        rep.E("cube", f"{where}: uv {uv} fora da textura {tex_w}x{tex_h}")
                    else:
                        stretch = ((hi_u - lo_u) / max(1e-6, hi_v - lo_v))
                        _stretch_check(rep, el, fkey, where, stretch)
        tex = f.get("texture", None)
        if tex is None:
            pass
        elif not _num(tex) or int(tex) != tex:
            rep.E("cube", f"{where}: texture deve ser índice inteiro ou null, veio {tex!r}")
        elif not (0 <= int(tex) < max(n_tex, 1)):
            rep.E("cube", f"{where}: texture={tex} mas há {n_tex} textura(s)")
        rot = f.get("rotation", 0)
        if rot not in (0, 90, 180, 270):
            rep.E("cube", f"{where}: face rotation deve ser 0/90/180/270, veio {rot!r}")


def _stretch_check(rep, el, fkey, where, ratio_uv):
    if not (_num3(el.get("from")) and _num3(el.get("to"))):
        return
    d = [abs(el["to"][i] - el["from"][i]) for i in range(3)]
    dims = {"north": (d[0], d[1]), "east": (d[2], d[1]), "south": (d[0], d[1]),
            "west": (d[2], d[1]), "up": (d[0], d[2]), "down": (d[0], d[2])}[fkey]
    if dims[1] < 1e-6:
        return
    ratio_face = dims[0] / dims[1]
    if ratio_uv > 0 and ratio_face > 0:
        r = ratio_uv / ratio_face
        if r > 1.5 or r < 1 / 1.5:
            rep.W("stretch", f"{where}: UV esticada ({r:.2f}x) — proporção da região difere da face")


def _check_mesh(rep, el, label, tex_w, tex_h, n_tex):
    verts = el.get("vertices")
    if not isinstance(verts, dict) or not verts:
        rep.E("mesh", f"{label}: sem vertices")
        return
    vmap = {}
    for k, v in verts.items():
        if not _num3(v):
            rep.E("mesh", f"{label}: vertex {k} inválido: {v!r}")
        else:
            vmap[k] = v
    faces = el.get("faces")
    if not isinstance(faces, dict) or not faces:
        rep.E("mesh", f"{label}: sem faces")
        return
    all_pts = list(vmap.values())
    centroid = [sum(p[i] for p in all_pts) / len(all_pts) for i in range(3)]
    for fk, f in faces.items():
        where = f"{label}.f{fk}"
        if not isinstance(f, dict):
            rep.E("mesh", f"{where}: não é objeto")
            continue
        vids = f.get("vertices")
        if not (isinstance(vids, list) and len(vids) >= 3):
            rep.E("mesh", f"{where}: vertices precisa de 3+ ids (ordem CCW vista de fora)")
            continue
        if len(set(map(str, vids))) != len(vids):
            rep.E("mesh", f"{where}: ids de vértice repetidos: {vids}")
        pts = []
        for vid in vids:
            if str(vid) not in vmap:
                rep.E("mesh", f"{where}: vértice {vid} não existe")
            else:
                pts.append(vmap[str(vid)])
        if len(pts) < 3:
            continue
        uv = f.get("uv")
        if uv is not None:
            if not isinstance(uv, dict):
                rep.E("mesh", f"{where}: uv deve ser dict vid->[u,v]")
            else:
                for vid, p in uv.items():
                    if str(vid) not in [str(x) for x in vids]:
                        rep.W("mesh", f"{where}: uv para vértice {vid} fora da face")
                    if not (isinstance(p, list) and len(p) == 2 and all(_num(x) for x in p)):
                        rep.E("mesh", f"{where}: uv de {vid} inválida: {p!r}")
                    elif tex_w and tex_h and (p[0] < 0 or p[1] < 0 or p[0] > tex_w or p[1] > tex_h):
                        rep.E("mesh", f"{where}: uv de {vid} fora da textura: {p}")
        # planarity
        n = _normal(pts)
        if n is None:
            rep.E("mesh", f"{where}: face degenerada (pontos colineares)")
        else:
            dmax = max(abs(_dot(_sub(p, pts[0]), n)) for p in pts[1:])
            if dmax > 0.02:
                rep.W("mesh", f"{where}: face não-planar (desvio {dmax:.3f}u) — triangulação imprevisível")
        tex = f.get("texture")
        if tex is not None and (_num(tex) and not (0 <= int(tex) < max(n_tex, 1))):
            rep.E("mesh", f"{where}: texture={tex} inválido")

    _winding_check(rep, label, faces, vmap)


def _winding_check(rep, label, faces, vmap):
    """Winding por TOPOLOGIA + volume assinado (imune a peça côncava).

    O teste antigo comparava a normal com o centro do elemento. Num pote, numa
    concha ou em qualquer peça com reentrância isso acusa face correta como
    "para dentro". Agora: (1) aresta usada 2x no MESMO sentido = winding
    inconsistente; (2) malha fechada com volume negativo = malha invertida.
    """
    edge = {}
    tris = []
    for fk, f in faces.items():
        if not isinstance(f, dict):
            continue
        vids = [str(v) for v in (f.get("vertices") or []) if str(v) in vmap]
        if len(vids) < 3:
            continue
        pts = [vmap[v] for v in vids]
        nv = len(vids)
        for i in range(nv):
            a, b = vids[i], vids[(i + 1) % nv]
            edge.setdefault(tuple(sorted((a, b))), []).append((fk, 1 if a < b else -1))
        p0 = pts[0]
        for i in range(1, nv - 1):
            tris.append((p0, pts[i], pts[i + 1]))

    bad = set()
    for uses in edge.values():
        if len(uses) == 2 and uses[0][1] == uses[1][1]:
            bad.update([uses[0][0], uses[1][0]])
    if bad:
        rep.W("mesh", f"{label}: winding inconsistente em {len(bad)} face(s) — aresta "
                      f"percorrida no mesmo sentido pelos dois lados (vizinha invertida)")

    fechada = bool(edge) and all(len(u) == 2 for u in edge.values())
    if fechada:
        vol = sum(_dot(a, _cross(b, c)) for (a, b, c) in tris) / 6.0
        if vol < 0:
            rep.W("mesh", f"{label}: malha fechada com volume negativo — winding virado "
                          f"para DENTRO (ordem CCW deve apontar p/ fora)")


def _tri_count(elements):
    n = 0
    for el in elements:
        if el.get("type", "cube") == "cube":
            for f in (el.get("faces") or {}).values():
                if isinstance(f, dict) and f.get("texture") is not None:
                    n += 2
        else:
            for f in (el.get("faces") or {}).values():
                if isinstance(f, dict) and isinstance(f.get("vertices"), list):
                    n += max(0, len(f["vertices"]) - 2)
    return n


def _uv_tris(uv_pairs):
    """Triangula (em leque) uma lista de (u,v) para testar sobreposição de verdade."""
    pts = [(float(u), float(v)) for (u, v) in uv_pairs]
    n = len(pts)
    return [(pts[0], pts[i], pts[i + 1]) for i in range(1, n - 1)]


def _tri_overlap(a, b, eps=1e-6):
    """SAT 2D entre dois triângulos — bbox igual NÃO quer dizer UV sobreposta.

    Depois de `subdiv`, um quad vira 2 triângulos que ocupam o MESMO retângulo de
    UV mas se ladrilham. O teste por bbox acusava centenas de falsos positivos.
    """
    for poly in (a, b):
        for i in range(3):
            x1, y1 = poly[i]
            x2, y2 = poly[(i + 1) % 3]
            nx, ny = y1 - y2, x2 - x1
            pa = [nx * p[0] + ny * p[1] for p in a]
            pb = [nx * p[0] + ny * p[1] for p in b]
            if max(pa) <= min(pb) + eps or max(pb) <= min(pa) + eps:
                return False
    return True


def _uv_overlap_check(rep, elements):
    rects = []
    for el in elements:
        etype = el.get("type", "cube")
        name = el.get("name", "?")
        if etype == "cube":
            for fkey, f in (el.get("faces") or {}).items():
                if not isinstance(f, dict) or f.get("texture") is None:
                    continue
                uv = f.get("uv")
                if not (isinstance(uv, list) and len(uv) == 4 and all(isinstance(x, (int, float)) for x in uv)):
                    continue
                u1, v1, u2, v2 = uv
                box = (min(u1, u2), min(v1, v2), max(u1, u2), max(v1, v2))
                rects.append((f"{name}.{fkey}", box,
                              _uv_tris([(box[0], box[1]), (box[2], box[1]),
                                        (box[2], box[3]), (box[0], box[3])])))
        else:
            for fk, f in (el.get("faces") or {}).items():
                uv = f.get("uv")
                if not isinstance(uv, dict) or not uv:
                    continue
                vis = f.get("vertices") or []
                pairs = [uv.get(str(v)) for v in vis]
                if any(p is None for p in pairs):
                    pairs = list(uv.values())
                pts = [(p[0], p[1]) for p in pairs
                       if isinstance(p, (list, tuple)) and len(p) == 2]
                if len(pts) < 3:
                    continue
                us = [p[0] for p in pts]
                vs = [p[1] for p in pts]
                rects.append((f"{name}.f{fk}",
                              (min(us), min(vs), max(us), max(vs)), _uv_tris(pts)))
    overlaps = 0
    for i in range(len(rects)):
        for j in range(i + 1, len(rects)):
            a, b = rects[i], rects[j]
            if (a[1][0], a[1][1], a[1][2], a[1][3]) == (b[1][0], b[1][1], b[1][2], b[1][3]) \
                    and len(a[2]) == len(b[2]):
                continue  # mesma região declarada de propósito (reuso de atlas)
            if not (a[1][0] < b[1][2] and b[1][0] < a[1][2]
                    and a[1][1] < b[1][3] and b[1][1] < a[1][3]):
                continue
            hit = any(_tri_overlap(ta, tb) for ta in a[2] for tb in b[2])
            if not hit:
                continue
            overlaps += 1
            if overlaps <= 12:
                rep.I("uv_overlap", f"UVs sobrepostas (parcial): {a[0]} e {b[0]}")
    if overlaps > 12:
        rep.I("uv_overlap", f"... e mais {overlaps - 12} sobreposições parciais")


def _zfight_check(rep, elements):
    # coleta faces de cubos como (axis, plane, u_lo, u_hi, v_lo, v_hi, name)
    faces = []
    for el in elements:
        if el.get("type", "cube") != "cube":
            continue
        frm = el.get("from"); to = el.get("to")
        if not (_num3(frm) and _num3(to)):
            continue
        name = el.get("name", "?")
        # axis 0 faces: west/east planes at frm[0]/to[0], 2D (y,z)
        # x-normal faces
        for plane, (a1, a2) in ((frm[0], (1, 2)), (to[0], (1, 2))):
            faces.append((0, plane, frm[a1], to[a1], frm[a2], to[a2], name))
        for plane, (a1, a2) in ((frm[2], (0, 1)), (to[2], (0, 1))):
            faces.append((2, plane, frm[a1], to[a1], frm[a2], to[a2], name))
        for plane, (a1, a2) in ((frm[1], (0, 2)), (to[1], (0, 2))):
            faces.append((1, plane, frm[a1], to[a1], frm[a2], to[a2], name))
    hits = 0
    for i in range(len(faces)):
        for j in range(i + 1, len(faces)):
            a, b = faces[i], faces[j]
            if a[0] != b[0]:
                continue
            if abs(a[1] - b[1]) > 1e-3:
                continue
            if a[6] == b[6]:
                continue
            # 2D overlap
            if a[2] < b[3] and b[2] < a[3] and a[4] < b[5] and b[4] < a[5]:
                hits += 1
                if hits <= 8:
                    rep.I("zfight", f"faces coplanares sobrepostas: {a[6]} e {b[6]} (eixo {a[0]}, plano {a[1]:g})")
    if hits > 8:
        rep.I("zfight", f"... e mais {hits-8} casos")
    n = 0
    for el in elements:
        if el.get("type", "cube") == "cube":
            for f in (el.get("faces") or {}).values():
                if isinstance(f, dict) and f.get("texture") is not None:
                    n += 2
        else:
            for f in (el.get("faces") or {}).values():
                if isinstance(f, dict) and isinstance(f.get("vertices"), list):
                    n += max(0, len(f["vertices"]) - 2)
    return n


def _style_lint(rep, elements, tex_pngs, tex_override, tex_w, tex_h, fv):
    png = None
    if tex_override:
        if isinstance(tex_override, (bytes, bytearray)):
            # aceita os bytes do PNG direto (é o que o quickstart da skill faz)
            png = bbtex.decode_png(bytes(tex_override))
        else:
            with open(tex_override, "rb") as fh:
                png = bbtex.decode_png(fh.read())
    elif 0 in tex_pngs:
        png = tex_pngs[0]
    if png is None:
        rep.W("style", "sem textura embutida para lint de estilo")
        return
    w, h, rgba = png["width"], png["height"], png["rgba"]

    n_black = n_white = 0
    first_black = first_white = None
    colors = set()
    for i in range(0, len(rgba), 4):
        r, g, b, a = rgba[i:i + 4]
        if a == 0:
            continue
        colors.add((r, g, b))
        if (r, g, b) == (0, 0, 0) and a == 255:
            n_black += 1
            first_black = first_black or (i // 4 % w, i // 4 // w)
        elif (r, g, b) == (255, 255, 255) and a == 255:
            n_white += 1
            first_white = first_white or (i // 4 % w, i // 4 // w)
    if n_black:
        rep.E("style", f"{n_black} px de PRETO PURO (#000) — use um tom escuro colorido "
                       f"(1º em {first_black})")
    if n_white:
        rep.E("style", f"{n_white} px de BRANCO PURO (#fff) — use creme/off-white "
                       f"(1º em {first_white})")
    if (255, 0, 255) in colors:
        rep.W("style", "magenta puro (#ff00ff) presente — é a cor-chave de transparência; use alpha real")
    if len(colors) > 20:
        rep.W("style", f"paleta com {len(colors)} cores — alvo é 8-20 num asset low poly")
    elif len(colors) > 0:
        rep.I("style", f"paleta com {len(colors)} cores")

    # densidade de texel: px por unidade em faces de cubos
    dens = []
    for el in elements:
        if el.get("type", "cube") != "cube" or not (_num3(el.get("from")) and _num3(el.get("to"))):
            continue
        d = [abs(el["to"][i] - el["from"][i]) for i in range(3)]
        dims = {"north": (d[0], d[1]), "east": (d[2], d[1]), "south": (d[0], d[1]),
                "west": (d[2], d[1]), "up": (d[0], d[2]), "down": (d[0], d[2])}
        for fkey, f in (el.get("faces") or {}).items():
            if not isinstance(f, dict) or f.get("texture") is None or not f.get("uv"):
                continue
            uv = f["uv"]
            for axis, dim in enumerate(dims.get(fkey, (0, 0))):
                size_px = abs(uv[2] - uv[0]) if axis == 0 else abs(uv[3] - uv[1])
                if dim > 1e-6:
                    dens.append(size_px / dim)
    if dens:
        dmin, dmax = min(dens), max(dens)
        if dmax / max(dmin, 1e-6) > 1.6:
            rep.W("style", f"densidade de texel inconsistente: {dmin:.1f} a {dmax:.1f} px/unidade "
                           f"(alvo: constante em todo o modelo)")
        else:
            rep.I("style", f"densidade de texel consistente (~{sum(dens)/len(dens):.1f} px/unidade)")


def _sub(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def _dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def _normal(pts):
    n = _cross(_sub(pts[1], pts[0]), _sub(pts[2], pts[0]))
    ln = (_dot(n, n)) ** 0.5
    if ln < 1e-9:
        return None
    return (n[0] / ln, n[1] / ln, n[2] / ln)


def _apply_fix(path, argv):
    """Corrige automaticamente pixels preto/branco puros na textura embutida."""
    import base64, json as _j, os
    with open(path, encoding="utf-8") as fh:
        model = _j.load(fh)
    changed = 0
    for t in (model.get("textures") or []):
        src = t.get("source") or ""
        if not src.startswith("data:image/png;base64,"):
            continue
        import sys as _s
        _s.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        import bbtex
        png = base64.b64decode(src.split(",", 1)[1])
        dec = bbtex.decode_png(png)
        rgba = bytearray(dec["rgba"])
        for i in range(0, len(rgba), 4):
            r, g, b, a = rgba[i:i + 4]
            if a == 0:
                continue
            if (r, g, b) == (0, 0, 0):
                rgba[i:i + 3] = bytes((18, 18, 28))
                changed += 1
            elif (r, g, b) == (255, 255, 255):
                rgba[i:i + 3] = bytes((240, 240, 235))
                changed += 1
        new_png = bbtex.encode_png(dec["width"], dec["height"], rgba)
        t["source"] = "data:image/png;base64," + base64.b64encode(new_png).decode("ascii")
    out = path
    if "--out" in argv:
        out = argv[argv.index("--out") + 1]
    else:
        root, ext = os.path.splitext(path)
        out = root + ".fixed" + (ext or ".bbmodel")
    with open(out, "w", encoding="utf-8") as fh:
        _j.dump(model, fh, separators=(",", ":"))
    print(f"fix aplicado: {changed} px corrigidos -> {out}", file=__import__("sys").stderr)


def main(argv):
    if not argv or argv[0] in ("-h", "--help"):
        print(__doc__)
        return 2
    path = argv[0]
    style = "--style" in argv
    detail = "--detail" in argv
    tipo = "padrao"
    if "--type" in argv:
        tipo = argv[argv.index("--type") + 1]
        detail = True
    tex = None
    if "--tex" in argv:
        tex = argv[argv.index("--tex") + 1]
    json_out = "--json" in argv
    fix = "--fix" in argv
    topo = "--topology" in argv
    if fix:
        _apply_fix(path, argv)
    r = check(path, style=style, tex_override=tex, detail=detail, tipo=tipo,
              topology=topo)
    ok = r["report"].print() if not json_out else (not r["errors"])
    if json_out:
        import json as _j
        print(_j.dumps({"errors": r["errors"], "warnings": r["warnings"],
                        "infos": r["infos"], "ok": ok}, indent=2))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
