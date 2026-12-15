# Levando o projeto "news" para outro computador

Este kit contém tudo o que é preciso para continuar o trabalho de loops de vídeo com o Claude Desktop em outra máquina.

## O que tem aqui

| Item | Para que serve |
|---|---|
| `instalar.ps1` | Instala Python, FFmpeg e numpy, e coloca a skill e a memória do Claude nos lugares certos |
| `skill/loop-video/` | A skill que gera os loops (`SKILL.md` + `scripts/loop_video.py`) |
| `loop-video.skill` | A mesma skill empacotada, para enviar no claude.ai (Configurações → Skills), se quiser usá-la também no modo chat |
| `memoria/` | O que o Claude aprendeu neste projeto: o método escolhido (mistura total), o teto de 20 s e a organização das pastas |

## Passo a passo

1. **Copie a pasta `news` inteira** para o novo computador, com HD externo, pendrive ou nuvem. Ela tem cerca de 7 GB, quase tudo vídeo. A subpasta `_migracao` precisa ir junto. Pode colocar em qualquer lugar, por exemplo em `C:\Users\<você>\Desktop\news`.
2. **Instale o Claude Desktop** no novo computador e entre na sua conta.
3. **Rode o instalador** num PowerShell, dentro da pasta copiada:
   ```powershell
   cd C:\Users\<você>\Desktop\news
   powershell -ExecutionPolicy Bypass -File .\_migracao\instalar.ps1
   ```
   Para ver antes o que ele vai fazer, sem alterar nada, acrescente `-Simular` no fim.
   Se o instalador acabou de instalar o Python ou o FFmpeg e a verificação final mostrar "FALTANDO", feche o PowerShell, abra outro e rode de novo.
4. **Abra o Claude Desktop → aba Code → selecione a pasta `news`.**
5. Teste: coloque um vídeo na pasta `para-processar` e peça *"faz o loop dos vídeos da pasta"* ou use `/loop-video`.

## Organização das pastas (é o que a skill espera)

- **`para-processar/`**: vídeos que ainda precisam de loop
- **`loop/`**: loops gerados (`<nome>-LOOP.mp4`)
- **`para-processar/<data e hora>/`**: originais, movidos para cá depois que o loop sai com sucesso (uma pasta por processamento)

## Observações

- **Memória:** o Claude guarda a memória por caminho de pasta. O instalador calcula esse caminho a partir de onde a pasta `news` estiver no novo computador. Se você mudar a pasta de lugar depois, rode o instalador de novo.
- **Configurações pessoais não incluídas:** o `CLAUDE.md` global (instruções do RTK) e outras skills ou plugins do seu perfil são do seu usuário, não deste projeto. Skills e conectores da sua conta Claude voltam sozinhos quando você entra; o que estiver só em `C:\Users\<você>\.claude\` precisa ser copiado à parte, se você quiser.
- **Requisitos:** Windows 10/11 com winget (o app "Instalador de Aplicativo", da Microsoft Store). Para processar vídeos 4K, o ideal é ter 16 GB de RAM; com menos memória, peça ao Claude para usar `--jobs 1`.
