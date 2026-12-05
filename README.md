# videoclipper

# video-clipper

Gera vídeos curtos verticais a partir de gravações de tela. O programa divide gravações longas em partes, usa um modelo de IA para descrever o que aparece em cada parte, escolhe trechos, escreve um roteiro, narra com voz sintética e monta o vídeo final com legendas.

## Requisitos

- Python 3.10 ou superior
- FFmpeg e FFprobe no PATH (com suporte a libass para as legendas)
- Chave de API do Google Gemini

## Instalação

```bash
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
```

Defina a chave da API:

```bash
setx GEMINI_API_KEY "sua_chave"
```

Depois, feche e abra o terminal.

## Estrutura

- `entrada/`: coloque aqui os vídeos gravados
- `analises/`: resultados da análise de cada parte
- `saida/`: vídeos gerados e arquivos de texto para publicação
- `config.json`: nomes, sinônimos, frases finais e demais opções
- `fonte.ttf`: fonte usada nas legendas (adicione a sua)

## Configuração

Edite o `config.json` para definir os elementos que aparecem nos seus vídeos (personagens, nomes de mapas, marcadores de tela), os sinônimos usados pela análise e as frases finais.

## Uso

Fluxo completo do material novo:

```bash
python split_videos.py
python analyze.py
python normalize.py
python refine.py
python generate.py
```

Ou tudo de uma vez com `python pipeline.py`, que pula as etapas já concluídas.

## Observações

- Cada etapa pode ser interrompida e retomada sem perder o progresso.
- A análise depende da disponibilidade da API e pode retornar erros temporários.
- Confira os vídeos antes de publicar: a análise automática pode errar nomes.
