import os
import requests
import subprocess
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()

BASE_URL = "https://api.elevenlabs.io/v1"


def get_headers():
    api_key = os.getenv("ELEVENLABS_API_KEY")

    if not api_key:
        raise ValueError("ElevenLabs API key is missing.")

    return {"xi-api-key": api_key}


def extract_voice_sample(
    audio_path, speaker, speakers, temp_dir
):
    sample_path = Path(temp_dir) / f"{speaker}_sample.wav"

    # Collect the audio belonging to this speaker
    turns = [
        turn for turn in speakers
        if turn["speaker"] == speaker
    ]

    if not turns:
        raise ValueError(f"No audio found for {speaker}")

    filters = []

    for i, turn in enumerate(turns):
        filters.append(
            f"[0:a]atrim=start={turn['start']}:"
            f"end={turn['end']},"
            f"asetpts=PTS-STARTPTS[a{i}]"
        )

    inputs = "".join(
        f"[a{i}]" for i in range(len(turns))
    )

    filters.append(
        f"{inputs}concat=n={len(turns)}:v=0:a=1[out]"
    )

    subprocess.run([
        "ffmpeg", "-y",
        "-i", str(audio_path),
        "-filter_complex", ";".join(filters),
        "-map", "[out]",
        "-t", "60",
        str(sample_path)
    ], check=True, capture_output=True)

    return sample_path


def clone_voice(sample_path, speaker):

    with open(sample_path, "rb") as audio_file:

        response = requests.post(
            f"{BASE_URL}/voices/add",
            headers=get_headers(),
            data={
                "name": f"DubAI_{speaker}",
                "description": "Authorized DubAI voice sample"
            },
            files={
                "files": (
                    sample_path.name,
                    audio_file,
                    "audio/wav"
                )
            },
            timeout=120
        )

    if not response.ok:
        raise RuntimeError(
            f"Voice cloning failed: {response.text}"
        )

    return response.json()["voice_id"]


def generate_speech(text, voice_id, output_path):

    response = requests.post(
        f"{BASE_URL}/text-to-speech/{voice_id}",
        headers={
            **get_headers(),
            "Content-Type": "application/json"
        },
        json={
            "text": text,
            "model_id": "eleven_multilingual_v2",
            "voice_settings": {
                "stability": 0.5,
                "similarity_boost": 0.8
            }
        },
        timeout=120
    )

    if not response.ok:
        raise RuntimeError(
            f"Speech generation failed: {response.text}"
        )

    Path(output_path).write_bytes(response.content)

    return output_path


def delete_voice(voice_id):

    response = requests.delete(
        f"{BASE_URL}/voices/{voice_id}",
        headers=get_headers(),
        timeout=30
    )

    return response.ok