"""An adapter around the original DubAI processing modules."""

from pathlib import Path
import math
import logging

logger = logging.getLogger(__name__)


def run_dubbing(video_path, target, source, work_dir, update):
    # Lazy imports let the API start without loading AI models; preserve the
    # existing local implementations, model settings and credentials.
    from audio_utils import extract_audio
    from transcription import transcribe_audio
    from translation import translate_segments
    from diarization import identify_speakers, assign_speakers
    from voice_cloning import extract_voice_sample, clone_voice, generate_speech, delete_voice
    from video_utils import get_duration, build_dubbed_audio, create_dubbed_video

    work_dir = Path(work_dir)
    audio_path = work_dir / "audio.wav"
    output_path = work_dir / "dubbed_video.mp4"
    voice_ids = {}
    cleanup_failed = False
    try:
        update(5, "Validating video")
        duration = get_duration(video_path)
        if not math.isfinite(duration) or duration <= 0:
            raise ValueError("The video duration could not be determined.")
        if duration > 60:
            raise ValueError("Please upload a video no longer than 60 seconds.")

        update(10, "Extracting audio")
        extract_audio(video_path, audio_path)

        update(22, "Transcribing dialogue")
        segments, detected = transcribe_audio(audio_path)
        segments = [segment for segment in segments if segment.get("text", "").strip()]
        if not segments:
            raise ValueError("No speech detected in this video.")
        if source != "auto" and source != detected:
            raise ValueError(
                f"Whisper detected {detected.upper()}, but {source.upper()} was selected. "
                "Choose Auto-detect or select the detected language."
            )

        update(38, "Identifying speakers")
        speakers = identify_speakers(audio_path)
        segments = assign_speakers(segments, speakers)

        update(52, "Translating dialogue")
        translated = translate_segments(segments, target, detected)
        unique_speakers = sorted({segment["speaker"] for segment in translated})
        if not unique_speakers or "UNKNOWN" in unique_speakers:
            raise ValueError("Some dialogue could not be assigned to a speaker.")

        for i, speaker in enumerate(unique_speakers):
            update(60 + int(10 * i / len(unique_speakers)),
                   f"Cloning authorized voice {i + 1} of {len(unique_speakers)}")
            sample = extract_voice_sample(audio_path, speaker, speakers, work_dir)
            voice_ids[speaker] = clone_voice(sample, speaker)

        for i, segment in enumerate(translated):
            update(70 + int(19 * i / len(translated)),
                   f"Generating speech {i + 1} of {len(translated)}")
            # The original ElevenLabs integration returns MP3.
            speech_path = work_dir / f"speech_{i}.mp3"
            generate_speech(segment["translated_text"], voice_ids[segment["speaker"]], speech_path)
            segment["audio_path"] = speech_path

        update(90, "Synchronizing translated audio")
        dubbed_audio = build_dubbed_audio(translated, video_path, work_dir)
        update(95, "Exporting dubbed video")
        create_dubbed_video(video_path, dubbed_audio, output_path)
        if not output_path.is_file() or output_path.stat().st_size == 0:
            raise RuntimeError("The dubbing pipeline did not produce an MP4.")
        result = {"source_language": detected, "target_language": target,
                  "speaker_count": len(unique_speakers), "duration": duration,
                  "segments": [
                      {"start": float(segment["start"]),
                       "end": float(segment["end"]),
                       "speaker": str(segment["speaker"]),
                       "text": str(segment["text"]),
                       "translated_text": str(segment["translated_text"])}
                      for segment in translated
                  ]}
        update(98, "Cleaning up temporary voice clones")
    finally:
        for voice_id in voice_ids.values():
            try:
                if not delete_voice(voice_id):
                    cleanup_failed = True
            except Exception:
                cleanup_failed = True
                logger.warning("Temporary ElevenLabs voice cleanup failed.", exc_info=True)
        if cleanup_failed:
            logger.warning("Check the ElevenLabs dashboard for temporary cloned voices.")
    if cleanup_failed:
        result["warning"] = "A temporary voice could not be deleted. Check your ElevenLabs dashboard."
    return result
