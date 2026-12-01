# Guia de estilo — realista / naturalista low poly

**Premissa:** neste toolkit o realismo **não vem de detalhe**, vem de **valor** — ladder
larga, luz direcional única, oclusão pintada e irregularidade. Low poly realista é um
objeto *proporcionado* com *sombra honesta*; não é um objeto com muita textura.

Leia `references/painting-core.md` antes deste arquivo. Aqui está só o que é do estilo.

**O que realismo NÃO é:** "dessaturar tudo e pintar 3 tons". Essa frase é o que
produziu um tijolo marrom-preto com cara de brinquedo. Dessaturar sem ladder larga
resulta em *barro*; 3 tons sem orçamento de sombra resultam em *sujeira*.

---

## 1. Os 6 sinais de "brinquedo de plástico" (diagnóstico rápido)

| sinal no preview | causa medida | correção |
|---|---|---|
| material chapado, sem meio-tom | ladder comprimida: ΔL entre degraus < 5% | ΔL 6–9%, faixa L 5→33% |
| tudo escuro e lamacento | sombras acumuladas > 2 degraus | `painting-core.md §4` |
| grade clara tipo rejunte de azulejo | argamassa 1 degrau **acima** do tijolo | argamassa 1 degrau **abaixo** |
| buraco com contorno grosso | cavidade quase-preta (`#150e18`) | degrau 0 do material (L 5–8%) |
| superfície encardida a 64px | grão > 5% dos texels | 2–3%, 1 degrau |
| tudo idêntico, sem vida | grade perfeita, zero variação por elemento | fiadas e larguras irregulares + variação por tijolo |

---

## 2. Proporção natural (o que mais denuncia amadorismo)

| tipo | medida de referência |
|---|---|
| humano | 7–7,5 cabeças; ombro ≈ 2 cabeças; braço até meio da coxa |
| personagem estilizado "natural" | 5–6 cabeças (não 3; 3 é cute) |
| mesa / cadeira | assento a 0,45u se a mesa é 1,0u de altura |
| tijolo | 2,8 × 1,5 × 0,9 (proporção ~1:0,5:0,3) — nunca cúbico |
| porta em parede | 2,2u de altura para 16u de parede |
| moeda / prop de mão | ~0,15u de espessura |

Regra prática: escolha **uma unidade** e escale tudo nela. Um asset realista com
duas unidades mentais (parede em "u", tijolo em "cm") sempre sai errado em algum lugar.

---

## 3. Ladder de referência — com `L` medido, não escolhido no olho

Cinco degraus do mesmo matiz. Os valores abaixo foram calculados (ver `painting-core.md §3`
para o método). `L` em %.

| material | 0 (escuro) | 1 | 2 (típico) | 3 | 4 (luz) |
|---|---|---|---|---|---|
| **tijolo** | `#63362d` 5 | `#884a3d` 10 | `#a85c4c` 17 | `#c86e5a` 24 | `#e77f68` 33 |
| **pedra** | `#404247` 5 | `#585b62` 10 | `#6e717a` 17 | `#828691` 24 | `#979ca8` 33 |
| **ferro** | `#404345` 6 | `#595c5e` 11 | `#6e7175` 17 | `#83878b` 24 | `#979ca1` 33 |
| **couro** | `#523f2f` 6 | `#705641` 10 | `#8b6b50` 17 | `#a57f60` 24 | `#bf936f` 33 |
| **madeira** | `#553e2c` 6 | `#74553c` 11 | `#90694b` 17 | `#ab7d59` 24 | `#c69067` 33 |
| **musgo** | `#3d4530` 5 | `#545f43` 10 | `#687652` 17 | `#7c8c62` 24 | `#90a272` 33 |

Duas regras de uso:

1. **O degrau típico é o 2 (L≈17%).** Se você pinta a maioria dos elementos no 3–4, a
   cena fica pastel. O 3–4 existe para face iluminada e topo, não para a superfície toda.
2. **Cena escura desloca a janela, não a ladder.** Parede à sombra usa degraus 0–2 da
   mesma ladder; não crie uma ladder nova mais escura (isso destrói a coerência).

Saturação: **30–55% nos materiais dominantes** (tijolo, madeira, couro); pedra e ferro ficam em
**6–12%** por natureza — cinza não é falta de cor, é o material. Acima de 65% em área grande,
a cor "vibra" na borda e o estilo morre. O único lugar legítimo para saturação alta é um
**emissor** (energia, fogo, magia) — e mesmo ele deve ter um degrau dessaturado no corpo.

---

## 4. Luz pintada — o coração do estilo

Uma direção só para o modelo inteiro. Padrão: **cima + esquerda + frente**
(é a mesma de `bbrender`, então pintura e render concordam).

| orientação da face | degrau | observação |
|---|---|---|
| topo (`N[1] > 0.5`) | 3–4 | a face mais clara do objeto |
| frente (`N[2] < -0.55`) | 2–3 | a que o usuário vê |
| lateral iluminada (`N[0] > 0.4`) | 2–3 | |
| lateral oposta (`N[0] < -0.4`) | 1–2 | |
| base / costas | 0–1 | a mais escura |

**Faces opostas NUNCA com o mesmo degrau.** É a única coisa que faz o olho ler volume
em low poly — mais importante que qualquer detalhe.

Proibido: gradiente suave. Low poly realista tem **degrau** (2–3 tons por material),
nunca transição contínua. Gradiente aqui lê como render sujo, não como luz.

---

## 5. Oclusão (AO) — o que separa realista de cartoon

Quatro fontes, todas pintadas, nenhuma vem do render:

| fonte | onde | raio típico | quanto |
|---|---|---|---|
| contato com o chão | base do objeto | 1,5–2,5u | 1–2 degraus |
| contato entre peças | onde uma peça encosta em outra | 0,3–0,6u | 1 degrau |
| interior de cavidade | fundo de buraco / recesso | toda a cavidade | 2 degraus, nunca preto |
| topo de junta | sob cada saliência | 1 texel | 1 degrau |

**A cavidade não é preta.** Preto/quase-preto no fundo de um buraco lê como **contorno
grosso** — o estilo proíbe contorno. Use o degrau 0 do próprio material (`L 5–8%`).

AO é **booleano de 1 degrau**, nunca multiplicador: `lvl -= 1 if ao > 0.58 else 0`.

---

## 6. Superfície por material (receitas que funcionam)

### 6.1 Alvenaria — a mais difícil, e a que mais denuncia
Grade perfeita é o maior sinal de "asset de tutorial". Obrigatório:

```python
# 1. fiadas de altura VRIÁVEL (não uma constante)
ROW_H[i] = BRICK_H * (0.90 + 0.20 * hash(i))
# 2. largura de tijolo varia por fiada
bw = BRICK_W * (0.88 + 0.24 * hash(row))
# 3. offset alternado, mas com fração irregular (não sempre 0.5)
off = 0.5 * bw if row % 2 else 0.22 * bw
```

- **Junta recessada:** fundo da junta 1 degrau abaixo do corpo da junta; a junta inteira
  **1 degrau abaixo do tijolo** em valor (rejunte real é vazio, não cal).
- **Sombra de assentamento:** só a borda **inferior** do tijolo (`yy < m + 0.26`), 1 degrau.
- **Canto lascado:** ~8% dos tijolos perdem o canto inferior (retorna cor de junta). Quebra
  a uniformidade sem virar ruído.
- **Variação por tijolo:** 60% no degrau 2, 20% no 1, 15% no 3, 5% no 0. Distribuição
  enviesada para o meio — não uniforme.
- **Veios/rachaduras pintados** atravessam tijolo **e** junta. Se o teste da rachadura
  vier depois do teste de junta, a linha quebra em tracinhos e ninguém sabe por quê.

### 6.2 Pedra
`dither` 20–30% entre degrau 1 e 2 + 1–2 rachaduras de 1 texel no degrau 0.
Quina superior com 1 texel do degrau 3.

### 6.3 Metal
Separação **dura** por face: topo 3, lateral 2, base 0. Um risco curto de 2–3 texels no
degrau 4 nas arestas expostas. Sem gradiente, sem `panel` suave.

### 6.4 Couro / tecido
Base no degrau 2, dobras como linhas de 1 texel no degrau 1, AO de 1–2 texels na barra.
Nunca `hstripes` regular: dobra irregular, senão lê como listra de circo.

### 6.5 Madeira
`hstripes(reg, [c2, c3])` irregulares com 2 degraus vizinhos + 1–2 nós = `dots(reg, c0, step=3, offset=(1, 1))`.
Veio **ao longo** da peça, nunca atravessado.

### 6.6 Vegetação
2 degraus da ladder de musgo, com transição por `dither` 30%. Nunca verde saturado.

---

## 7. Densidade de detalhe — o silêncio é o que vende

- Detalhe (rachadura, junta, veio) ocupa **≤ 10–15%** da área. Acima disso vira ruído a 64px.
- **Grão: 2–3% dos texels, 1 degrau.** É o mais baixo dos estilos (só perde para cute, que é 0%)
  e é de propósito: grão em low poly realista vende aspereza, mas a 10% vira sal-e-pimenta.
  Se você precisa de mais aspereza que isso, o problema é a ladder, não o grão.
- Concentre em **2 zonas** (o herói e uma junta de carga) e deixe **1–2 áreas em silêncio**.
- Detalhe uniformemente distribuído não é riqueza — é textura de papel de parede.
- Nada menor que **1 texel** existe. Se o detalhe tem 0,2u e a densidade é 2 px/u, ele
  não tem pixel: aumente a peça ou remova o detalhe.

---

## 8. Câmera e calibração (erro que não aparece em validador)

- A face que aparece tem normal **−Z** (`N[2] < -0.55`). Teste antes de escrever os ramos.
- `bbrender` multiplica a textura por lambert próprio (frente ≈ ×0.81). **Calibre valor no
  `preview_hero`**, nunca no atlas.
- `preview` em perspectiva com distância próxima da diagonal do modelo **distorce** a peça
  (lente grande-angular). Use `perspective=None` (ortográfica) ou ≥ 5× a diagonal.

---

## 9. O que reprova na hora

| sintoma | causa | correção |
|---|---|---|
| "parece de plástico" | ladder sem meio-tom / faces opostas iguais | ΔL 6–9% e degrau por orientação |
| "parece massinha" | 1 material só, sem família de valor | 3–4 famílias com ΔL ≥ 8% entre si |
| "parece que vai cair" | base sem contato pintado | AO de contato 2 degraus |
| "parece um bloco de gelo" | tudo alinhado aos eixos | girar 5–15° peças-chave, variar fiadas |
| "tá sujo" | grão ou mancha em excesso | ≤3% de grão, mancha só nas bases |
| "cor vibrando na borda" | saturação > 65% em área grande | dominante 30–55% |
| "não sei onde olhar" | detalhe uniforme | eleger herói, abrir silêncio |

---

## 10. QC do estilo

1. **Notan:** o preview em cinza mostra 3 valores e o herói é o ponto mais claro.
2. `preview_64` e `preview_32`: ler como o objeto real, sem cor.
3. Faces opostas com degraus diferentes — conferir 2 pares.
4. Nenhum pixel quase-preto fora de cavidade; nenhum quase-branco.
5. `bbcheck --style --detail --topology` → 0 erros.
6. Paleta ≤ 20 cores efetivamente usadas.

## 11. Não faça

- Contorno de 1px (é linguagem cartoon). Separe por valor e AO.
- Gradiente / airbrush. Degrau, sempre.
- `panel()` em superfície curva — o "cima" do panel não é o "cima" do mundo.
- Preto puro para cavidade, sombra ou contorno.
- Detalhe uniforme: é o caminho mais curto para "asset de tutorial".
