# DubAI

DubAI is an AI-powered video dubbing application that translates spoken dialogue into another language while preserving individual speakers' voices. It provides a browser-based workspace for uploading a short video, selecting a target language, tracking the processing pipeline, comparing transcripts, and downloading the dubbed video.

## Demo

Watch DubAI in action, from video upload and language selection
to the final dubbed video.

[![DubAI Demo](https://img.youtube.com/vi/8c8f_btRFxk/hqdefault.jpg)](https://youtu.be/8c8f_btRFxk)

[Watch the DubAI demo on YouTube](https://youtu.be/8c8f_btRFxk)

## Features

- Video upload and source preview with automatic source-language detection
- Speech transcription using Faster-Whisper
- Multi-speaker diarization using Pyannote
- Local machine translation using Argos Translate
- Authorized speaker voice cloning and multilingual text-to-speech through ElevenLabs
- Timestamp-based audio synchronization and MP4 generation using FFmpeg
- Real-time processing stages, side-by-side transcripts, and dubbed-video playback/download

## Architecture

```mermaid
flowchart TD
    UI["Browser UI · HTML, CSS, JavaScript"] -->|"Upload + target language"| API["FastAPI · Local server"]
    API --> JOB["Background dubbing job"]
    JOB --> AUDIO["FFmpeg · Audio extraction"]
    AUDIO --> STT["Faster-Whisper · Transcription"]
    STT --> SPEAK["Pyannote · Speaker diarization"]
    SPEAK --> TRANS["Argos Translate · Translation"]
    TRANS --> VOICE["ElevenLabs · Voice cloning + speech synthesis"]
    VOICE --> SYNC["FFmpeg + Pydub · Timing and audio assembly"]
    SYNC --> MP4["Dubbed MP4 + timed transcripts"]
    API <-->|"Job status"| UI
    MP4 --> API
```

The FastAPI server hosts the frontend and manages background jobs. It exposes job status and the completed MP4, so the browser can stay responsive while the speech and video pipeline runs. Temporary model inputs and generated speech files are removed after processing, and the pipeline attempts to delete temporary cloned voices even when a job fails.

## Technology stack

| Layer | Technologies |
| --- | --- |
| Frontend | HTML, CSS, JavaScript, GSAP |
| API | Python, FastAPI, Uvicorn |
| Transcription | Faster-Whisper |
| Speaker diarization | Pyannote.audio, PyTorch |
| Translation | Argos Translate |
| Voice synthesis | ElevenLabs API |
| Media processing | FFmpeg, Pydub |
| Configuration | python-dotenv |

## Project structure

```text
DubAI/
├── dubai_web/           # Browser UI and bundled animation library
│   ├── index.html
│   ├── style.css
│   ├── app.js
│   └── vendor/
├── dubai_server.py      # API routes, uploads, background jobs and downloads
├── dubai_pipeline.py    # Coordinates the dubbing pipeline
├── audio_utils.py       # Audio extraction
├── transcription.py    # Speech-to-text
├── diarization.py      # Speaker identification and assignment
├── translation.py      # Machine translation
├── voice_cloning.py    # Voice sample extraction, synthesis and cleanup
├── video_utils.py      # Audio alignment and video export
├── tests/              # Mocked API and pipeline tests
├── requirements.txt
├── requirements-web.txt
└── .env.example
```

## Local installation

### Prerequisites

- Python 3.10 or later (use a Python version supported by Pyannote and PyTorch)
- FFmpeg and FFprobe installed and available on PATH
- A Hugging Face access token with permission to download the diarization model
- An ElevenLabs API key with access to voice cloning and multilingual synthesis

On macOS, FFmpeg can be installed with Homebrew:

```bash
brew install ffmpeg
```

From the project directory:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt -r requirements-web.txt
cp .env.example .env
```

Edit the local `.env` file with your own credentials. Never commit it.

```dotenv
HF_TOKEN=your_hugging_face_token
ELEVENLABS_API_KEY=your_elevenlabs_api_key
```

Run the application:

```bash
python dubai_server.py
```

Open `http://127.0.0.1:8000`.

## Usage

1. Upload a short video (up to 60 seconds and 200 MB).
2. Select the source language or use automatic detection.
3. Choose the target language.
4. Confirm permission from all speakers before initiating voice cloning.
5. Generate the dub, then review the video and the original and translated transcripts.
6. Download the resulting MP4 before stopping the server.

## Tests

The repository contains API and pipeline tests covering upload validation, consent, job status, download responses, error handling, and temporary voice cleanup. Tests mock AI providers so they do not require credentials or consume API credits.

```bash
python -m pip install httpx
python -m unittest discover -s tests -v
```

## Current limitations

- The application processes short clips and runs one dubbing job at a time.
- Translation and diarization quality depend on the available models and the clarity of the audio.
- Audio is synchronized to timestamps; visual lip movements are not generated or altered.
- ElevenLabs requests require network access and may consume usage credits. First-run model downloads may take time.
- Audio samples are sent to ElevenLabs for voice cloning; use only authorized material. The server is intended for local use, not an unauthenticated public deployment.

## Third-party components

GSAP is bundled for interface animations and is subject to its [standard license](https://gsap.com/standard-license). All other libraries and external providers are governed by their respective licenses and terms.
