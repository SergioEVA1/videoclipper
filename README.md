# 🎬 VideoClipper

**Transforme gravações longas em vídeos curtos, dinâmicos e prontos para publicar.**

O **VideoClipper** é uma ferramenta desenvolvida em Python que automatiza a criação de vídeos verticais a partir de gravações de tela.

O programa divide gravações longas em segmentos menores, utiliza inteligência artificial para analisar o conteúdo, identifica momentos interessantes, desenvolve um roteiro, gera uma narração sintética e monta o vídeo final com legendas sincronizadas.

A ideia é transformar horas de gravação em conteúdo curto, sem precisar realizar todo o processo manualmente.

## ✨ Funcionalidades

- **Divisão automática:** separa gravações longas em segmentos menores.
- **Análise com IA:** utiliza o Google Gemini para interpretar o conteúdo de cada segmento.
- **Seleção de momentos:** identifica trechos relevantes para compor os vídeos.
- **Geração de roteiro:** desenvolve uma narrativa com base nos acontecimentos identificados.
- **Narração sintética:** gera áudio com voz artificial.
- **Legendas automáticas:** adiciona legendas ao vídeo final.
- **Formato vertical:** prepara o conteúdo para YouTube Shorts, TikTok e Instagram Reels.
- **Retomada de progresso:** permite interromper e continuar o processamento sem perder as etapas concluídas.

## 🛠️ Tecnologias e requisitos

- Python 3.10 ou superior
- FFmpeg e FFprobe (com suporte a libass)
- Google Gemini API
- Bibliotecas Python listadas em `requirements.txt`

## 📦 Instalação

Clone o repositório e acesse a pasta do projeto.

Crie e ative um ambiente virtual:

```bash
python -m venv venv
venv\Scripts\activate
```

Instale as dependências:

```bash
pip install -r requirements.txt
```

Configure sua chave da API do Google Gemini:

```bash
setx GEMINI_API_KEY "sua_chave"
```

Após configurar a variável de ambiente, feche e abra novamente o terminal.

## 📁 Estrutura do projeto

```text
VideoClipper/
│
├── entrada/       # Gravações originais
├── analises/      # Resultados das análises
├── saida/         # Vídeos e textos gerados
│
├── config.json    # Configurações personalizadas
├── fonte.ttf      # Fonte utilizada nas legendas
│
├── split_videos.py
├── analyze.py
├── normalize.py
├── refine.py
├── generate.py
├── pipeline.py
│
└── requirements.txt
```

## ⚙️ Configuração

Antes de executar o programa, edite o arquivo `config.json`.

Nele, você pode personalizar:

- Personagens e seus respectivos nomes.
- Mapas e elementos identificáveis na tela.
- Sinônimos utilizados durante a análise.
- Frases finais e encerramentos dos vídeos.
- Outras opções relacionadas à geração do conteúdo.

Adicione também sua própria fonte no arquivo `fonte.ttf`.

## 🚀 Como utilizar

### Execução completa

Para processar novas gravações, execute as etapas na seguinte ordem:

```bash
python split_videos.py
python analyze.py
python normalize.py
python refine.py
python generate.py
```

### Execução automatizada

Para executar todo o processo de uma só vez:

```bash
python pipeline.py
```

O pipeline identifica as etapas já concluídas e evita repetir trabalhos desnecessários.

## ⚠️ Observações

- Cada etapa pode ser interrompida e retomada posteriormente.
- A análise depende da disponibilidade da API do Google Gemini.
- Erros temporários de comunicação podem ocorrer durante o processamento.
- A inteligência artificial pode interpretar incorretamente personagens, nomes ou acontecimentos. Por isso, recomenda-se revisar os vídeos antes da publicação.

---

**VideoClipper — Da gravação ao conteúdo, automaticamente.**

---

# 🇺🇸 English

**Turn long recordings into short, engaging videos ready to publish.**

**VideoClipper** is a Python-based tool that automates the creation of vertical videos from screen recordings.

The program splits long recordings into smaller segments, uses artificial intelligence to analyze their content, identifies interesting moments, writes a script, generates synthetic narration, and assembles the final video with synchronized subtitles.

The goal is to turn hours of raw footage into short-form content without having to handle the entire process manually.

## ✨ Features

- **Automatic splitting:** breaks long recordings into smaller segments.
- **AI-powered analysis:** uses Google Gemini to interpret the content of each segment.
- **Moment selection:** identifies relevant clips to include in the final videos.
- **Script generation:** creates a narrative based on the identified events.
- **Synthetic narration:** generates audio using an artificial voice.
- **Automatic subtitles:** adds subtitles to the final video.
- **Vertical format:** prepares content for YouTube Shorts, TikTok, and Instagram Reels.
- **Progress recovery:** allows processing to be interrupted and resumed without losing completed steps.

## 🛠️ Technologies and requirements

- Python 3.10 or higher
- FFmpeg and FFprobe (with libass support)
- Google Gemini API
- Python packages listed in `requirements.txt`

## 📦 Installation

Clone the repository and navigate to the project directory.

Create and activate a virtual environment:

```bash
python -m venv venv
venv\Scripts\activate
```

Install the dependencies:

```bash
pip install -r requirements.txt
```

Set your Google Gemini API key:

```bash
setx GEMINI_API_KEY "your_api_key"
```

After setting the environment variable, close and reopen the terminal.

## 📁 Project structure

```text
VideoClipper/
│
├── entrada/       # Original recordings
├── analises/      # Analysis results
├── saida/         # Generated videos and text files
│
├── config.json    # Custom configuration
├── fonte.ttf      # Subtitle font
│
├── split_videos.py
├── analyze.py
├── normalize.py
├── refine.py
├── generate.py
├── pipeline.py
│
└── requirements.txt
```

## ⚙️ Configuration

Before running the program, edit the `config.json` file.

You can customize:

- Character names and aliases.
- Maps and recognizable on-screen elements.
- Synonyms used during analysis.
- Closing phrases and video endings.
- Other options related to content generation.

You should also add your preferred font to the `fonte.ttf` file.

## 🚀 Usage

### Full execution

To process new recordings, run the following commands in order:

```bash
python split_videos.py
python analyze.py
python normalize.py
python refine.py
python generate.py
```

### Automated execution

To run the entire process with a single command:

```bash
python pipeline.py
```

The pipeline automatically detects completed steps and skips unnecessary processing.

## ⚠️ Notes

- Each step can be interrupted and resumed later.
- Analysis depends on the availability of the Google Gemini API.
- Temporary communication errors may occur during processing.
- AI may incorrectly identify characters, names, or events. Reviewing the generated videos before publishing is recommended.

---

**VideoClipper — From raw footage to content, automatically.**
