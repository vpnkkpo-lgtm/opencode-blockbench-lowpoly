# Guia de estilo — sombrio / dark fantasy (grimdark)

**Premissa:** solene, pesado, corroído. Não é terror (orgânico, doente, assimétrico) e não
é realista (meio-tons, AO suave). O grimdark é **contraste duro em massa pesada**: quase
tudo escuro, com um punhado de luz cortante e **1 acento quente** que impede a peça de
virar borrão cinza.

Leia `references/painting-core.md`. Aqui está só o que é do estilo.

**Teste de identidade:** a 64px, a silhueta parece **pesada e antiga**? Se parece um
cavaleiro de plástico novo, faltou desgaste; se parece uma mancha preta, faltou acento.

---

## 1. Silhueta — massa antes de detalhe

| regra | número |
|---|---|
| proporção | **4–6 cabeças** (heroica-monstruosa; nunca chibi, nunca 7,5 naturalista) |
| ombros | **1,4–1,8×** a largura da cintura |
| camadas | **2–3 massas** (ombreira sobre braço, cinto sobre manto, capa atrás) |
| postura | estática, frontal, peso distribuído — nada de contraposto |
| base | botas/tabardo **largos**: a peça precisa "sentar" no chão |

O peso vem de **largura na base e nos ombros** e de **2–3 massas grandes**, não de detalhe.
Se você consegue contar mais de 3 volumes principais a 64px, está detalhado demais.

Cantos: vivos, planos, `bevel` mínimo (0.05–0.15). Superfície polida lê como fantasy "heroico";
aqui a superfície é **batida**.

---

## 2. Paleta — escura, dessaturada, com 1 acento quente

| material | 0 | 1 | 2 | 3 | 4 |
|---|---|---|---|---|---|
| **aço** | `#43464a` 6 | `#5d6268` 12 | `#777c84` 20 | `#8f959f` 30 | `#a7aeb9` 42 |
| **manto** | `#4c4157` 6 | `#6a5b7a` 12 | `#87749b` 20 | `#a38cba` 30 | `#bea3d9` 42 |
| **couro** | `#514338` 6 | `#715d4f` 12 | `#907765` 20 | `#ad8f79` 30 | `#caa78d` 42 |

Saturação **10–30%** (a mais baixa dos quatro): o grimdark é dessaturado por definição, e é
exatamente por isso que ele **não sobrevive sem o acento quente**. Sem saturação nenhuma, o
resultado não é "sombrio" — é sujeira cinza ilegível.

**A regra que define o estilo — o vão de meios-tons:** use os degraus **0–1** e **3–4**,
e **pule o 2** na maior parte da peça. É isso que produz o "contraste alto" característico:
a transição vai direto do escuro para o claro, sem passagem confortável.

Acentos (escolha **1 por peça**; dois é carnaval):

| acento | hex | L | uso |
|---|---|---|---|
| brasa | `#d87a2a` | 55 | fogo, forja, olho, runa quente |
| runa fria | `#4ec8a0` | 52 | magia, pedra encantada |
| sangue seco | `#8a3a2e` | 24 | tecido, ferida antiga — o mais discreto |

O acento é **1–3 texels por ponto de interesse**, não uma área. Ele existe para o olho ter
onde pousar; se virar mancha, o modelo fica "fantasia colorida".

Extremos seguros: `#14161c` (escuro) e `#e8e4dc` (claro). Nunca `#000000`.

---

## 3. Valor — contraste alto com poucos degraus

| zona | L |
|---|---|
| massa principal | 6–20% |
| luz cortante (topo de placa, aresta) | 30–42% |
| acento | 52–58% |
| cavidade / interior de elmo | 3–6% (nunca preto) |

O erro clássico: **dessaturar tudo por igual**. Sem o acento e sem as arestas claras, o
asset vira uma silhueta cinza ilegível — e o usuário descreve como "sujo", não "sombrio".

Segundo erro: espalhar meios-tons. Se a peça tem 5 valores distribuídos uniformemente,
ela lê como **pedra**; o grimdark lê como **metal**.

---

## 4. Superfície — desgaste que se lê a 64px

| efeito | receita |
|---|---|
| metal | separação **dura** por face: topo degrau 3–4, lateral 1–2, base 0. Uma transição de 1 px no máximo |
| aresta raspada | 2–3 px do degrau 4 na quina superior exposta (só nas expostas) |
| corrosão | `dither(reg, c0, c1, density=0.4)` + `spot(reg, cx, cy, 2.5, color="#8a5a3a")` nas juntas |
| sujeira de chão | 1–2 px de `dither` degrau 0 na base do manto, solas, saia de armadura |
| dobra de tecido | `vstripes` 2 degraus vizinhos (1 e 2) + `ao` na barra |
| rebite | 1 px degrau 3 + 1 px degrau 0 abaixo |
| camada de placa | 1 px degrau 0 entre placas + 1 px degrau 4 no topo de cada |

`panel` funciona aqui — mas **quebre** a linha com `set` avulso (falha de 1 px). Panel
perfeito lê como armadura nova e sai do estilo.

Grão: **3–6%**, 1 degrau. Mais que isso vira umidade (horror).

---

## 5. Cara / expressão

- **Elmo fechado é o padrão**: mais sombrio, menos trabalho, mais imponente.
- Se houver rosto: pele pálida dessaturada (degrau 1–2 do couro clareado), olhos de 1 px
  no acento frio, **sem boca** ou uma linha reta de 1 px.
- Cicatriz: `line_v` de 2–3 px no degrau 0 com falha no meio.
- Nunca blush, nunca faísca no olho (faísca é cute).

---

## 6. O que reprova na hora (dark)

| sintoma | causa | correção |
|---|---|---|
| "borrão cinza" | tudo no mesmo degrau, sem acento | 1 acento + aresta degrau 4 |
| "cavaleiro de plástico novo" | panel perfeito, zero desgaste | quebrar panel, 1–2 px de sujeira na base |
| "parece pedra" | meios-tons distribuídos | pular o degrau 2, separação dura por face |
| "fantasia colorida" | 2+ acentos saturados | 1 acento por peça |
| "sem peso" | ombros ≈ cintura, base estreita | ombro 1,4–1,8× cintura, base larga |
| "borrão preto" a 64px | L máximo < 30% | subir arestas para 30–42% |

---

## 7. QC do estilo

1. `preview_64`: a silhueta pesa? (ombro largo + base larga + 2–3 massas)
2. Existe **1** acento visível e ele está em 1–3 pontos, não em área?
3. Topo e base da mesma peça têm **≥ 2 degraus** de diferença (idealmente 3–4).
4. Nenhum preto puro; extremos `#14161c` / `#e8e4dc`.
5. `bbcheck --style --detail --topology` → 0E; paleta ≤ 20.

## 8. Não faça

- Dessaturar tudo por igual: sem acento, o modelo é sujeira ilegível.
- Contorno cute uniforme — aqui o outline é "fumaça", escuro mas não preto, e pode falhar.
- Detalhe fino em área escura: a 64px não sobrevive. Massa e contraste, só.
- Gradiente em metal: metal grimdark é **banda dura**, não reflexo suave.
