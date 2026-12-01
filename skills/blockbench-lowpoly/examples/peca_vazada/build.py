#!/usr/bin/env python3
"""
Peça vazada — exemplo DIDÁTICO de BOOLEAN de verdade (bbcsg).

Caso clássico que NÃO se resolve com sobreposição: a gema atravessa a lâmina,
então a lâmina precisa de um FURO real (com parede interna e espessura).
Aqui o furo é subtraído de verdade do sólido da lâmina, com CSG/BSP.

Ordem que funciona (importante):
    1. modele a peça que vai ser furada
    2. PINTA ela (a UV viaja para os fragmentos do corte)
    3. modele o cortador e rode bbcsg.subtract(..., interior_uv="auto")
    4. pinte SÓ a ilha nova (parede do furo) e a peça que atravessa
    5. render de cor (render_flat) para conferir pintura + render com luz p/ volume

    python3 build.py

Saídas nesta pasta: lamina_gema.bbmodel, lamina_gema.glb, preview_sheet.png,
proof_sheet.png (unlit), link.txt
"""

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.normpath(os.path.join(HERE, "..", "..", "scripts"))
sys.path.insert(0, SCRIPTS)

import bbcheck  # noqa: E402
import bbcsg  # noqa: E402
import bbglb  # noqa: E402
import bbkit  # noqa: E402
import bbmodel  # noqa: E402
import bbrender  # noqa: E402
import bbtex  # noqa: E402
import bburl  # noqa: E402

# 8 cores exatas: aço (3), gema (3), sombra do furo, contorno
C_STEEL = "#9aa6b4"
C_STEEL_L = "#c6d0dc"
C_STEEL_D = "#5d6875"
C_GEM = "#2f8fd0"
C_GEM_L = "#6cc4f0"
C_GEM_D = "#1a5b8c"
C_HOLE = "#232b35"
C_EDGE = "#33404e"


def fill(canvas, rect, color):
    """Preenche a bbox inteira (inclusive) — sem banda de painel em ilha de 1px."""
    u1, v1, u2, v2 = [int(round(x)) for x in rect]
    canvas.rect(u1, v1, max(1, u2 - u1 + 1), max(1, v2 - v1 + 1), color)


def build():
    m = bbmodel.Model("lamina_gema", tex_w=256, tex_h=256, density=2)
    raiz = m.group("raiz", origin=(8, 0, 8))

    # 1) a peça que será furada (lâmina afilada)
    lamina = bbkit.taper_box(m, "lamina", (6.6, 0, 0), (9.4, 15, 1.2),
                             shrink=(0.55, 0.25), group=raiz)
    guarda = m.cube("guarda", (4.5, 0, -0.6), (11.5, 1.8, 1.8), group=raiz)
    cabo = bbkit.bevel_box(m, "cabo", (7.2, -5.5, 0.2), (8.8, 0, 1.0), bevel=0.15, group=raiz)
    pomo = bbkit.bevel_box(m, "pomo", (6.8, -6.8, -0.2), (9.2, -5.5, 1.4),
                          bevel=0.15, group=raiz)

    # 2) PINTA ANTES do corte (a UV do corte herda daqui)
    c = bbtex.Canvas.for_model(m)
    for reg in m.uv_regions().values():
        # fill() cobre a bbox INCLUSIVE; panel() pinta só [x, x+w) e deixa a
        # última linha/coluna transparente — o canto da UV cai justo ali e vira
        # costura de 1px no render. Base primeiro, painel por cima.
        fill(c, reg, C_STEEL)
        c.panel(reg, C_STEEL, light=C_STEEL_L, dark=C_STEEL_D)
    # cabo e pomo em couro escuro, guarda em latão
    for (elem, face), reg in m.uv_regions().items():
        if elem in ("cabo", "pomo"):
            fill(c, reg, C_EDGE)
            c.panel(reg, C_EDGE, light="#425060", dark="#1d2530")
        elif elem == "guarda":
            fill(c, reg, "#b98b3d")
            c.panel(reg, "#b98b3d", light="#dcb25f", dark="#7d5a20")
    m.attach_texture_bytes(c.to_png())

    # 3) cortador cilíndrico atravessando a espessura + boolean real
    cortador = bbkit.cylinder(m, "cortador", (8, 8, 0.6), 1.45, 4.0, sides=14, axis=2,
                              group=raiz)
    res = bbcsg.subtract(m, "lamina", "cortador", interior_uv="auto")

    # 4) pinta SÓ a parede do furo e a gema (repintura = set_texture_bytes)
    c2 = bbtex.Canvas.for_model(m)
    c2.rgba = bytearray(bbtex.decode_png(m.texture_png)["rgba"])
    fill(c2, res.csg_interior_uv, C_HOLE)

    gema = bbkit.sphere(m, "gema", (8, 8, 0.6), 1.30, rings=5, sides=10, group=raiz)
    for (elem, face), reg in m.uv_regions().items():
        if elem == "gema":
            fill(c2, reg, C_GEM)
    c2.panel(m.uv_regions()[("gema", "f0")], C_GEM, light=C_GEM_L, dark=C_GEM_D)
    m.set_texture_bytes(c2.to_png())

    return m, res


def main():
    m, res = build()
    print(f"lâmina: {len(res.faces)} faces após o furo (csg_interior_uv={res.csg_interior_uv})")

    rep = bbcheck.check(m.to_dict(), style=True, detail=True, tipo="prop")
    print(f"bbcheck: {len(rep['errors'])} erros, {len(rep['warnings'])} avisos")
    for e in rep["errors"]:
        print("  ERRO", e)
    for w in rep["warnings"]:
        print("  aviso", w)

    bbrender.render_sheet(m, os.path.join(HERE, "preview_sheet.png"), size=256)
    bbrender.render_flat_sheet(m, os.path.join(HERE, "proof_sheet.png"), size=256)
    bbrender.render(m, os.path.join(HERE, "preview_hero.png"), view="hero", size=320)

    m.save(os.path.join(HERE, "lamina_gema.bbmodel"))
    with open(os.path.join(HERE, "lamina_gema.glb"), "wb") as fh:
        fh.write(bbglb.build_glb(m.bake(), "lamina_gema"))
    with open(os.path.join(HERE, "link.txt"), "w") as fh:
        fh.write(bburl.build_url(m, "lamina_gema"))
    print("ok", m.stats())


if __name__ == "__main__":
    main()
