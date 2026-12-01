# Guia de estilo — terror / horror low poly

**Premissa:** `bbrender` e o GLB usam luz neutra e textura NEAREST. Todo o clima vem da
**textura pintada** e da **silhueta**. Não existe iluminação de cena para salvar nada.

Horror é o único estilo onde **sujeira é conteúdo**: grão alto, mancha irregular, contorno
quebrado. É o oposto do realista — e é de propósito.

Leia `references/painting-core.md`. Aqui está só o que é do estilo.

**Teste de identidade:** a 64px, a coisa parece **errada**? Se parece "um monstro fofo de
Halloween", falhou. O horror mora na assimetria e na proporção desconfortável, não no gore.

---

## 1. Silhueta do "errado" — números, não adjetivos

| desvio | magnitude | efeito |
|---|---|---|
| braço vs. corpo | braço **1,6–2,2×** mais longo que o proporcional | ameaça sem esforço |
| tronco | 0,6–0,8× a largura do quadril | raquítico / doente |
| cabeça | inclinada **8–18°**, nunca reta | o "quase certo" |
| ombros | um **15–25%** maior que o outro | leitura imediata de errado |
| dedos | 4–7, comprimentos **desiguais** | nunca uma mão simétrica |
| pescoço | 0,5× o diâmetro esperado | desconforto barato e potente |

Rasgos: entalhes de 1–2 px na **borda** da silhueta (pixels transparentes na face frontal).
Rasgo no meio da face lê como textura; rasgo na borda lê como dano.

Cantos: retos, arestas aparentes, zero `bevel` macio. Roundness fofo está proibido.

---

## 2. Paleta — morta, com 2 acentos de alta carga

| material | 0 | 1 | 2 | 3 | 4 |
|---|---|---|---|---|---|
| **pele morta** | `#394231` 5 | `#525d46` 10 | `#67745a` 16 | `#7d8b6f` 24 | `#94a285` 34 |
| **sangue seco** | `#662e31` 5 | `#894549` 10 | `#9f575c` 15 | `#b66d71` 22 | `#c68387` 30 |
| **osso** | `#6f6857` 14 | `#8e8672` 24 | `#aaa18b` 36 | `#c4bba5` 50 | `#dcd4be` 66 |

ΔL 5–8% (comprimido: horror não tem meio-tom confortável). Faixa principal **L 4–30%**.
O que dá contraste é o **osso (L 50–66)** e a **bioluz** — não a ladder da pele.
Saturação **15–35%** na massa, subindo a **55%** só no acento: o horror é o único estilo que
combina paleta morta com uma cor que grita.

Acentos (escolha **1**, no máximo 2 no modelo inteiro):

| acento | hex | uso |
|---|---|---|
| sangue fresco | `#7d2f33` | ferida, marca, gotejamento |
| bile | `#c2cf4e` | fluido, vômito, contaminação |
| bioluz | `#58e0c8` | olho, veia, fungo — **1 pixel**, nunca área |

**O preto do horror é molhado**, nunca `#000000`: `#120d14`, `#0e1b26`. Preto puro reprova
no lint e lê como recorte chapado, não como escuridão.

---

## 3. Valor — contraste concentrado, não distribuído

| zona | faixa L | regra |
|---|---|---|
| corpo / massa | 4–18% | quase tudo aqui |
| detalhe que importa (olho, ferida) | 30–50% | 1–3 pontos por peça |
| osso / dente | 50–66% | o único "claro" legítimo |

Se a peça inteira estiver entre 4–18%, o preview vira **borrão preto** e o usuário não lê
nada. O horror precisa de 1–3 pontos claros para o olho ancorar — e esses pontos são a
mensagem (o olho, o dente, a ferida).

---

## 4. Superfície — o kit de sujeira

Grão **8–12%** dos texels (o mais alto dos quatro estilos), 1–2 degraus. É o único estilo
onde 2 degraus de grão é aceitável.

| efeito | receita |
|---|---|
| umidade | mancha escura grande, `dither` 40–60% + **1 px claro no topo** da mancha (brilho de coisa úmida) |
| sangue | `spot(reg, cx, cy, 2.4, snap=True)` + `line_v(x, y, 2–4, cor)` descendo, com falhas (pixel isolado) |
| podridão | 2–3 pintas de acento com `outline` (buraco lê melhor com contraste interno) |
| costura | `line_h(x, y, w, cor)` + `dots(reg, cor, step=2, size=1)` cruzando |
| bandagem | `hstripes` 2 degraus claros + 1 px `outline` entre voltas |
| osso exposto | mancha `#cfc3a0` + `outline` em volta + 1 px `light` no topo |
| veia | `sweep` fino no mesh; na textura, linha de 1 px do acento com falhas |

**Sem `panel` limpo.** A luz aqui é suja: em vez da linha `light` no topo, espalhe `dither`
e `spot` irregularmente. Panel uniforme = cute, e cute mata o horror.

**Rim invertido (opcional, poderoso):** pinte a linha clara na **base** em vez do topo —
luz vinda do chão (fogueira, abismo). Custa 1 linha de código e muda o clima inteiro.

---

## 5. Rosto — a peça que decide tudo

- **Órbita vazia:** bloco `outline` 3×3 com **1 único pixel** de acento assimétrico dentro.
  Um pixel. Dois viram olho de desenho animado.
- **Olhos de tamanhos diferentes:** 2×2 e 3×3. Nunca iguais.
- **Boca grande demais para a cabeça.** Dentes = `dots(reg, osso, step=2, size=1)`.
- Sem blush. Sem sorriso. `mouth_o` com o dobro da largura lê como grito.
- **1 detalhe de estranheza só:** pescoço fino, costura na cara, segundo par de olhos menor.
  Dois detalhes competindo = confusão, não medo.

---

## 6. O que reprova na hora (horror)

| sintoma | causa | correção |
|---|---|---|
| "monstro fofo de Halloween" | simetria perfeita + olhos redondos centrados | quebrar eixo, desalinhar olhos |
| "borrão preto" | tudo entre L 4–18% | 1–3 pontos em L 30–50% |
| "parece plasticina" | `bevel` macio, cantos redondos | cantos retos, aresta viva |
| "gore de videogame" | sangue em área grande e saturado | sugerir: 1 mancha + gotejamento |
| "sem textura" | grão < 5% | 8–12% |
| "iluminado errado" (no mau sentido) | luz inconsistente entre peças | escolher UMA direção, mesmo que invertida |

---

## 7. QC do estilo

1. `preview_64` lido: causa desconforto ou é goofy?
2. Contraste: existe ao menos 1 ponto em L ≥ 30%?
3. Assimetria presente em ≥ 3 eixos (ombro, olho, boca, dedo, postura).
4. Sem `#000000`; o escuro é molhado (`#120d14`).
5. `bbcheck --style --detail` → 0E; paleta ≤ 20 (o acento conta).

## 8. Não faça

- Gore pixel-perfect: em 128px vira ruído vermelho. Sugira, não desenhe tudo.
- Contorno cute uniforme: aqui o outline é sujo e pode ter falhas de 1 px.
- Iluminação "correta": o horror usa luz errada de propósito (de baixo, de trás).
- Simetria no rosto. É o erro nº 1 do estilo e o mais fácil de ver.
