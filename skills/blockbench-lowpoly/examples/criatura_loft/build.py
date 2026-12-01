#!/usr/bin/env python3
"""
Raposinha — exemplo DIDÁTICO de modelagem POR PERFIL (bbform) + PASSE DE ARTE.

Aqui quase nada é cubo: corpo, pescoço, cabeça, focinho, orelhas, pernas e cauda
nascem de `loft` (seções que viram pele), o focinho e as bochechas usam
`extrude_poly`, e os olhos/nariz são esferas. `Model.cube` só aparece onde cubo é
a forma certa (pata).

Regras que o exemplo demonstra:
  1. `loft(sections)` = (centro, largura, altura[, twist]) — a seção é sempre
     perpendicular ao caminho, então curva não fica "torta".
  2. Cada peça tem UMA ilha de UV (uv="band"): a pintura é feita FACE A FACE,
     olhando a posição/normal 3D de cada face (barriga, dorso, meia, ponta).
  3. `subdiv(..., smooth=)` arredonda massa dura sem virar high poly.
  4. `bbcheck --topology` mostra malha aberta/n-gon/vértice solto (só informa).
  5. Preview em perspectiva + wireframe: forma se julga em 3/4, não de frente.

PASSE DE ARTE (o que separa "demo de API" de "asset apresentável"):
  - 4 famílias de cor com VALOR diferente: pelo, creme, meia escura, quase-preto.
  - Cor por PARTE + cor por FACE (dorso claro, barriga creme, ponta da cauda
    creme, meia escura na pata) em vez de gradiente borrado por faixa de pixel.
  - Cauda com VOLUME (seção cheia afinando) — loft com altura ~0 vira chapa.
  - Pata + coxa: perna fina de ponta a ponta lê como "girafa".

    python3 build.py

Saídas (nesta pasta): raposinha.bbmodel, raposinha.glb, preview_sheet.png,
preview_hero.png, preview_wire.png, link.txt
"""

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.normpath(os.path.join(HERE, "..", "..", "scripts"))
sys.path.insert(0, SCRIPTS)

import bbcheck          # noqa: E402
import bbform as form   # noqa: E402  formas por perfil
import bbglb            # noqa: E402
import bbkit as kit     # noqa: E402  detalhe fino / primitivas
import bbmodel          # noqa: E402
import bbrender         # noqa: E402
import bbtex            # noqa: E402
import bburl            # noqa: E402

# --- paleta (cute cartoon, 4 famílias com VALOR separado) -------------------
# Nada de preto/branco puro: sombra é marrom saturado, luz é creme quente.
FUR = "#d8792e"        # pelo base
FUR_HI = "#f0a45c"     # dorso/topo (luz)
CREAM = "#f6e6c8"      # barriga, peito, focinho, ponta da cauda
DARK = "#8a4a20"       # meia das patas
OUT = "#2f1c11"        # olho, nariz, sobrancelha
BLUSH = "#e2896f"      # bochecha (1 toque de vida)

# solta as cores num só lugar para o paint() consultar
COLORS = {"fur": FUR, "fur_hi": FUR_HI, "cream": CREAM, "dark": DARK,
          "out": OUT, "blush": BLUSH}


def build():
    m = bbmodel.Model("raposinha", tex_w=256, tex_h=256, density=3)

    raiz = m.group("raposinha", origin=[8, 0, 8])

    # --- corpo: tronco curto e alto, peito fundo, quadril redondo -----------
    # A criatura olha para -Z (north), convenção de mob no Blockbench.
    # Chibi: corpo médio, cabeça grande, perna curta — é o que lê "raposa fofa"
    # em 64px. Tronco comprido + perna fina lê "girafa" (era o problema antes).
    form.loft(m, "corpo", [
        ((8.0, 6.5, 10.4), 4.0, 4.0),
        ((8.0, 6.4, 8.8), 4.6, 4.8),
        ((8.0, 6.3, 7.0), 4.3, 4.5),
        ((8.0, 6.5, 5.4), 4.5, 5.0),
        ((8.0, 6.9, 4.3), 3.4, 3.9),
    ], sides=8, group=raiz)

    # --- pescoço curto e grosso (o "cachecol" que liga cabeça e peito) ------
    form.loft(m, "pescoco", [
        ((8.0, 7.3, 4.6), 3.5, 3.5),
        ((8.0, 8.6, 4.3), 3.1, 3.1),
    ], sides=8, group=raiz)

    # --- gola de pelo (ruff): o "cachecol" que lê raposa à distância -------
    form.loft(m, "gola", [
        ((8.0, 7.5, 4.55), 4.3, 4.2),
        ((8.0, 8.3, 4.45), 3.4, 3.4),
    ], sides=8, group=raiz)

    # --- cabeça GRANDE (chibi): crânio, bochecha larga, testa estreita ------
    form.loft(m, "cabeca", [
        ((8.0, 9.8, 4.6), 3.7, 3.5),
        ((8.0, 10.2, 3.6), 4.8, 4.2),
        ((8.0, 10.0, 2.6), 2.9, 2.9),
        ((8.0, 9.7, 2.0), 2.3, 2.2),
    ], sides=8, group=raiz)

    # --- focinho: duas etapas de afinamento (não vira "prato") -------------
    form.loft(m, "focinho", [
        ((8.0, 9.70, 2.15), 2.3, 1.9),
        ((8.0, 9.58, 1.60), 1.9, 1.4),
        ((8.0, 9.52, 1.15), 1.35, 1.00),
    ], sides=6, group=raiz)

    # --- orelhas grandes: loft de 4 lados + miolo creme um pouco à frente ---
    for s, sx in (("l", 1), ("r", -1)):
        form.loft(m, f"orelha_{s}", [
            ((8.0 - 1.55 * sx, 10.8, 4.05), 3.0, 1.6),
            ((8.0 - 1.95 * sx, 12.3, 3.75), 1.7, 1.2, 8),
            ((8.0 - 2.3 * sx, 13.4, 3.55), 0.35, 0.3, 16),
        ], sides=4, group=raiz)
        form.loft(m, f"orelha_in_{s}", [
            ((8.0 - 1.6 * sx, 10.9, 3.92), 1.8, 0.8),
            ((8.0 - 1.95 * sx, 12.2, 3.65), 0.95, 0.5, 8),
            ((8.0 - 2.2 * sx, 13.1, 3.48), 0.22, 0.18, 16),
        ], sides=4, group=raiz)

    # --- cauda: VOLUME cheio, sobe atrás e afina na ponta creme ------------
    form.loft(m, "cauda", [
        ((8.0, 6.3, 10.6), 2.8, 3.0),
        ((8.0, 7.0, 12.4), 3.2, 3.6),
        ((8.0, 8.8, 13.4), 2.9, 3.1),
        ((8.0, 10.6, 13.6), 2.2, 2.4),
        ((8.0, 12.0, 13.2), 1.4, 1.5),
        ((8.0, 12.9, 12.6), 0.5, 0.55),
    ], sides=8, group=raiz)

    # --- pernas: coxa -> canela -> pata pequena (nada de sapato de palhaço) -
    # (nome, x, z_topo, largura, deslocamento z por junta)
    pernas = (("fl", 6.7, 5.5, 2.4, (-0.30, 0.10, 0.0)),
              ("fr", 9.3, 5.5, 2.4, (-0.30, 0.10, 0.0)),
              ("tl", 6.5, 9.8, 3.1, (-0.55, 0.45, 0.05)),
              ("tr", 9.5, 9.8, 3.1, (-0.55, 0.45, 0.05)))
    for nome, x, z, wt, (dz1, dz2, dz3) in pernas:
        form.loft(m, f"perna_{nome}", [
            ((x, 6.0, z), wt, wt + 0.3),
            ((x, 4.2, z + dz1), wt * 0.62, wt * 0.68),
            ((x, 2.0, z + dz2), 1.30, 1.25),
            ((x, 0.55, z + dz3), 1.20, 1.10),
        ], sides=6, group=raiz)
        # pata: cubo pequeno, só o suficiente para "sentar" no chão
        m.cube(f"pata_{nome}", (x - 0.70, 0.0, z + dz3 - 0.90),
               (x + 0.70, 0.60, z + dz3 + 0.80), group=raiz)

    # --- olhos, sobrancelha e nariz (esferas/barras pequenas) --------------
    for s, sx in (("l", 1), ("r", -1)):
        kit.sphere(m, f"olho_{s}", (8.0 - 1.05 * sx, 10.30, 2.42), 0.52,
                   rings=4, sides=6, group=raiz)
    kit.sphere(m, "nariz", (8.0, 9.52, 1.05), 0.30, rings=3, sides=5, group=raiz)
    # bigodes: 3 pintas por lado — micro-detalhe que dá escala (1–2 texels)
    for s, sx in (("l", 1), ("r", -1)):
        for k, (wy, wz) in enumerate(((9.62, 1.70), (9.45, 1.85), (9.28, 2.00))):
            kit.sphere(m, f"bigode_{s}{k}", (8.0 - 0.95 * sx, wy, wz), 0.16,
                       rings=2, sides=4, group=raiz)

    # --- arredonda as duas massas grandes (mantém low poly) ----------------
    # cuts=1 dobra cada quad em 4; smooth=0.2 tira o "facetado duro" do loft
    # sem lavar a silhueta. Cabeça/patas continuam angulosas de propósito.
    form.subdiv(m, "corpo", cuts=1, smooth=0.20)
    form.subdiv(m, "cauda", cuts=1, smooth=0.16)

    return m


# --------------------------------------------------------------- pintura

def _newell(pts):
    nx = ny = nz = 0.0
    for i in range(len(pts)):
        a, b = pts[i], pts[(i + 1) % len(pts)]
        nx += (a[1] - b[1]) * (a[2] + b[2])
        ny += (a[2] - b[2]) * (a[0] + b[0])
        nz += (a[0] - b[0]) * (a[1] + b[1])
    ln = (nx * nx + ny * ny + nz * nz) ** 0.5 or 1.0
    return (nx / ln, ny / ln, nz / ln)


def _color_for(name, cen, n):
    """Escolhe a cor da FACE pela posição/normal 3D — pintar é decidir arte.

    Isso substitui "faixa de pixel" (que borra e vira xadrez): cada face recebe
    uma cor chapada, então a leitura do material vem da geometria.
    """
    y = cen[1]
    if name.startswith("olho") or name == "nariz":
        return COLORS["out"]
    if name.startswith("bigode"):
        return COLORS["cream"]
    if name.startswith("orelha_in"):
        return COLORS["cream"]
    if name == "gola":
        return COLORS["cream"] if n[1] < 0.25 else None
    if name.startswith("pata"):
        return COLORS["dark"]
    if name.startswith("perna"):
        return COLORS["dark"] if y < 2.1 else None      # meia escura
    if name == "focinho":
        return COLORS["fur"] if n[1] > 0.75 else COLORS["cream"]  # só o topo do focinho
    if name == "cauda":
        if y > 11.5:
            return COLORS["cream"]                       # ponta branca
        return COLORS["fur_hi"] if n[1] > 0.6 else None
    if name == "corpo":
        if n[1] < -0.72:
            return COLORS["cream"]                       # barriga (só a parte de baixo)
        if n[2] < -0.85 and 4.6 < y < 7.6 and abs(cen[0] - 8.0) < 1.1:
            return COLORS["cream"]                       # peitoral
        return COLORS["fur_hi"] if n[1] > 0.55 else None  # dorso iluminado
    if name in ("cabeca", "pescoco"):
        if n[1] < -0.55:
            return COLORS["cream"]                       # queixo/papo
        return COLORS["fur_hi"] if n[1] > 0.60 else None
    return None


def paint(m):
    c = bbtex.Canvas.for_model(m)

    # 1) base: POLÍGONO real de cada ilha (fill_region vazaria entre ilhas)
    for pts in m.uv_polys().values():
        c.fill_poly(pts, COLORS["fur"])

    # 2) FACE A FACE: cor por posição/normal (barriga, dorso, meia, ponta)
    painted = 0
    for el in m.elements:
        if not isinstance(el, bbmodel.Mesh):
            continue
        for f in el.faces:
            uvs = f.get("uv")
            if not uvs:
                continue
            pts = [el.vertices[k] for k in f["vertices"]]
            cen = [sum(p[i] for p in pts) / len(pts) for i in range(3)]
            cor = _color_for(el.name, cen, _newell(pts))
            if cor is None:
                continue
            c.fill_poly(uvs, cor)
            painted += 1

    png = c.to_png()
    m.attach_texture_bytes(png)
    print(f"  faces pintadas por posição: {painted}")
    return png


def main():
    m = build()
    png = paint(m)

    rep = bbcheck.check(m.to_dict(), style=True, detail=True, tipo="mob",
                        tex_override=png, topology=True)
    print(f"bbcheck: {len(rep['errors'])} erro(s), {len(rep['warnings'])} aviso(s)")
    for code, msg in rep["errors"] + rep["warnings"]:
        print(f"  [{code}] {msg}")

    # preview: 3/4 em perspectiva (forma) + wireframe (topologia)
    bbrender.render_sheet(m, os.path.join(HERE, "preview_sheet.png"),
                          views=("front", "iso", "side"), size=256)
    bbrender.render(m, os.path.join(HERE, "preview_hero.png"), view="hero",
                    size=384, perspective=34)
    bbrender.render_wire(m, os.path.join(HERE, "preview_wire.png"), view="iso", size=384)

    m.save(os.path.join(HERE, "raposinha.bbmodel"))
    with open(os.path.join(HERE, "raposinha.glb"), "wb") as f:
        f.write(bbglb.build_glb(m.bake(), "raposinha"))
    with open(os.path.join(HERE, "link.txt"), "w") as f:
        f.write(bburl.build_url(m, "raposinha"))

    print("ok", m.stats())
    return 1 if rep["errors"] else 0


if __name__ == "__main__":
    sys.exit(main())
