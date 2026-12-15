---
name: loop-video
description: Transforma vídeos de fundo em movimento (backgrounds abstratos, fluidos, partículas, luzes, nuvens, silhuetas com céu animado) em loops perfeitos, "infinitos", sem corte visível na virada — e organiza a pasta (para-processar/ = a processar, loop/ = resultados, para-processar/<data e hora>/ = originais já processados). Use sempre que o usuário quiser loop de vídeo, vídeo em loop infinito, loop seamless/sem emenda, fundo de vídeo para repetir em telão, culto, live, apresentação ou VJ, "fazer loop dos vídeos da pasta", ou reclamar que a troca/virada do vídeo aparece — mesmo que não diga "skill" nem "ffmpeg". Também une vídeos em sequência com dissolução suave (resultado em unidos/): use quando o usuário pedir para unir, juntar, emendar ou colar um vídeo no outro, ou "o primeiro com o segundo" — inclusive deixando um vídeo com a mesma paleta de cores do outro. E monta vídeos no layout do telão (2432×1080 com telão central 1670×1080 e tiras laterais), recortando um objeto como uma cruz, redimensionando e posicionando só no telão central.
---

# loop-video

Gera loops sem emenda perceptível pelo método **mistura total** (aprovado pelo usuário após comparar alternativas): o loop tem metade da duração do vídeo e, ao longo de todo ele, o trecho final vai se dissolvendo no inicial. A virada fim→início é contínua por construção e não existe um "momento de troca" para o olho pegar.

Por que esse método e não os outros (resumo do que foi testado):
- **Crossfade curto (1–1,5 s)**: emenda matematicamente lisa, mas o usuário *via* o padrão "derretendo" no ponto da troca. Rejeitado.
- **Buscar ponto de corte parecido**: em fundos fluidos o conteúdo nunca volta a um quadro parecido; não ajuda.
- **Ping-pong (ida e volta)**: só serve para movimento que faz sentido ao contrário; não é o padrão.
- **Mistura total + preservação de contraste + curva smoothstep**: escolhido. A preservação de contraste evita o aspecto lavado/dupla-exposição de um crossfade comum.

## Fluxo padrão

A organização que o usuário usa na pasta de trabalho:
- **`para-processar/`** → vídeos que ainda precisam de loop (a raiz do projeto não é mais lida)
- **`loop/`** → `<nome>-LOOP.mp4` gerados (pode conter outros arquivos do usuário — não mexa neles)
- **`para-processar/<AAAA-MM-DD_HHhMM>/`** → originais, movidos para uma pasta com a data e a hora do processamento, só depois que o loop foi gerado com sucesso (uma pasta por execução; pedido do usuário em 2026-12-15)
- **`originals/`** → originais de execuções antigas (antes da pasta com data); não recebe mais arquivos no modo pasta

Passos:
1. Liste `para-processar/` e confirme quais vídeos serão processados. Rode `ffprobe` para ver resolução, fps e duração — isso permite avisar antes sobre tempo (4K e ProRes demoram) e sobre o teto.
   **Triagem**: meça a virada dos originais antes, para não refazer o que já é loop:
   ```bash
   python -I "<skill-dir>/scripts/loop_video.py" --check "<pasta>"
   ```
   Compare `virada` com `mediana`: virada parecida com a mediana (ou menor) = o vídeo já fecha o loop e não precisa de processamento; virada bem acima da mediana = tem corte, precisa de loop. Confirme olhando o último e o primeiro quadro se ficar na dúvida.
2. Rode o script em segundo plano (é demorado: ~10–20 min por vídeo 4K de 20 s; 1080p curto leva poucos minutos):
   ```bash
   python -I "<skill-dir>/scripts/loop_video.py" "<pasta>" --jobs 3
   ```
   `<pasta>` é a pasta do projeto (a que contém `para-processar/`; também aceita a própria `para-processar`). Ele processa todos os vídeos de `para-processar/` (ignora `*-LOOP`), grava em `loop/` do projeto, mede a emenda de cada um e move o original para `para-processar/<data e hora>/`. Se o projeto não tiver `para-processar/`, o script cria a pasta vazia e não processa nada. Outro nome de pasta de entrada: `--entrada NOME`. Use `--no-move` se o usuário não quiser mover nada; passe arquivos específicos em vez da pasta para processar só eles (ex.: só os que a triagem mostrou que precisam de loop); arquivos que estão em `para-processar/` também vão para a pasta com data e hora, os de outros lugares não são movidos.
3. Ao terminar, leia o resumo e reporte numa tabela: vídeo, resolução, duração do loop, veredito da emenda.

### Usar só um trecho do vídeo (`--trecho`)

Quando só uma parte do vídeo serve para o loop (ex.: depois de certo segundo o vídeo acelera, muda de cena ou some o efeito), passe `--trecho ARQ=INI-FIM` em segundos, uma vez por vídeo:
```bash
python -I "<skill-dir>/scripts/loop_video.py" "<pasta>" --trecho abstract-flight-galaxy.mov=0-5 --trecho hyperspace-travel.mov=0-7
```
O loop passa a ter metade do **trecho** (0–5 s → loop de ~2,5 s). Antes de escolher o trecho, faça uma folha de contato (1 quadro/s) e olhe onde o conteúdo muda; avise que trechos curtos geram loops curtos, em que a repetição aparece.

## Unir vídeos (emendar com dissolução)

Quando o usuário pedir para **unir/juntar/emendar** vídeos (ex.: "une o primeiro com o segundo"): toca um vídeo depois do outro, com uma dissolução suave entre eles. **Não é loop**: o fim do último não volta ao primeiro (escolha do usuário).

- **Ordem**: "primeiro" e "segundo" = ordem do nome dos vídeos de `para-processar/`, em ordem natural (1, 2, 10). Se houver mais de dois lá, une todos em sequência. Antes de rodar, mostre a ordem e confirme se há mais de dois ou se os nomes não deixam a ordem óbvia.
- **Comando** (em segundo plano se forem vídeos 4K ou longos):
  ```bash
  python -I "<skill-dir>/scripts/loop_video.py" --join "<pasta>"
  ```
  Para arquivos específicos, passe-os na ordem desejada: `--join a.mp4 b.mp4` (nesse modo os originais não são movidos).
- **Saída**: `unidos/<a>+<b>-UNIDO.mp4`. Duração = soma dos vídeos − uma dissolução por emenda. Depois do sucesso, no modo pasta, os originais vão para `para-processar/<data e hora>/` (`--no-move` para não mover).
- **Dissolução**: `--fade 1.5` s por padrão, com a mesma mistura com preservação de contraste e curva smoothstep dos loops. Se algum vídeo for curto (menos de 3× a dissolução), o script reduz a dissolução e avisa.
- **Tamanhos diferentes**: o resultado segue a resolução e o fps do **primeiro** vídeo. Os outros são redimensionados; se a proporção for diferente, ganham faixas pretas. Avise o usuário quando isso acontecer.
- Sem áudio e com H.264 CRF 16, como os loops.
- Se o usuário quiser depois um loop do resultado, rode o modo normal sobre o arquivo de `unidos/`.
- Para refazer uma união cujos originais já foram processados: `--join para-processar/<data e hora>/a.mov para-processar/<data e hora>/b.mp4` (ou os de `originals/`). O resultado vai direto para `unidos/` do projeto; não use `--join-out ../unidos`.

### Mesma paleta de cores (`--match-color`)

Quando o usuário quiser que um vídeo fique com as **cores/paleta** do outro, acrescente `--match-color` ao `--join`. Por padrão a referência é o **último** vídeo (o "segundo"); `--match-color N` usa o vídeo da posição N (1 = primeiro). Saída: `<a>+<b>-UNIDO-COR.mp4`.

Método escolhido pelo usuário (opção **B**, comparada com alternativas num quadro de teste): **mapa de gradiente com a paleta inteira, mantendo a luz do próprio vídeo**. Para cada nível de luz, o vídeo recebe a cor média que a referência tem naquele nível de luz; formas, brilho e movimento ficam os do vídeo original. Vira uma LUT 3D calculada uma vez a partir de amostras da referência (2 quadros/s) e aplicada pelo ffmpeg (`lut3d`), então não pisca entre quadros e custa quase nada de tempo.

O que foi testado e rejeitado:
- **Transferência estatística (média/desvio em Lab, Reinhard)** e **casamento de histograma**: mantêm o contraste quente/frio de dentro do quadro, então um laranja vira **rosa**, não azul. Não entregam "a mesma paleta".
- **Mapa de gradiente com 75% da paleta**: deixa sobra violeta/amarelada.
- **Mapa de gradiente com a luz da referência** (opção C): mais parecido em contraste, mas o usuário preferiu manter a luz do próprio vídeo.

**Nos loops também**: `--palette <vídeo-referência>` aplica a mesma paleta aos loops gerados (ex.: deixar um loop novo com as cores de vídeos já unidos — use como referência o vídeo de onde a paleta veio, que costuma estar em `originals/`):
```bash
python -I "<skill-dir>/scripts/loop_video.py" "<pasta>" --palette originals/2.mp4
```
O nome do loop não muda (`<nome>-LOOP.mp4`).

Limitação: o vídeo pintado fica com a paleta "média" da referência, então é um pouco mais uniforme que ela. Se a referência tiver pouca variação de luz (quase uma cor só), o script recusa com erro.

## Modo telão (`--telao`): objeto recortado no layout do telão

Para quando o usuário quer um vídeo no **layout do telão** com um **objeto** (cruz, silhueta) recortado, redimensionado e posicionado. Layout padrão do usuário: **2432×1080** = duas tiras laterais à esquerda + **telão central de 1670×1080** + duas tiras à direita. Tiras supostas iguais (381 px de cada lado → central de x=381 a x=2051); se o usuário der outras medidas, use `--canvas` e `--center` (e `--obj-pos` se o central não for centralizado).

O que o modo faz: recorta o objeto de **um quadro** (`--obj-time`, padrão 1 s), coloca essa cópia **parada** sobre o fundo **em movimento** (um trecho do próprio vídeo só com céu, ampliado para o telão todo), faz o loop pelo método de sempre e aplica `--palette` se pedido. O objeto fica nítido no loop (não duplica), mas não acompanha movimentos de câmera nem clareia com relâmpagos — avise.

Fluxo (sempre com prévia antes do render):
1. Extraia um quadro do vídeo e **olhe**: defina em pixels do original a região que contém o objeto (`--obj-box x0,y0,x1,y1`, com folga) e uma região **só de fundo**, sem o objeto (`--bg-box`, o mais larga possível).
2. Rode a prévia e **olhe a imagem** (`loop/<nome>-TELAO-previa.png`: em cima a composição com as bordas do telão central em amarelo e a linha da metade; embaixo o recorte sobre vermelho):
   ```bash
   python -I "<skill-dir>/scripts/loop_video.py" --telao originals/cruz.mp4 --obj-box 0,0,1650,2160 --bg-box 1560,0,3840,2160 --preview
   ```
   Confira no recorte: buracos no objeto, halo de céu em volta, nuvens grudadas. Ajuste `--obj-box` (mais justo tira lixo), `--obj-time` (outro quadro) se precisar.
3. Render: o mesmo comando sem `--preview` (+ `--palette REF` se for para combinar cores). Saída `loop/<nome>-TELAO-LOOP.mp4`; a prévia pode ser apagada depois.

Posição e tamanho (padrões = pedido original do usuário para a cruz): `--obj-height` padrão **metade da altura** (540 → objeto da metade para baixo); `--obj-pos x,y` padrão **encostado na borda esquerda do telão central e embaixo**. O script avisa se o objeto passar das bordas do central. O original não é movido (ele costuma já estar em `originals/`; se estiver lá ou em `para-processar/`, o resultado vai para `loop/` do projeto).

Como o recorte funciona (para diagnosticar): mede a cor dominante do fundo em `--bg-box`; cada pixel ganha uma nota "quanto tem da cor do céu"; um limite automático (Otsu) separa objeto e céu dentro de `--obj-box`; fica só a mancha ligada à parte mais sólida do objeto (nuvens soltas somem); pixels um pouco mais azulados que o objeto típico **e** muito mais claros que ele (≥2,4× o brilho mediano do objeto) viram céu — é o que tira nuvem clara encostada no objeto sem apagar a madeira que reflete o céu (escura) nem a face iluminada do topo (até ~2,3×); furinhos internos são fechados e a borda é suavizada. Funciona para objeto **neutro/escuro sobre fundo colorido**; o script recusa se o fundo não tiver cor dominante ou se objeto e fundo tiverem cores parecidas. Se a prévia mostrar nuvem grudada ou buraco numa parte clara do objeto, o limite de brilho é o ponto a ajustar (`bright` em `cut_object`).

## Parâmetros e regras

- **Teto de duração: 20 s** por loop (`--cap 20`, preferência do usuário). Como o loop usa metade do vídeo, só vídeos com mais de 40 s batem o teto; nesse caso usa-se apenas o começo do original.
- **Saída**: H.264 CRF 16, yuv420p, resolução e fps originais, **sem áudio** (misturar áudio não fecha o loop; avise se o original tinha som). ProRes 10-bit vira H.264 8-bit — mencione.
- **Paralelismo**: `--jobs 3` serve para 16 GB de RAM com 4K; reduza se houver vídeos 4K muito grandes ou pouca memória.

## Como interpretar a medição da emenda

O script compara a diferença na virada (último→primeiro quadro) com a diferença normal entre quadros seguidos do próprio loop. `ok` = virada dentro do padrão do vídeo. `VERIFICAR` não significa necessariamente defeito — antes de concluir, olhe o **original**:
- Vídeos com clarões/relâmpagos ou cortes rápidos têm picos naturais; se a virada coincide com um pico que já existe no original, está correto.
- Vídeos muito agitados (mediana alta, ex.: ~18) têm virada alta também — compare com a mediana, não com valores absolutos.
- Valores abaixo de ~1 são ruído de compressão, invisíveis.

Para remedir loops existentes: `python -I "<skill-dir>/scripts/loop_video.py" --check loop/*.mp4`

## Limitações para avisar ao usuário

- Vídeos curtos (≈8 s) geram loops de ≈4 s; aí o olho percebe a **repetição do desenho**, mesmo sem ver emenda. Melhor solução: vídeo-fonte mais longo (15–30 s).
- Se o usuário pedir loops mais longos que metade do vídeo, a alternativa é mistura parcial (ex.: 3–4 s de crossfade com o mesmo blend de contraste) — loop ≈ duração − mistura, ao custo de uma troca um pouco mais perceptível. O script atual só faz mistura total; adapte `make_loop` (dois leitores: início em 0 e em L; misturar só nos primeiros F quadros).
- Silhuetas/objetos que se movem (câmera em movimento) podem mostrar dupla-exposição; se o objeto é estático (cruz, pilares), fica bom.
