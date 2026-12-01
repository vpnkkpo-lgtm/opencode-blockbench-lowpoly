# Formas por perfil — a liberdade além do cubo

`bbkit` deixa a caixa bonita (bevel, detalhe). **`bbform` deixa de fazer caixa.** A
diferença não é "mais polígonos": é o jeito de pensar. Em vez de "onde começa e onde
termina o bloco", você descreve **o caminho e a seção que viaja por ele**.

| Você pensa... | `bbkit` (bloco) | `bbform` (perfil) |
|---|---|---|
| um braço | cubo esticado | `loft` de 3 seções que afinam |
| uma cauda | 4 cubos em escada | `loft` com twist e taper |
| um sino, pote, capacete | cilindro + tampa | `revolve` de um perfil de 5 pontos |
| uma engrenagem, escudo | impossível (face convexa) | `extrude_poly` (aceita côncavo) |
| uma pedra, cristal | cubo com bevel | `rock` (icosaedro + jitter) |
| uma corda, raiz, veia | segmentos de cubo | `sweep` (tubo por caminho) |

## 0. Árvore de decisão (escolha a forma ANTES de escrever coordenada)

```
a peça tem eixo/comprimento que varia de espessura?      -> loft
   ...e o caminho faz curva/volta?                        -> loft (seções no caminho)
   ...e é um tubo simples?                                -> sweep (path + radius)
a peça é simétrica em torno de um eixo (gira)?            -> revolve
a peça é uma chapa/placa com recorte (silhueta 2D)?       -> extrude_poly
a peça é uma massa irregular sem eixo (pedra, nuvem)?     -> rock
a peça já existe e precisa curvar/torcer/afinar?          -> deform
a peça existe e está dura/facetada?                       -> subdiv(smooth=)
nada disso: massa retangular                              -> cube / bevel_box / taper_box
```

## 1. `loft` — a forma que mais rende

```python
from bbform import loft
loft(m, "cauda", [
    ((8, 6.0, 11.4), 3.0, 3.0),          # (centro, largura, altura)
    ((8, 7.4, 13.4), 2.8, 3.6),          # engrossa
    ((8, 9.8, 14.6), 1.8, 2.6, 15),      # + twist de 15°
    ((8, 12.2, 14.0), 0.6, 1.2, 30),     # afina e gira mais
], sides=6, group=g)
```

- A seção é **sempre perpendicular ao caminho** (tangente por diferença central):
  uma cauda que sobe e volta não fica torcida.
- `sides`: 4 = estilizado/cruciforme · 6 = membro/rabo · 8 = corpo · 12 = liso.
  Cada lado extra é uma aresta na silhueta — 8 já lê redondo em low poly.
- `largura`/`altura` são **diâmetros** (mesma convenção de `from`/`to` do cubo).
- `cap=True` fecha as pontas. Deixe `False` quando a peça entra dentro de outra.
- Twist acumula por seção: use 10–20° por seção para "vida", 40–60° só em detalhe.

**Receita de membro:** quadril → joelho → tornozelo → pata, 3–5 seções, largura caindo
~10% por seção. **Receita de asa/capa:** 2 seções finas (a chapa vem do `extrude_poly`).

## 2. `revolve` — objeto que gira

```python
revolve(m, "sino", [(0, 0), (2.5, 0), (2.8, 2), (1.4, 6), (0, 7.5)],
        sides=10, center=(2, 0, 2), axis=1)
```

- Perfil = `(raio, altura)`. **Raio 0 = polo** (vira um vértice) — é como se fecha
  topo e base sem tampa estranha.
- Perfil que sobe e desce de raio cria peça oca/aba: pote, chapéu, troféu, roda.
- `axis=0|1|2` gira em X/Y/Z; `center` desloca.
- `arc=180` gera meia-lua/concha aberta (útil para elmo, telha, concha).
- Ordem do perfil importa: a normal sai de `(dh, -dr)`, então sempre percorra o
  perfil no mesmo sentido (de baixo para cima, por fora).

## 3. `extrude_poly` — silhueta 2D, inclusive côncava

```python
extrude_poly(m, "engrenagem",
             [(0,0),(4,1),(5,0),(6.5,1.5),(8,1),(8,8),(0,8),   # dentes/recortes
              (2,6),(0,6)],                                   # furo de aperto
             depth=1.5, axis=2, base=0.0, group=g)
```

- `pts` são `(a, b)` no plano perpendicular ao `axis` — `axis=2` → `(x, y)`.
- As tampas passam por **ear clipping**, então reentrância funciona (o `_poly`
  histórico só ordena polígono convexo e destruía a forma).
- Serva para: escudo, asa de morcego, folha, chave, engrenagem, insígnia, capa
  recortada, armadura. Espelhe com `bbkit.mirror_group`.
- `depth` fino (< 1u) vira chapa: use `sink` de 0.02–0.05 dentro da peça de apoio.

## 4. `sweep` — tubo por caminho

```python
sweep(m, "corda", [(0,0,0), (1,4,0), (3,8,1)], radius=[0.8, 0.6, 0.45], sides=6)
```

É `loft` com seção circular: `radius` pode ser número (fixo) ou lista (um por ponto).
Para corda/tentáculo com ponta: raio caindo ~20% por ponto.

## 5. `rock` — massa irregular determinística

```python
rock(m, "pedra", (12, 1.5, 12), size=1.6, detail=1, seed=7, jitter=0.28,
     squash=(1.0, 0.65, 1.0))
```

| `detail` | tris | uso |
|---|---|---|
| 0 | 20 | pedregulho, detrito |
| 1 | 80 | pedra de cenário, punho de arma |
| 2 | 320 | rocha grande, meteorito |

`jitter` 0 = esfera facetada; 0.3 = pedra; 0.6 = cascalho. `squash` estica por eixo:
`(0.5, 1.6, 0.5)` = cristal, `(1, 0.4, 1)` = laje.

## 6. `deform` — pós-edição orgânica

```python
deform(m, "chifre", bend=(35, 0), twist=25, taper=(0.35, 0.35), axis=1)
```

- `bend=(graus_U, graus_V)` curva de verdade (arco, não rotação).
- `taper` afina a ponta; `twist` gira a ponta em relação à base.
- Ordem aplicada: taper → twist → bend.
- **Só Mesh.** Cubo não entorta: use `loft`, ou `bevel_box` (que já é Mesh) antes.

## 7. `subdiv` — arredondar sem virar high poly

```python
subdiv(m, "corpo", cuts=1, smooth=0.18)     # 1 quad -> 4, Laplaciano leve
```

- `cuts=1` (×4 faces) é o ponto doce; `cuts=2` (×9) só em herói.
- `smooth` 0 = só densifica. 0.15–0.3 = tira o "facetado duro". 0.6+ = massa mole.
- `rounds` 2–3 suaviza mais. Suavizar demais **encolhe** a peça (Laplaciano
  contrai) — compense alargando a seção no `loft`, ou use `smooth` baixo.
- Depois de suavizar, quad torto é aberto em triângulo automaticamente (senão o
  `bbcheck` avisa de face não-planar).

## 8. UV: uma ilha por peça (por que isso importa)

`Model.mesh(uv=...)` agora tem modos de **ilha única**:

| modo | o que faz | quando |
|---|---|---|
| `"planar"` | 1 ilha por face (padrão histórico) | peça chata, cubo-like |
| `"cylindrical"` | uma banda: u dá a volta, v sobe | tubo, membro, tronco, pote |
| `"strip"` | alias de `"cylindrical"` | listras que dão a volta |
| `"spherical"` | uma ilha esférica | cabeça, domo, fruta, pedra |
| `"project"` | uma ilha projetada no eixo | engrenagem, escudo, chapa |
| `[u1,v1,u2,v2]` | tudo dentro desse retângulo | atlas manual / reusar região |
| `uv=None` | cor sólida do canto | peça que será pintada por cima |

Por que: com `"planar"` um corpo de 8 lados × 4 seções gasta **32 ilhas** e estoura a
textura; com `"cylindrical"` gasta **1** (`m.alloc.rects` mostra `{'corpo:band': ...}`).
Peça com tampa (`cap=True`) gasta 2: `<nome>:band` (corpo) + `<nome>:caps` (uma fatia por tampa), para o círculo da tampa não cair em cima do corpo.
`loft`/`revolve` já nascem em banda (`uv="band"`), `extrude_poly` em projeção.

**Pintar banda:** `m.uv_regions()` devolve a fatia de cada face; para pintar faixas
que atravessam o corpo, use a união das fatias (o retângulo da banda) e `rect()`.
Para pintar **só dentro da ilha** de uma face (curva, côncava), use
`m.uv_polys()` + `Canvas.fill_poly` / `outline_poly` / `panel_poly`.

## 9. QC específico de forma

```bash
python3 scripts/bbcheck.py modelo.bbmodel --style --detail --type mob --topology
```

- `--topology` (novo, opt-in): vértice solto, vértice coincidente (não soldado),
  aresta de borda, aresta não-manifold, n-gon grande. Só avisa/informa.
- Renderize **perspectiva** (forma) e **wireframe** (topologia):

```python
bbrender.render(m, "hero.png", view="hero", size=384, perspective=42)
bbrender.render_wire(m, "wire.png", view="iso", size=384)
```

- Regra de leitura: se a peça continua parecendo um tubo/caixa no wireframe, está
  bom; se as arestas atravessam (jitter, twist mal calibrado), refaça as seções.

## 10. Anti-padrões de perfil

| Erro | Correção |
|---|---|
| 12 seções no loft "pra ficar liso" | 3–5 seções + `subdiv(smooth=0.2)` gasta menos e lê melhor |
| seções com largura e altura iguais e `sides=12` | vira tubo de cano; use 8 e quebre a simetria com `taper`/`twist` |
| `deform` num cubo | não dobra: nasça a peça em `loft` ou converta com `bevel_box` |
| `extrude_poly` com `depth` grande | chapa é `depth` ≤ 1u; volume é `loft`/`revolve` |
| `rock` com `jitter` 0.9 | vira ruído ilegível em 64px; máx. ~0.5 |
| subdiv + smooth alto em tudo | encolhe e "amolece" o asset inteiro; suavize só a massa macro |
| pintar banda com `fill_region` por face | vaza entre ilhas; use a união da banda ou `fill_poly` |

## 9. Pintura de banda: cor por FACE, não por faixa de pixel

Faixa de pixel (`fill_region` num pedaço da banda) atravessa o meio dos quads: em
low poly ela vira **xadrez** e some no mipmap. O caminho certo é decidir a cor por
**face**, olhando a posição/normal 3D — a leitura do material passa a vir da
geometria, não de um gradiente pintado.

```python
for el in m.elements:
    if not isinstance(el, bbmodel.Mesh):
        continue
    for f in el.faces:
        pts = [el.vertices[k] for k in f["vertices"]]
        cen = [sum(p[i] for p in pts) / len(pts) for i in range(3)]
        n = _newell(pts)                     # normal da face
        if n[1] < -0.72:                     # face virada pra baixo = barriga
            c.fill_poly(f["uv"], CREAM)
        elif el.name.startswith("perna") and cen[1] < 2.1:
            c.fill_poly(f["uv"], DARK)       # meia escura na pata
```

Regras que funcionam (exemplo `criatura_loft`):
- `n[1] < -0.72` → barriga/queixo creme · `n[1] > 0.55` → dorso mais claro.
- `n[2] < -0.85` + faixa de y → peitoral (bib) creme, sem elemento extra.
- ponta de cauda: `cen[1] > 11.5` → creme (só as últimas seções).
- material secundário (meia, pata) → por y, não por v da UV.

Cada peça continua com UMA ilha; você só pinta as faces dela com cores diferentes.
