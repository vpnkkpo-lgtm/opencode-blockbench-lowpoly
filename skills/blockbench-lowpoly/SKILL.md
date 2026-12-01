---
name: blockbench-lowpoly
description: >-
  Toolkit Python puro (sem MCP, sem dependências) para autorar assets 3D low poly por código em diversos estilos de arte (cute cartoon, terror/horror, sombrio/dark fantasy, realista, etc) — gera .bbmodel (JSON), pinta a textura via Canvas, valida (bbcheck), renderiza previews PNG (bbrender), exporta GLB (bbglb), monta o link do web app Blockbench (bburl) e gera card de divulgação multi-tema (bbcard). Use ao criar personagens, props, mobs, ícones 3D, dioramas, armas, veículos ou qualquer modelo para Blockbench/glTF sem abrir o editor. Gatilhos: blockbench, bbmodel, glb pixel art, asset 3D procedural, card de divulgação, vitrine de asset.
---

# Blockbench LowPoly — Gênese Procedural de Assets Low Poly (multi-estilo)

Toolkit 100% Python puro para o agente **autorar assets 3D low poly por código** — em qualquer estilo de arte (cute, terror, sombrio, realista...) — e entregar em 4 formatos: `.bbmodel` (projeto nativo Blockbench), `.glb` (motor/engine), PNGs de preview e um link que abre o modelo direto no web app Blockbench. Zero dependências externas, zero MCP, zero editor.

> **Escolha o estilo ANTES de modelar.** Cada estilo tem guia próprio em `references/style-*.md` (proporções, paleta, superfície, QC). O pipeline é o mesmo para todos; o que muda é silhueta + pintura. O clima vem SEMPRE da textura pintada (render/GLB usam luz neutra).
>
> **Leia `references/painting-core.md` antes do guia do estilo.** Ele tem a mecânica que vale nos quatro — convenção de normal (frente = `N[2] < -0.55`), calibração do render (frente ×0.81), anatomia da ladder (ΔL entre degraus), orçamento de sombra (≤2 degraus) e de grão. Os `style-*.md` dizem **o que** pintar; o core diz **como**, com números medidos. Se os dois divergirem, o core vence.

## Estrutura

```
scripts/bbmodel.py   builder: Model/Group/Cube/Mesh, UV, mirror, bake, load/save
scripts/bbkit.py     fidelidade: formas (bevel/taper/wedge/pyramid/cylinder/sphere), detalhe por FACE (on_face/grid_of/edge_trim), simetria e pós-edição
scripts/bbform.py    FORMAS POR PERFIL: loft/sweep/revolve/extrude_poly/rock/subdiv/deform/dent (o que não é caixa)
scripts/bbtex.py     PNG puro (encode/decode) + Canvas de pintura cartoon
scripts/bbcheck.py   validador (geometria, UV, outliner, estilo, fidelidade, budgets)
scripts/bbglb.py     exportador GLB (glTF 2.0 binário, textura embutida)
scripts/bburl.py     link do web app Blockbench + roundtrip de verificação
scripts/bbrender.py  rasterizador software: previews ortho/iso/hero + render_flat (cor exata, sem luz)
scripts/bbcsg.py     boolean real (CSG/BSP): subtract/union/intersect com UV preservada
scripts/bbcard.py    card de divulgação (vibe loja, multi-tema) a partir do .bbmodel
templates/palettes_cute.json      7 paletas cute (roles: outline/base/light/dark/accent/blush/shadow)
templates/palettes_horror.json    5 paletas terror (roles: .../accent/glow/shadow)
templates/palettes_dark.json      4 paletas sombrias (roles: .../accent/metal/shadow)
templates/palettes_realistic.json 5 paletas realistas (roles: .../accent/shadow, sem contorno)
references/           spec do formato, pitfalls, workflow + guias de estilo (cute, terror, sombrio, realista)
examples/mascote_cogumelo/build.py  exemplo DIDÁTICO da ESTRUTURA do pipeline — leia para entender e crie o seu do zero (não é base p/ copiar/retexturar)
examples/criatura_loft/build.py      exemplo DIDÁTICO de FORMA + PASSE DE ARTE: raposa quase sem cubo, pintada
                                     face a face por posição/normal (barriga, dorso, meia, ponta)
examples/peca_vazada/build.py        exemplo DIDÁTICO de BOOLEAN: lâmina furada de verdade com a gema atravessando
                                     (pinta antes → subtract → pinta a parede do furo → render_flat)
```

## Quickstart

```python
import sys, os
sys.path.insert(0, os.path.expanduser("~/.config/opencode/skills/blockbench-lowpoly/scripts"))
from bbmodel import Model
import bbtex, bbcheck, bbrender, bburl

m = Model("cogumelo", tex_w=128, tex_h=128, density=2)   # density = px por unidade
corpo = m.group("corpo", origin=(8, 0, 8))
m.cube("tronco", (5, 0, 5), (11, 8, 11), group=corpo,
       faces=["north","east","south","west"])            # up/down omitidos = econômicos

c = bbtex.Canvas.for_model(m)
c.panel(m.uv_regions()[("tronco","north")], "#f6ddb8", light="#fdefd6", dark="#e8c894")
png = c.to_png()
m.attach_texture_bytes(png)

rep = bbcheck.check(m.to_dict(), style=True, tex_override=png)  # E/W/I + lint de estilo
bbrender.render_sheet(m, "preview.png", size=384)
m.save("asset.bbmodel")
with open("asset.glb","wb") as f: f.write(__import__("bbglb").build_glb(m.bake(), "asset"))
open("link.txt","w").write(bburl.build_url(m, "asset"))
```

### Quando a peça não é caixa (use `bbform`)

```python
import bbform as form

# cauda/braço/chifre: seções que viajam (centro, largura, altura[, twist])
form.loft(m, "cauda", [((8, 6, 11), 3.0, 3.0), ((8, 8, 13.5), 2.4, 3.2),
                       ((8, 11, 14), 0.6, 1.2, 25)], sides=6, group=corpo)
# objeto radial: perfil (raio, altura) girado — raio 0 = polo
form.revolve(m, "sino", [(0,0), (2.5,0), (2.8,2), (1.4,6), (0,7.5)], sides=10, group=corpo)
# chapa/placa com recorte: polígono 2D (aceita CÔNCAVO) extrudado
form.extrude_poly(m, "escudo", [(0,0), (3,-1), (6,0), (5,5), (0,5)], depth=0.6, axis=2, group=corpo)
# massa irregular determinística (pedra, cristal)
form.rock(m, "pedra", (12, 1.5, 12), size=1.6, detail=1, seed=7, group=corpo)

# todas nascem com UMA ilha de UV: pintar é fill_poly + faixas
for pts in m.uv_polys().values():
    c.fill_poly(pts, "#e8913a")
```

## Fluxo de trabalho recomendado

1. **Planeje no papel**: silhueta legível a 64px, proporções (cabeça 35–50% em "cute"), orçamento de tris (prop ≤800, personagem ≤3000).
2. **Estilo, paleta e referência** — guia em `references/style-<estilo>.md`, paletas em `templates/palettes_<estilo>.json` (`bbtex.load_palette`). Se houver referência (imagem), LEIA com a tool `read` e traduza antes de modelar: `references/detail-and-manipulation.md` seção 0 tem a tabela "o que você vê → qual chamada de bbkit". NUNCA #000000/#ffffff puros (reprova em QUALQUER estilo).
3. **Construa a geometria em 3 escalas** — macro (silhueta) com `Model.cube`, meso (massas que quebram o bloco) e **micro (detalhe ≤25% da escala)**. `Model.cube` sozinho dá blockout: use `bbkit` — `bevel_box`/`taper_box`/`wedge`/`cylinder`/`sphere` nas peças de silhueta e `on_face`/`grid_of`/`edge_trim` para detalhe pequeno apoiado na face de outra peça (nunca adivinhe coordenada). `from < to` sempre; pivô (`origin`) na junta quando fizer parte de rig. Guia: `references/detail-and-manipulation.md`.
   - **Peça que atravessa/fura outra** (gema na lâmina, corrente no elo, alça no corpo): modele o cortador e chame `bbcsg.subtract` — furo real com parede interna. Ver "Boolean de verdade".
   **Antes de abrir uma caixa, pergunte se a peça tem eixo ou perfil**: membro, cauda, chifre, capa, sino, pote, escudo, pedra → `bbform` (`loft`/`sweep`/`revolve`/`extrude_poly`/`rock`), e o cubo só onde cubo é a forma certa. Árvore de decisão: `references/forms-and-profiles.md`.
4. **Pinte a textura** com o Canvas usando `uv_regions()` como mapa. Use `panel()` nas faces, `outline_region()` para contorno, `eyes/blush/mouth_smile` p/ a cara, `spot(snap=True)` p/ pintas.
5. **Valide**: `bbcheck.check(d, style=True, detail=True, tex_override=png)` — persiga 0 erros e 0 avisos. O `--detail` mede fidelidade (peça fina, rotação, bevel).
6. **Preview e QC visual**: `bbrender.render_sheet` + `render(..., view="hero")` e LEIA os PNGs (mas confira pixels críticos em ASCII: render suaviza e esconde defeito de pixel art).
   - **O render com luz NÃO é prova de pintura.** `render` aplica luz fixa (ambient 0.58 + key 0.45 + fill 0.18): clareia e achata os degraus de valor, então um `panel(base, light, dark)` de 3 tons pode ler como 2. Para julgar COR rode também `bbrender.render_flat(...)` / `render_flat_sheet(...)` — unlit, texel cru. Ver "Cor vs forma: qual render usar".
7. **Entregue**: save `.bbmodel`, `bbglb.build_glb`, `bburl.build_url` → `link.txt`. Itere rodando o build de novo (tudo é determinístico).
8. **Card de divulgação** (opcional, se pedirem vitrine/preço): `python3 scripts/bbcard.py --model asset.bbmodel --preview preview.png --theme <vibe> --desc "..." --out card.png [--price "R$ 19,90"]`. O `--model` puxa nome e stats sozinho; o tema só muda o visual.
9. **Se o modelo é animado**: chame `bbmodel.preserve_animations(prev, m)` antes do save (seção "Animações").

## API essencial

### bbmodel.py
- `Model(name, tex_w, tex_h, density=2, format="free")` — textura e resolução.
- `m.group(name, origin, rotation=(0,0,0), color=None, parent=None)`
- `m.cube(name, frm, to, group, origin=None, rotation=None, inflate=0.0, mirror_uv=False, faces=None, uv=None)` — `faces` = subconjunto das 6 direções; `uv=None` auto-aloca por face; dict por face p/ manual.
- `m.mesh(name, vertices, faces, group, uv="planar", uv_axis=None)` — só `free`; faces CCW vistas de fora; quads planares. `uv` aceita ainda `"cylindrical"|"strip"|"spherical"|"project"` (UMA ilha p/ o mesh todo), `[u1,v1,u2,v2]` (ilha nesse retângulo) ou `None` (cor sólida) — ver `references/forms-and-profiles.md` §8.
- `m.uv_polys()` — `{(elemento, face): [(u,v), ...]}` = o POLÍGONO real da ilha (para `Canvas.fill_poly`; em mesh curvo o `fill_region` vaza).
- `Cube.mirror(axis, center)` / `Mesh.mirror(axis, center)` — espelha DO cubo para o centro (axis 0/1/2 = X/Y/Z).
- `m.uv_regions()` — `{(elemento, face): [u1,v1,u2,v2]}` para pintar.
- `m.bake()` — tris em espaço mundo com UV por canto (usado por GLB/render).
- `m.set_texture_bytes(png)` — **substitui** a textura principal (repintura/iteração). `attach_texture_bytes` só ADICIONA e a principal continua sendo a primeira — repintar com ele é ignorado em silêncio.
- `m.stats()` — elements/groups/tris/uv_regions/tex_used_pct.
- `m.save(path)`, `Model.load(path)`, `m.reset_alloc()` (só p/ carregados; ver pitfalls).
- `m.validate(style=False, detail=False, tipo="padrao", topology=False)` — roda bbcheck em memória.
- `m.animations` — lista de dicts de animação no formato do BB; `to_dict()` já emite (não zera).
- `m.animation(name, loop="loop", length=1.0)` — cria/retorna animação.
- `m.keyframe(anim, bone, channel, time, value)` — adiciona keyframe.
- `bbmodel.preserve_animations(prev, m)` — **obrigatório em rebuild de modelo animado** (ver seção abaixo).
- `m.locator(name, origin, parent, rotation)` — ponto de attach/efeito (grupo vazio).
- `bbmodel.det_uuid(kind, name)` — uuid determinístico (uuid5); é o que mantém ossos estáveis entre builds.

### bbkit.py — fidelidade + manipulação direta
- Formas (viram Mesh): `bevel_box(frm,to,bevel=0.2)` (mata o ar de caixote), `taper_box(shrink,offset)`, `wedge(axis=0|2)`, `pyramid(apex)`, `cylinder(center,radius,height,sides=8,axis)`, `sphere(center,radius,rings,sides)`.
- Detalhe por face: `on_face(m, name, parent, face, cu, cv, du, dv, depth, sink, grid)`; `grid_of(m, prefix, parent, face, nu, nv, ...)` (rebites/dentes); `edge_trim(m, prefix, parent, face, thickness, sides)` (frisos/aros). Bases u/v por face em `bbkit.FACE_BASIS`. Detalhe nunca menor que 1 texel; faces laterais vêm desligadas por default.
- Simetria/cópias: `duplicate(m, name, new, offset)`, `mirror_group(m, [nomes], axis, center)`, `Cube.mirror`, `Mesh.mirror`.
- Pós-edição: `find/bounds/translate/resize/set_extent/set_origin/rotate/remove/snap`.
- Guia completo + regras de densidade: `references/detail-and-manipulation.md`.

### bbform.py — formas por PERFIL (o que não é caixa)
- `loft(m, name, sections, sides=8, cap=True, group=None)` — `sections=[((x,y,z), largura, altura[, twist°]), ...]`; a seção é sempre perpendicular ao caminho (tangente central), então curva não torce. Membros, cauda, chifre, asa, capa, pescoço.
- `sweep(m, name, path, radius, sides=6)` — tubo por caminho; `radius` número ou lista (um por ponto). Corda, raiz, veia, tentáculo.
- `revolve(m, name, profile, sides=10, axis=1, center=(0,0,0), arc=360, cap=True)` — `profile=[(raio, altura), ...]`; **raio 0 = polo**. Sino, pote, capacete, troféu, roda; `arc<360` = concha/meia-lua.
- `extrude_poly(m, name, pts, depth, axis=2, base=0.0)` — polígono 2D **CÔNCAVO** (ear clipping) extrudado. Engrenagem, escudo, asa de morcego, folha, chapa recortada.
- `rock(m, name, center, size, detail=1, seed=0, jitter=0.22, squash=(1,1,1))` — icosaedro subdividido + jitter determinístico. Pedra, cristal, detrito.
- `subdiv(m, name, cuts=1, smooth=0.0, rounds=1)` — densifica (quad → cuts²) e arredonda (Laplaciano). Quad torto vira triângulo depois de suavizar.
- `deform(m, name, bend=(0,0), twist=0, taper=(1,1), axis=1)` — entorta (arco real), torce e afina uma **Mesh** já existente. Cubo não dobra.
- `dent(m, name, center, radius, depth=None, normal=None, rim=0.18, subdiv="auto", max_cuts=12, slab=None, detail=6.0, soften=0.35)` — **amassa** a superfície com uma esfera (cova + borda levantada) sem furar: a casca afunda e o verso fica. Aceita Cube (converte pra Mesh, mantém nome/uuid/pivô/UV). `depth` default 0.35×radius; `rim` 0 = cova lisa, negativo = borda afundada; `slab="through"` move a coluna inteira (chapa fina). Malha já pronta só desloca vértices — densifique antes com `subdiv`.
- `surface_hit(m, name, point) -> (ponto_na_superfície, normal)` — onde uma coordenada bate na peça (o `dent` usa por dentro; serve pra posicionar impacto/decalque).
- `triangulate(pts)` — ear clipping 2D, exportado.
- Todas nascem com **uma ilha UV** por peça (`uv="band"`); peça com tampa ganha uma ilha extra pequena (`<nome>:caps`, uma fatia por tampa), então pintar é `fill_poly` + faixas. Árvore de decisão, receitas e anti-padrões: `references/forms-and-profiles.md`.
- `from bbkit import loft, revolve, extrude_poly, rock, subdiv, deform` também funciona (re-export preguiçoso).

### bbtex.py
- `Canvas.for_model(m)`, `encode_png`/`decode_png`, `col/hexof/shade/mix/load_palette`.
- Escrita: `set/rect/line_h/line_v/ellipse/fill_region`.
- Polígono de ilha (mesh curvo/côncavo): `fill_poly(pts, cor, inset=0)`, `outline_poly(pts, cor)`, `panel_poly(pts, base, light=None, dark=None)`. Use com `m.uv_polys()`.
- Regiões: `region_bbox/fill_region/panel(base,light,dark)/ao/outline_region/hstripes/vstripes/dots/checker/dither`.
- Cara: `eyes(eye_color, spark_color, size, gap, y_frac)/blush/mouth_smile/mouth_o`.
- Pintas: `spot(region, cx_frac, cy_frac, r, snap=True)` — use `snap=True` e r≥2.4 (senão vira losango/cruz), `spots()` para lote.
- Finalização: `bleed(region, px=1)` (sangra borda 1px nas junções), `to_png(indexed=None)`, `palette_used()`.

### bbcheck.py
- `bbcheck.check(path_ou_dict, style=False, tex_override=None, detail=False, tipo="padrao", topology=False)`. `tex_override` aceita **caminho ou bytes PNG**.
- CLI: `python3 bbcheck.py modelo.bbmodel [--style] [--tex textura.png] [--detail] [--type mob] [--topology]` (exit 1 se houver erro).
- Checa: uuid/refs do outliner, texture index, UV dentro dos bounds, from<to, faces duplicadas, área zero, stretch >1.5×, planicidade de mesh, winding por topologia + volume assinado (imune a peça côncava), Java-block −16..32, budgets de tris.
- `--style`: preto/branco puro = ERRO; magenta = aviso; paleta >20 = aviso; densidade de texel com variação >1.6× = aviso.
- `--detail` (fidelidade): peça fina ausente (>8% da maior dimensão), tudo alinhado aos eixos, nenhuma forma com bevel/taper. **Mesh entra na conta pelo bbox dos vértices** (modelo 100% orgânico também é medido).
- `--topology` (opt-in, só aviso/info): vértice solto, vértice coincidente (não soldado), aresta de borda (malha aberta), aresta não-manifold, n-gon grande.
- Checa também: UV overlap (info), z-fighting/coplanar (info), `--json` para CI, `--fix` para corrigir preto/branco puros.

### bbglb.py / bburl.py / bbrender.py
- `bbrender.render(model_ou_baked, path, view="iso"|"front"|"side"|"hero"|..., size, supersample=2, outline=False, perspective=None)` — `perspective=<distância em unidades>` (ex.: 2.5× a altura) revela volume que a ortográfica achata; `None` = ortográfica. `bbrender.render_sheet(model, path, views=(...), perspective=None)` = front+iso+side.
- `bbrender.render_wire(model, path, view="iso", size, hidden=False)` — wireframe com teste de profundidade: mostra se o `loft` torceu, se o `subdiv` exagerou, se o `bevel` cortou errado.
- `bbcsg.subtract(model, alvo, cortador, name=None, interior_uv=None, remove_cutter=True, keep_uncovered=False)` — **boolean real**: fura/corta de verdade (CSG/BSP com UV). Cortador pode ser lista. Resultado = Mesh no mesmo grupo/pivô.
- `bbcsg.dent(model, alvo, center, radius=3.0, depth=0.8, sides=16, rings=8, normal=None, interior_uv="auto", name=None, remove_cutter=True)` — **cratera dura**: subtrai uma esfera auto-posicionada (boca = pegada, fundo = `depth`). Tem parede interna real — use quando o amassado precisa furar/afundar de verdade, não só deformar. `depth` maior que a espessura da peça é reduzido a 0.85× com aviso (cratera não atravessa; p/ furo use `subtract`).
- `bbcsg.union(model, [alvos], name="csg_union")` / `bbcsg.intersect(model, a, b)` / `bbcsg.pierce(...)` (alias de subtract p/ "gema atravessa a lâmina"). CLI/self-test: `python3 bbcsg.py --demo`.
- `bbrender.render_flat(model_ou_baked, path, view="iso", size, supersample=2, outline=False, perspective=None, alpha=False)` (**alias `render_color`/`render_proof`**) — **render de COR, unlit**: mostra o texel exato, sem lambert, sem AO de luz. É o preview que prova paleta, contorno 1px, `dither`, AO pintado, sangria e nº de cores. `alpha=True` copia o alpha da textura (recorte em vez de opaco).
- `bbrender.render_flat_sheet(model, path, views=("front","iso","side"), size, perspective=None, outline=False)` — folha unlit multi-view. Rode **junto** com `render_sheet`: a diferença entre as duas é exatamente o quanto a luz mentiu sobre os seus valores.
- CLI: `python3 bbrender.py modelo.bbmodel saida.png [view] [size] [--flat]` (`--flat` = render de cor); self-tests: `--demo` (com luz) e `--demo-flat` (prova que sai cor exata).
- `bbglb.build_glb(baked, name) -> bytes` (indexado, KHR_materials_unlit, sampler NEAREST, CLAMP); `bbglb.check_glb(data)`; CLI `--export modelo.bbmodel saida.glb`.
- `bburl.build_url(model, nome) -> str`; `bburl.verify(url)` roundtrip; CLI `--out link.txt --verify`.

### bbcard.py — card de divulgação (vibe "quero isso no meu jogo")
- `python3 bbcard.py --model asset.bbmodel --preview preview.png --theme casual --desc "..." --out card.png`
- `--model` lê o `.bbmodel` e preenche **nome + stats automáticos** (polígonos, textura, formato, elementos). `--info` explícito tem prioridade e entra depois.
- `--theme` só muda o **visual** (paleta, fundo, decoração); textos são padrão em todos: `casual | horror | dark_fantasy | sci_fi | natureza | royal`.
- `--preview` = PNG do `bbrender.render(..., view="hero")`. Sem preview cai num placeholder circular.
- `--price "R$ 19,90" [--old-price "R$ 39,90"]` → etiqueta de preço no lugar do selo grátis + CTA vira "COMPRAR AGORA".
- `--badge` / `--cta` sobrepõem os textos padrão de selo e botão.
- Uso programático: `import bbcard` e monte o canvas chamando `hero_panel/title_block/checklist/stat_bar/cta_button/seal/price_tag`; temas em `bbcard.THEMES`.
- O preview do card vem do `bbrender.render_sheet`/`render` — rode o render antes do card.

## Animações — preservar no rebuild (NÃO pule)

Modelos animados às vezes são authoring por script e depois animados por tool
externa (ex.: `bbanim_*`), que grava `animations` direto no `.bbmodel`. O script
`build.py` reconstrói o modelo do zero, então **sem os 3 passos abaixo toda
animação é apagada silenciosamente**.

1. **Snapshot** do arquivo anterior no início do `main()`:
   ```python
   prev = None
   if os.path.exists(bb_path):
       prev = json.load(open(bb_path, encoding="utf-8"))
   ```
2. **Construa** o modelo novo normalmente (`m = build()`).
3. **Religue** as animações por NOME de osso, antes de `save`/`build_url`:
   ```python
   if prev and prev.get("animations"):
       bbmodel.preserve_animations(prev, m)
   ```

Por que funciona: `animations[].animators` é indexado pelo **UUID do osso**, e o
build reconstrói a hierarquia. Como `Model` usa **uuid determinístico**
(`det_uuid`, derivado do nome), ossos de mesmo nome mantêm o mesmo UUID — e o
`preserve_animations` ainda remapeia por nome e descarta ossos que sumiram
(avisa no stderr). Efeito colateral bom: build vira byte-idêntico entre execuções.

`preserve_animations` aceita dict, caminho `.bbmodel` ou `Model` carregado.

## Link do web app — a extensão é obrigatória

```
https://web.blockbench.net/#loadtype=json&loadname=NOME.bbmodel&loaddata=DADOS
```

O web app escolhe o codec pela **extensão do `loadname`** (`js/io/io.js`:
`pathToExtension(file.path)` contra `codec.load_filter.extensions`). Sem
`.bbmodel` no `loadname`, nenhum codec casa e o app mostra **"invalid format"**
(`unsupportedFileFormatMessage`). `bburl.build_url()` já acrescenta a extensão e
`bburl.verify()` falha se ela faltar — então nunca gere a URL à mão.

O `verify()` reproduz o parser real do app (`js/web.ts`): um `decodeURIComponent`
no hash inteiro, `split('&')` e `re.split(r'=\s*(.+)')` por campo.

## Boolean de verdade — furar, cortar, fundir (bbcsg.py)

Dá para **subtrair volume**: furo que atravessa, vazamento real, recorte, junção sem costura. É CSG/BSP (port do csg.js) com **UV por canto preservada** — o corte carrega a textura da face original e as paredes novas podem ir para uma ilha própria.

```python
import bbcsg

# BURACO REAL: a gema atravessa a lâmina de verdade (parede interna existe)
m.cube("lamina", [6, 2, 0], [10, 14, 1.2], group=g)
bbkit.sphere(m, "furo", (8, 8, 0.6), 1.25, rings=5, sides=10, group=g)  # cortador
bbcsg.subtract(m, "lamina", "furo", interior_uv="auto")   # o cortador some
# o interior do furo ganhou uma ilha própria: pinte de sombra
c.panel(interior_rect, "#2b2f38")

bbcsg.union(m, ["metade_a", "metade_b"], name="lamina")    # funde sobrepostas (mata a costura)
bbcsg.intersect(m, "peca", "molde")                        # só o volume comum
```

- `subtract(model, alvo, cortador, interior_uv=None|"auto"|[u1,v1,u2,v2], remove_cutter=True)`; cortador pode ser **lista** (vários furos de uma vez).
- `union(model, [nomes], name="...")` — funde peças que se sobrepõem em **uma** Mesh água-tight; `intersect(model, a, b)` — mantém só a interseção.
- Resultado é **Mesh no mesmo grupo e no mesmo pivô** do alvo (rig/animação continuam válidos), com os vértices de volta no espaço local — a peça não sai do lugar, mesmo com grupo rotacionado.
- **Ordem que funciona**: modele → **pinte** → `subtract` → pinte só a ilha nova (`res.csg_interior_uv`) com `m.set_texture_bytes(...)`. Repintar depois por `uv_regions()` NÃO funciona: cada fragmento vira uma bbox própria e vira colcha de retalhos.
- **Parede interna não pega luz**: pinte com `shade(base, 0.55)` + 1 texel de rim. `interior_uv="auto"` aloca uma ilha quadrada só para ela (`m.uv_regions()` da key do alvo, a última alocada).
- Cortador é **ferramenta**: uses o sólido que você quiser (cubo, `bbkit.sphere`, `bevel_box`, `bbform.loft`). O furo tem a forma exata dele — 10+ lados para furo redondo, senão sai facetado.
- Cortador que encosta na face (corte rente/coplanar) funciona, mas o ideal é **atravessar de ponta a ponta** (o cortador deve sobrar 0.2u fora dos dois lados da peça).
- Se o cortador não tocar o alvo → erro (quase sempre é bug de coordenada); `keep_uncovered=True` para ignorar.
- Custo: O(tris × cortador); 300 faces fundidas em ~0.3s. Cuidado com malha gigante (>5k tris) — corte o alvo em partes.

## Amassar sem furar — cova de impacto (`bbform.dent` / `bbcsg.dent`)

Dois jeitos de bater: **amassado suave** (a casca cede, a peça continua fechada) e **cratera dura** (corta volume, tem parede interna). Escolha pela silhueta.

```python
import bbform, bbcsg

# 1) AMASSADO — parede cede, borda levanta, verso continua fechado
m.cube("parede", (0, 0, 0), (16, 12, 1.4), group=g)
bbform.dent(m, "parede", center=(5, 7, 0.0), radius=3.2, depth=1.1, rim=0.25)

# 2) CRATERA — furo real com parede interna (pinte de sombra)
#    use em OUTRA peça: CSG sobre malha já amassada (400+ faces) é caro
m.cube("chapa", (18, 0, 0), (28, 10, 1.2), group=g)
res = bbcsg.dent(m, "chapa", center=(23, 5, 0.0), radius=2.6, depth=1.0,
                 sides=16, rings=8)
# res.csg_interior_uv → ilha da parede da cratera: shade(base, 0.55)
```

- `center` é um ponto **dentro da peça**: o `dent` acha a face mais próxima e a normal sozinho (`normal=` força a direção; o soco sempre entra pra dentro, nunca estufa).
- **Suave** = `bbform.dent`: desloca vértices e, quando a peça nasceu Cube, densifica só a região do impacto (~450 tris numa parede 16×12). Zero furo, zero vértice solto, UV estica dentro da cova (não precisa repintar).
- **Dura** = `bbcsg.dent`: subtrai uma esfera com raio calculado pra boca medir `radius` e o fundo `depth`. Custa mais tri, não tem `rim`, mas a parede interna existe de verdade.
- **Profundidade**: `depth` acima de 0.8×radius avisa (o fundo pode cruzar a parede) — aí é cratera: `bbcsg.dent` ou peça mais espessa.
- **Vários impactos**: o `bbform.dent` faz o primeiro numa peça Cube/limpa com grade; num segundo impacto em malha pronta ele só desloca os vértices existentes (redensificar abriria fenda). Pra ficar bom: `bbform.subdiv(m, "parede", cuts=2)` **antes** e os dois dents depois. Ressalva medida: o `subdiv` costura o que consegue (383 → 39 arestas abertas numa parede já amassada), mas onde o quad denso encosta num triângulo sobra T-junction — invisível no render e sem erro no `bbcheck`. Água-tight de verdade só em malha toda-quad (densifique `loft`/`bevel_box` antes de virar triângulo). Raio que encosta na borda da peça → grade uniforme na peça toda (mais tris, sem fenda).
- Confira no render: amassado bom tem **cova + borda levantada**, e a quina mostra a dobra. Se ler como borrão raso, suba o `depth` (0.45–0.55×radius) e o `rim` (~0.25).

## Cor vs forma: qual render usar

- **Pintura/cor/paleta/contorno/dither → `render_flat`** (unlit, texel cru, NEAREST). É o único preview que mostra o que está na textura.
- **Forma/volume/silhueta → `render`** (lambert: ambient 0.58 + key 0.45 + fill 0.18) e `render_wire`.
- O `render` clareia e mistura tons (uma paleta de 3 cores sai com 54 tons no PNG — medido no `--demo-flat`): use-o para ler volume, nunca para aprovar cor.
- Rode os dois e compare: `render_sheet` ao lado de `render_flat_sheet`.

## Regras de ouro

1. `from < to` em todo cubo; pivô na junta quando rigado.
2. Nunca preto/branco puro — sombra é cor escura saturada da paleta.
3. Alvo 8–20 cores; cada material com 2–3 tons (base/light/dark) + rim.
4. Densidade de texel (~2 px/unidade) igual para todos os elementos.
5. Faces escondidas OMITIDAS (`faces=[...]`) — economia de tris e UV.
6. Sangria de 1px (`bleed`) entre ilhas de UV que se tocam em 3D.
7. Circunferências pequenas: raio ≥2.4 e centro inteiro (`snap=True`).
8. Sempre rodar `bbcheck --style` e LER os previews antes de entregar.
9. Modelo determinístico: seed fixa, mesmas cores → mesmo byte output. Uuids já são determinísticos (`det_uuid`), então rebuilds são byte-idênticos.
10. **Modelo animado**: preserve as animações no rebuild (snapshot + `preserve_animations`) — sem isso elas somem sem erro.
11. **Link do web app**: sempre via `bburl.build_url` (ele garante o `.bbmodel` no `loadname`); URL montada à mão abre "invalid format".
12. **Todo asset tem 3 escalas**: macro, meso e micro (peça ≤20% da maior dimensão em mob, 15% em veículo). Sem micro, o modelo lê como blockout — rode `bbcheck --detail --type <tipo>` e persiga 0 avisos.
13. **Perfil antes de caixa**: se a peça tem eixo, simetria radial ou silhueta 2D (membro, cauda, chifre, sino, escudo, pedra), nasça em `bbform` — cubo é escolha, não default. Árvore de decisão em `references/forms-and-profiles.md`.
14. **Uma ilha por peça curva**: `loft`/`revolve`/`sweep`/`extrude_poly` já vêm em `uv="band"`/`"project"` (tampas em `<nome>:caps`, sem sobrepor o corpo). Não force `uv="planar"` em geometria curva — é isso que estoura a textura e empurra de volta pro cubo.
15. **Pintar ilha curva é `fill_poly`**, não `fill_region`: `fill_region` pinta o retângulo e vaza nas ilhas vizinhas.
16. **Forma se julga em 3/4 e no wireframe**: `render(..., view="hero", perspective=...)` + `render_wire(...)` antes de considerar pronto. Depois rode `bbcheck --topology`.
17. **Pinte por FACE, não por faixa de pixel**: num `uv="band"`, `fill_region` atravessa quads e vira xadrez. Decida a cor pela posição/normal 3D da face (`n[1] < -0.7` = barriga, `y < 2` = meia/pata) e pinte com `fill_poly(f["uv"], cor)`. Receita em `references/forms-and-profiles.md` §9.
18. **4 famílias de cor com valor separado** (pelo, creme, escuro, quase-preto). Um modelo todo de um tom de laranja lê como massinha, mesmo com geometria boa — o problema não é a forma, é a falta de separação de material.
19. **Julgue cor no `render_flat`, forma no `render`**: o render com luz inventa tons (3 cores pintadas → 54 tons no render) e achata seus degraus de valor. Aprovar pintura olhando só o preview com luz é aprovar o filtro, não a textura.
20. **Peça que atravessa outra: use `bbcsg.subtract`** (boolean real). Sobrepôr e "fingir" só quando o furo não aparece na silhueta — e aí confira em `front` **e** `side`. Pinte a parede do furo (`interior_uv`) como sombra.

## Estilos de arte

| Estilo | Guia | Paletas | Assinatura |
|--------|------|---------|------------|
| Cute cartoon | `references/style-cute-cartoon.md` | `palettes_cute.json` | fofo, chapado, contorno 1px, blush |
| Terror / horror | `references/style-horror.md` | `palettes_horror.json` | orgânico, doente, assimétrico, rim invertido |
| Sombrio / dark fantasy | `references/style-dark.md` | `palettes_dark.json` | pesado, desgastado, contraste alto + 1 acento quente |
| Realista | `references/style-realistic.md` | `palettes_realistic.json` | proporção natural, luz direcional pintada, SEM contorno |

- Mecânica compartilhada (normal, calibração do render, ladder, sombra, grão, ordem de pintura, sintoma→correção): `references/painting-core.md`. Os guias de estilo não repetem isso.
- O pipeline (geometria → UV → pintura → `bbcheck` → GLB → preview → link) é idêntico em todos os estilos; muda a silhueta + a pintura.
- Regras transversais valem sempre: preto/branco puro reprovam no `--style`, alvo 8–20 cores, densidade ~2 px/unidade, faces escondidas omitidas.
- **Estilo novo?** Copie a estrutura de um guia existente (silhueta → paleta → superfície → detalhes → QC), defina a **ladder com `L` medido** e crie `templates/palettes_<estilo>.json` — o resto do toolkit não muda.

## Referências

- `references/bbmodel-spec.md` — fatos canônicos do formato (vértices, winding, UV, rotação, outliner, GLB, URL).
- `references/detail-and-manipulation.md` — **comece por aqui se o modelo está "ok mas genérico"**: 3 escalas, bevel, detalhe por face, simetria, pós-edição, QC de fidelidade.
- `references/forms-and-profiles.md` — **comece por aqui se o modelo está "só quadrado"**: árvore de decisão de forma, `loft`/`revolve`/`extrude_poly`/`rock`/`deform`/`subdiv`, UV de ilha única e anti-padrões.
- `references/pitfalls.md` — catálogo de armadilhas (com sintoma → causa → correção).
- `references/painting-core.md` — **mecânica de pintura comum aos 4 estilos**: normal da face frontal, calibração do render, anatomia da ladder (`L`, ΔL), orçamento de sombra e de grão, ordem de pintura, tabela sintoma→correção.
- `references/style-cute-cartoon.md` — direção de arte cute: proporções, paleta, luz, leitura em 64px.
- `references/style-horror.md` — direção de arte terror/horror: sujeira, assimetria, umidade.
- `references/style-dark.md` — direção de arte sombria/dark fantasy: peso, desgaste, acento quente.
- `references/style-realistic.md` — direção de arte realista: proporção, luz direcional, zero contorno.
- `references/blockbench-workflow.md` — testar/editar no Blockbench, exportar para engines, limites do web app.
