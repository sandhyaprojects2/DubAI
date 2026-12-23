import subprocess
from pathlib import Path
from pydub import AudioSegment


def get_duration(file_path):

    result = subprocess.run([
        "ffprobe",
        "-v", "error",
        "-show_entries", "format=duration",
        "-of", "default=noprint_wrappers=1:nokey=1",
        str(file_path)
    ], capture_output=True, text=True, check=True)

    return float(result.stdout.strip())


def fit_audio_duration(
    input_path, output_path, target_duration
):

    original_duration = get_duration(input_path)

    speed = original_duration / max(
        target_duration, 0.1
    )

    filters = []

    while speed > 2:
        filters.append("atempo=2.0")
        speed /= 2

    while speed < 0.5:
        filters.append("atempo=0.5")
        speed /= 0.5

    filters.append(f"atempo={speed:.6f}")

    subprocess.run([
        "ffmpeg", "-y",
        "-i", str(input_path),
        "-af", ",".join(filters),
        str(output_path)
    ], check=True, capture_output=True)

    return output_path


def build_dubbed_audio(
    segments, video_path, temp_dir
):

    duration = get_duration(video_path)

    final_audio = AudioSegment.silent(
        duration=int(duration * 1000),
        frame_rate=44100
    )

    for i, segment in enumerate(segments):

        target_duration = (
            segment["end"] - segment["start"]
        )

        fitted_path = Path(temp_dir) / f"fitted_{i}.wav"

        fit_audio_duration(
            segment["audio_path"],
            fitted_path,
            target_duration
        )

        speech = AudioSegment.from_wav(fitted_path)

        speech = speech[:int(target_duration * 1000)]

        final_audio = final_audio.overlay(
            speech,
            position=int(segment["start"] * 1000)
        )

    output_path = Path(temp_dir) / "dubbed_audio.wav"

    final_audio.export(output_path, format="wav")

    return output_path


def create_dubbed_video(
    video_path, audio_path, output_path
):

    subprocess.run([
        "ffmpeg", "-y",
        "-i", str(video_path),
        "-i", str(audio_path),
        "-map", "0:v:0",
        "-map", "1:a:0",
        "-c:v", "libx264",
        "-preset", "fast",
        "-pix_fmt", "yuv420p",
        "-c:a", "aac",
        "-movflags", "+faststart",
        "-shortest",
        str(output_path)
    ], check=True, capture_output=True)

    return output_path