# Núcleo de pintura — mecânica compartilhada pelos 4 estilos

Este arquivo existe para **não repetir** o que é igual em todo estilo. Os `style-*.md`
dizem **o que** pintar (silhueta, paleta, clima). Aqui está **como** — e as três
medições que fazem a diferença entre "asset pintado" e "asset chapado".

Regra de leitura: se o `style-*.md` e este arquivo divergirem, **este vence** — ele é
medido no código, os outros são direção de arte.

---

## 0. As três medições antes de pintar (nesta ordem)

| # | o que medir | como | se errar |
|---|---|---|---|
| 1 | normal da face frontal | imprimir `N` de uma face conhecida | pinta a face visível com a receita errada (já aconteceu) |
| 2 | `L` de cada degrau da ladder | `L = 0.2126R + 0.7152G + 0.0722B` (linearizado) | material chapado sem meio-tom (já aconteceu) |
| 3 | área de cada face em px | `u × density` | detalhe menor que 1 texel, que não existe |

Cinco linhas para medir `L` de uma ladder — cole antes de escolher cores:

```python
def L(h):
    h = h.lstrip('#'); r, g, b = [int(h[i:i+2], 16) / 255 for i in (0, 2, 4)]
    f = lambda c: c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
    return 0.2126 * f(r) + 0.7152 * f(g) + 0.0722 * f(b)
```

---

## 1. Espaço e câmera — a pegadinha que apaga detalhe em silêncio

Convenção do toolkit, fixa: **Y = cima**. A câmera de `front`/`hero` olha de **−Z**.
Portanto a face que o usuário vê tem normal apontando para **−Z**.

| face | normal | teste |
|---|---|---|
| frente (a que aparece) | `(0, 0, -1)` | `N[2] < -0.55` |
| costas | `(0, 0, +1)` | `N[2] > 0.55` |
| topo | `(0, +1, 0)` | `N[1] > 0.5` |
| base | `(0, -1, 0)` | `N[1] < -0.5` |
| laterais | `(±1, 0, 0)` | `abs(N[2]) <= 0.55` |

**Nunca** escreva os ramos do pintor antes de imprimir a normal de uma face conhecida.
Um sinal invertido aqui não gera erro, não gera aviso, `bbcheck` dá **0E** — e todo o
detalhe que você escreveu para a frente simplesmente não existe no render. Foi assim
que os veios de energia e a brasa do núcleo sumiram de uma vez.

---

## 2. Calibração do render — o atlas não é o resultado

`bbrender` aplica **lambert próprio** por cima da textura. Um valor pintado sai do
outro lado multiplicado. Medido neste toolkit:

| face | fator aproximado |
|---|---|
| topo | ×0.92 |
| frente | ×0.81 |
| lateral iluminada | ×0.70 |
| base / costas | ×0.55 |

Corolário prático: **julgue valor no `preview_hero`, nunca no `texture.png`.** Um
degrau pintado a L 20% aparece a ~16% na frente. Se você calibrar no atlas, o modelo
sai escuro no render — e "escuro" é o sintoma mais confundido com "sombrio de estilo".

---

## 3. Anatomia da ladder — o defeito que passa despercebido

Ladder = os 3–5 degraus do MESMO matiz que representam um material. O que importa
não é a cor: é a **distância de luminância entre degraus** e a **faixa que ela cobre**.

| métrica | alvo | sintoma quando falha |
|---|---|---|
| ΔL entre degraus | **6–8%** (sóbrios) · **10–14%** (vivos) | abaixo de 5% → "massinha"; acima de 18% → "plástico" |
| faixa coberta | L de ~5% até ~35% | topo em L<25% → material chapado, sem luz |
| degraus | 5 (3 é o mínimo aceitável) | 2 degraus = bandeira de cartoon usada em estilo sóbrio |

Caso real medido: a ladder de tijolo que saiu errada tinha
`L = 2 / 4 / 8 / 13 / 20 %` → saltos de **+2, +4, +5, +7**. Ladder comprimida no escuro:
o tijolo nunca chega a meio-tom, e a parede inteira lê marrom-preto mesmo com a paleta
"certa". A corrigida cobre `5 / 10 / 17 / 26 / 36`.

Como construir a partir de uma cor-base, sem inventar:

```python
base = "#74462e"
ladder = [shade(base, 0.52), shade(base, 0.74), base, shade(base, 1.22), shade(base, 1.45)]
# meça L e ajuste até os saltos ficarem na faixa do estilo
```

---

## 4. Orçamento de sombra — a regra dos 2 degraus

Todo pintor realista acumula regras de escurecimento. Elas **somam no mesmo texel**:

| fonte de escurecimento | quanto subtrai |
|---|---|
| fundo da junta / recesso | −1 degrau |
| sombra de assentamento (borda inferior) | −1 degrau |
| sujeira / mancha de baixa frequência | −1 degrau |
| AO (contato, canto, base) | −1 degrau |
| face não iluminada (`N[0] < -0.4`) | −1 degrau |

**Regra:** a soma, num mesmo texel, move no máximo **2 degraus**. Se passar, alguma
regra é redundante — e a peça inteira colapsa no degrau 0. Quando isso acontece o
sintoma não parece "excesso de sombra": parece *"a paleta está errada"*, e você
conserta a paleta à toa.

Mitigação que funciona: cada regra vira **booleana de 1 degrau** (`lvl -= 1 if cond`),
nunca multiplicador; e o tom base já nasce no meio da ladder (degrau 2 de 5), para
haver espaço de cair e de subir.

---

## 5. Orçamento de grão — o que separa "material" de "encardido"

Grão de 1 texel vendendo aspereza. Vale por estilo:

| estilo | % de texels com grão | ΔL | observação |
|---|---|---|---|
| cute cartoon | **0%** | — | grão é ruído em estilo chapado |
| realista | **2–3%** | 1 degrau | mal se vê a 512px, some a 64px |
| sombrio | **3–6%** | 1 degrau | desgaste, não sujeira |
| horror | **8–12%** | 1–2 degraus | umidade e podridão pedem textura |

Gatilho de 2% em hash de texel: escurece se `h > 0.972`, clareia se `h > 0.988`.
**Nunca acima de 1 degrau** (exceto horror, e mesmo lá 2 é o teto): o olho lê
granulado de 2 degraus como sujeira. A 10% dos texels vira sal-e-pimenta a 64px.

---

## 6. Ordem de pintura (cada etapa depende da anterior)

```
1. notan      → 3 valores em cinza. Se não separa em cinza, a cor não salva.
2. material   → a ladder de cada superfície decidida por FACE (fill_poly).
3. luz        → 1 direção, degraus por orientação. Nada de gradiente.
4. detalhe    → concentrado em 2–3 zonas; o resto fica em silêncio.
5. contorno   → só se o estilo pede. Realista: proibido.
6. bleed(1)   → sempre o último, senão a borda da ilha fica transparente.
```

Duas armadilhas de API:

- `fill_region` numa ilha **curva** (revolve, loft) vaza e vira xadrez. Use
  `fill_poly(f["uv"], cor)` por face, decidindo a cor por posição/normal 3D.
- `panel()` só funciona em ilha retangular alinhada aos eixos. Em superfície curva,
  o "light em cima" do panel não corresponde ao "cima" do mundo.

---

## 7. Sintoma → causa → correção (as que já custaram retrabalho)

| sintoma no preview | causa | correção |
|---|---|---|
| detalhe escrito existe no atlas mas não aparece | sinal da normal invertido | frente = `N[2] < -0.55` |
| paleta "certa" mas parede marrom-preto | sombras acumuladas > 2 degraus | orçar: booleanas de 1 degrau |
| material chapado, sem volume | ladder comprimida (ΔL < 5%) | ΔL 6–8%, faixa até L≈35% |
| sal-e-pimenta a 64px | grão > 5% dos texels | 2–3%, 1 degrau |
| rejunte de azulejo / grade clara | argamassa 1 degrau ACIMA do tijolo | argamassa 1 degrau ABAIXO em valor |
| buraco com contorno grosso | cavidade pintada quase-preta | usar o degrau 0 do material (L 5–8%) |
| tudo claro e lavado no render | calibrou valor no atlas | calibrar no `preview_hero` |

---

## 8. QC comum a todos os estilos (não negociável)

1. `preview_hero` + `preview_sheet` + `preview_64` + `preview_32` **lidos**, não gerados.
2. Notan: converto o preview para cinza mentalmente — 3 valores distinguíveis? Se o
   tronco e o braço têm o mesmo cinza, o problema é valor, não matiz.
3. A 32px reconheço o objeto **sem** a cor.
4. `bbcheck --style --detail --topology` → **0 erros**. Aviso só com justificativa escrita.
5. Nenhum pixel `#000000`/`#ffffff`; extremos seguros `#26282c` / `#e8e4dc`.
6. Paleta ≤ 20 cores efetivamente usadas.

O validador **não** pega pintura errada: ele checa geometria, contagem de cores e
preto/branco puro. "0E/0W" nunca foi prova de que a arte está certa — a prova é ler
o preview no tamanho em que o usuário vai ver.
