import os
import wave
import torch
import numpy as np
import streamlit as st

from dotenv import load_dotenv
from pyannote.audio import Pipeline

load_dotenv()


@st.cache_resource
def load_diarization_model():

    token = os.getenv("HF_TOKEN")

    if not token:
        raise ValueError("Hugging Face token is missing.")

    pipeline = Pipeline.from_pretrained(
        "pyannote/speaker-diarization-community-1",
        token=token
    )

    pipeline.to(torch.device("cpu"))

    return pipeline


def identify_speakers(audio_path):

    pipeline = load_diarization_model()

    with wave.open(str(audio_path), "rb") as audio_file:
        sample_rate = audio_file.getframerate()
        frames = audio_file.readframes(
            audio_file.getnframes()
        )

    audio = np.frombuffer(
        frames, dtype=np.int16
    ).astype(np.float32) / 32768.0

    waveform = torch.from_numpy(audio).unsqueeze(0)

    result = pipeline({
        "waveform": waveform,
        "sample_rate": sample_rate
    })

    speakers = []

    for turn, speaker in result.exclusive_speaker_diarization:

        speakers.append({
            "start": turn.start,
            "end": turn.end,
            "speaker": speaker
        })

    return speakers


def assign_speakers(segments, speakers):

    for segment in segments:

        best_overlap = 0
        assigned_speaker = "UNKNOWN"

        for speaker in speakers:

            overlap = max(
                0,
                min(segment["end"], speaker["end"])
                - max(segment["start"], speaker["start"])
            )

            if overlap > best_overlap:
                best_overlap = overlap
                assigned_speaker = speaker["speaker"]

        segment["speaker"] = assigned_speaker

    return segments