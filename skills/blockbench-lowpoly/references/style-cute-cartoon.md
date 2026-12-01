# Guia de estilo — cute cartoon low poly

**Premissa:** leitura instantânea a 64px, superficial chapada e "feito à mão". O cute
não é o realista com cores vivas: é o **oposto estrutural** — contorno presente, valor
comprimido no claro, zero grão, simetria no eixo e exagero na proporção.

Leia `references/painting-core.md`. Aqui está só o que é do estilo.

**Teste de identidade:** a 64px, **sem cor**, alguém aponta o bicho e diz o que é em 1s?
Se precisa de 2s, o problema está na silhueta, não na pintura.

---

## 1. Silhueta — 3 regras duras

1. **Uma forma dominante** (chapéu, cabeçote, pança). Ela é ≥ 40% da altura.
2. **No máximo 2 apêndices** cruzando o contorno (orelha, asa, rabo, chapéu). Três viram
   confusão a 32px.
3. **Simetria no eixo corpo/cabeça; assimetria só no acessório.** Cute simétrico não é
   preguiça — é o que faz ler como "brinquedo". Quebre a simetria em 1 acessório só.

Cantos: cubos com `bevel` 0.15–0.3 **ou** `loft` de 6–8 lados. Nunca cubo cru com quina
viva — quina viva é dark fantasy, não cute.

---

## 2. Proporção (a matemática do fofo)

| medida | faixa | por quê |
|---|---|---|
| cabeça / altura total | **35–50%** | acima de 50% vira chibi involuntário |
| pernas / altura | 10–20% | "stubbies"; muitas vezes só pés |
| braços | 2–3u, colados ao corpo | braço longo = adulto |
| olhos (centro) | y_frac **0.28–0.45** da face | testa grande = infância |
| distância entre olhos | 3–5 px (density 2) | menos = ciclope; mais = peixe |
| largura do corpo | ≥ 1,3× a cabeça em mobs redondos | volume fofo |

---

## 3. Paleta — viva, mas com ladder que sobe de verdade

ΔL alvo **10–14%** por degrau (o dobro do realista). Faixa coberta: **L 16 → 72%**.
Cute é claro: se o topo da ladder não passa de L 50%, o asset sai "encardido".

| material | 0 | 1 | 2 | 3 | 4 |
|---|---|---|---|---|---|
| **vermelho** | `#cb3942` 16 | `#f74f59` 26 | `#ff616a` 31 | `#ff7a82` 37 | `#ff999f` 47 |
| **creme** | `#8f775f` 20 | `#b09578` 32 | `#ccae8f` 45 | `#e2c3a3` 58 | `#f7d7b7` 72 |
| **verde** | `#517a3d` 16 | `#689851` 26 | `#7eb265` 37 | `#94c87c` 49 | `#acdc95` 62 |

**Saturação: 40–72% na cor dominante**, caindo conforme o valor sobe. Cute é o estilo mais
saturado dos quatro — abaixo de 40% ele começa a parecer \"lavado\", e é aí que o usuário diz
que ficou sem graça.

**Armadilha de gamut:** com saturação alta E valor alto, os canais estouram em 255 e os
degraus claros param de clarear (o vermelho acima trava: +10, +5, +6, +10). Corrija
**baixando a saturação conforme sobe** o valor: 72% no degrau 0 → 40% no degrau 4.

**Contorno:** obrigatório, **1 texel constante**, e é a versão **escura e saturada** da
própria base — nunca preto. Vermelho `#cb3942` → contorno `#8e2530`. Preto puro reprova
no lint e mata o clima.

Regra de acento: **1 cor-assinatura viva** (blush rosa, detalhe amarelo) em **1–2 lugares**.
Cute com 3 acentos vira carnaval.

---

## 4. Superfície — chapada de propósito

- **Grão: 0%.** Nenhum ruído por texel. Aqui grão é erro, não material.
- Toda face grande recebe `panel(region, base, light, dark)`: 1 linha `light` no topo,
  1 linha `dark` na base. Isso é o volume inteiro do estilo — não invente mais.
- `ao(region, cor, edges="bl")`: 1 px no canto inferior/interno onde a peça encosta.
- `outline_region`: contorno 1px nas faces "de frente" (rosto, chapéu).
- **Proibido gradiente.** Cute é chapado por definição; degradê lê como render sujo.

Ordem: `fill_region` base → `panel` → `outline_region` → detalhe → `bleed(1)`.

---

## 5. Rosto (fórmula; face norte da cabeça, density 2)

Assinaturas exatas (verificadas em `bbtex.py`); `reg` = região UV da face, o mesmo objeto
que `fill_region`/`panel` recebem:

| traço | chamada | parâmetro |
|---|---|---|
| olhos | `eyes(reg, eye, spark, size=2, gap=4, y_frac=0.30)` | 2px escuro + faísca 1px (padrão `y_frac=0.45` é alto demais) |
| blush | `blush(reg, cor, y_frac=0.62, inset=1, width=2)` | 2×1px rosa |
| boca | `mouth_smile(reg, cor, y_frac=0.72, width=4)` | "U" de 4px |
| surpresa | `mouth_o(reg, cor, y_frac=0.72)` | anel de 1px |

- Rosto ocupa ~60% da largura da face, centrado entre y 0.25–0.75.
- Olho **abaixo** do meio: olho no meio ou acima = personagem adulto/sério.
- Sem sobrancelha = mais fofo. Sempre.
- A faísca do olho é 1 px no canto **superior** — é o que dá vida; sem ela o olho é morto.

---

## 6. Padrões e pintas

| efeito | receita | cuidado |
|---|---|---|
| pinta redonda | `spot(reg, cx, cy, 2.4, snap=True)` = 5px | `cx, cy` em fração 0..1 da região |
| pinta grande | `spot(reg, cx, cy, 3.5)` = 7px | máximo 1 por peça |
| listra | `hstripes(reg, [c2, c3])` / `vstripes(reg, [c2, c3])` | 2 degraus da MESMA ladder; 2 cores = circo |
| pontilhado | `dither(reg, c1, c2, density=0.5)` | acima de 50% vira chuvisco |
| sardas | `spots(reg, cor, [(u, v), ...])` com 4–6 coords | 1 texel de margem do contorno |

3–5 pintas, 2 tamanhos, posições assimétricas **com margem**. Pinta encostada no contorno
some a 32px e suja a silhueta.

---

## 7. Densidade de texel

- **2 px/unidade** consistente. Face 6×3u → 24×6 px. Densidade variável denuncia a mão.
- Textura em potência de 2 (64/128/256), dimensionada à área real das faces + gap.
- `bbcheck --style` acusa variação > 1.6× — respeite, não contorne.

---

## 8. O que reprova na hora (cute)

| sintoma | causa | correção |
|---|---|---|
| "parece adulto" | olho no meio/alto, cabeça < 35% | y_frac 0.28–0.45, cabeça 40% |
| "sem graça" | zero acento, tudo no mesmo degrau | 1 acento em 1–2 lugares |
| "sujo" | grão ou dither denso | grão 0%, dither ≤ 50% |
| "contorno tremido" | outline de espessura variável | 1 texel constante |
| "não sei o que é" a 32px | 3+ apêndices na silhueta | cortar para 2 |
| "morto" | olho sem faísca, boca simétrica perfeita | faísca 1px + leve assimetria na boca |

---

## 9. QC do estilo

1. `preview_64` **e** `preview_32` lidos: identifica sem cor?
2. Olhos a 0.28–0.45, faísca presente, boca em "U" (não bigode).
3. Contorno 1 texel constante, cor = base escura saturada (nunca preto).
4. Nenhuma face com 1 cor chapada sem `panel`.
5. `bbcheck --style --detail` → 0E; paleta ≤ 20.

## 10. Não faça

- Preto `#000000` ou branco `#ffffff` (reprova no lint e achata a leitura).
- Gradiente, airbrush, sombra difusa.
- Contorno grosso ou irregular (o erro mais visível do estilo).
- Chibi involuntário: cabeça > 50% só se for a piada do asset.
