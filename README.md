# loop

Ferramentas para preparar vídeos de fundo para telão (cultos, eventos, VJ), feitas para usar com o
**Claude Code** como a skill `loop-video`, ou direto pela linha de comando.

## O que faz

- **Loop sem emenda**: transforma fundos em movimento (fluidos, nuvens, luzes, partículas) em loops
  "infinitos". A virada fim→início é diluída ao longo do loop inteiro (mistura total com preservação
  de contraste), então não existe um momento de troca para o olho pegar.
- **Unir vídeos**: toca um vídeo depois do outro, com dissolução suave entre eles.
- **Mesma paleta de cores**: pinta um vídeo com as cores de outro (mapa de gradiente via LUT 3D),
  na união ou nos loops.
- **Modo telão**: monta o vídeo no layout 2432×1080 (telão central 1670×1080 + tiras laterais),
  recortando um objeto (ex.: uma cruz), redimensionando e posicionando só no telão central, sobre o
  céu em movimento, e já em loop.
- **Medição da emenda**: compara a virada do loop com o movimento normal do vídeo.

## Instalação (Windows 10/11)

Requisitos: winget ("Instalador de Aplicativo", da Microsoft Store).

```powershell
git clone https://github.com/jardelnz/loop.git
cd loop
powershell -ExecutionPolicy Bypass -File .\_migracao\instalar.ps1
```

O instalador coloca Python 3.12, FFmpeg e numpy, instala a skill em `%USERPROFILE%\.claude\skills\loop-video`,
copia a memória do Claude para este projeto e cria as pastas `para-processar\`, `loop\` e `originals\`.
Para ver antes o que ele faria, acrescente `-Simular`. Pode rodar de novo quando quiser: o que já
está instalado é mantido, e a skill anterior vai para `%USERPROFILE%\.claude\skills-backup`.
Se a verificação final mostrar "FALTANDO" logo depois de instalar o Python ou o FFmpeg, abra outro
PowerShell e rode de novo.

Depois abra o Claude Desktop, aba **Code**, selecione a pasta do repositório e peça, por exemplo:
*"faz o loop dos vídeos da pasta"*, *"une o primeiro com o segundo com a mesma paleta"* ou
*"coloca essa cruz no telão, da metade pra baixo, encostada à esquerda do central"*.

## Organização das pastas

| Pasta | Conteúdo |
|---|---|
| `para-processar/` | vídeos a processar (não vão para o git) |
| `loop/` | loops gerados (`<nome>-LOOP.mp4`, `<nome>-TELAO-LOOP.mp4`) |
| `unidos/` | vídeos unidos (`<a>+<b>-UNIDO.mp4`, `-UNIDO-COR.mp4`) |
| `para-processar/<data e hora>/` | originais, movidos para uma pasta com a data e a hora do processamento |
| `originals/` | originais de execuções antigas |
| `_migracao/` | skill, instalador e memória do Claude |

## Uso direto pela linha de comando

```powershell
$S = "$env:USERPROFILE\.claude\skills\loop-video\scripts\loop_video.py"
python -I $S --check .                           # mede quais vídeos de para-processar\ já são loop
python -I $S .                                   # loop de todos os vídeos de para-processar\
python -I $S . --trecho hyperspace-travel.mov=0-7 # loop só com os primeiros 7 s
python -I $S . --palette originals\2.mp4         # loops com a paleta de outro vídeo
python -I $S --join .                            # une os vídeos de para-processar\, em ordem de nome
python -I $S --join . --match-color              # une e aplica a paleta do último
python -I $S --telao cruz.mp4 --obj-box 0,0,1650,2160 --bg-box 1560,0,3840,2160 --preview
python -I $S --check loop\*.mp4                  # mede a emenda de loops prontos
```

Todas as opções: `python -I $S --help`. Detalhes de cada modo, decisões e limitações estão em
[`_migracao/skill/loop-video/SKILL.md`](_migracao/skill/loop-video/SKILL.md).

## Saída

H.264 CRF 16, yuv420p, sem áudio, na resolução e fps do original (no modo telão, 2432×1080).
Teto de 20 s por loop (`--cap`).
