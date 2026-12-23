import subprocess


def extract_audio(video_path, audio_path):
    command = [
        "ffmpeg",
        "-y",
        "-i", str(video_path),
        "-vn",
        "-acodec", "pcm_s16le",
        "-ar", "16000",
        "-ac", "1",
        str(audio_path)
    ]

    subprocess.run(
        command,
        check=True,
        capture_output=True
    )

    return audio_path