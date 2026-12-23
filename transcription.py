from faster_whisper import WhisperModel
import streamlit as st
import numpy as np
import wave


@st.cache_resource
def load_model():
    return WhisperModel(
        "base",
        device="cpu",
        compute_type="int8"
    )


def transcribe_audio(audio_path):
    model = load_model()

    # Read WAV audio directly instead of using PyAV
    with wave.open(str(audio_path), "rb") as audio_file:
        frames = audio_file.readframes(
            audio_file.getnframes()
        )

    # Convert audio into a NumPy array
    audio = np.frombuffer(
        frames, dtype=np.int16
    ).astype(np.float32) / 32768.0

    segments, info = model.transcribe(
        audio,
        beam_size=5,
        vad_filter=True
    )

    transcript = []

    for segment in segments:
        transcript.append({
            "start": segment.start,
            "end": segment.end,
            "text": segment.text.strip()
        })

    return transcript, info.language