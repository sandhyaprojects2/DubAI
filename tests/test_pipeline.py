"""Exercise adapter call order and cloned-voice cleanup with mock modules."""
from pathlib import Path
import tempfile
import types
import unittest
from unittest.mock import Mock, patch
from dubai_pipeline import run_dubbing

def fake_modules():
    segments=[{"start":0.0,"end":2.0,"text":"Hello"}]
    turns=[{"start":0.0,"end":2.0,"speaker":"SPEAKER_00"}]
    assigned=[{**segments[0],"speaker":"SPEAKER_00"}]
    translated=[{**assigned[0],"translated_text":"Hola"}]
    def output(_video,_audio,path):
        Path(path).write_bytes(b"mock mp4")
        return path
    modules={
      "audio_utils":types.SimpleNamespace(extract_audio=Mock()),
      "transcription":types.SimpleNamespace(transcribe_audio=Mock(return_value=(segments,"en"))),
      "translation":types.SimpleNamespace(translate_segments=Mock(return_value=translated)),
      "diarization":types.SimpleNamespace(identify_speakers=Mock(return_value=turns),assign_speakers=Mock(return_value=assigned)),
      "voice_cloning":types.SimpleNamespace(extract_voice_sample=Mock(return_value=Path("sample.wav")),clone_voice=Mock(return_value="voice1"),generate_speech=Mock(),delete_voice=Mock(return_value=True)),
      "video_utils":types.SimpleNamespace(get_duration=Mock(return_value=4.0),build_dubbed_audio=Mock(return_value=Path("dub.wav")),create_dubbed_video=Mock(side_effect=output))}
    return modules

class PipelineTest(unittest.TestCase):
    def test_success(self):
        modules=fake_modules()
        with tempfile.TemporaryDirectory() as d,patch.dict("sys.modules",modules):
            stages=[]
            result=run_dubbing(Path(d)/"clip.mp4","es","auto",d,lambda n,m:stages.append(n))
            self.assertEqual(result["source_language"],"en")
            self.assertEqual(result["speaker_count"],1)
            self.assertEqual(result["segments"][0]["text"],"Hello")
            self.assertEqual(result["segments"][0]["translated_text"],"Hola")
            self.assertNotIn("audio_path",result["segments"][0])
            self.assertTrue((Path(d)/"dubbed_video.mp4").is_file())
            self.assertEqual(stages,sorted(stages))
            modules["voice_cloning"].delete_voice.assert_called_once_with("voice1")
            modules["translation"].translate_segments.assert_called_once()
    def test_voice_cleanup_after_failure(self):
        modules=fake_modules()
        modules["voice_cloning"].generate_speech.side_effect=RuntimeError("Mock upstream failure")
        with tempfile.TemporaryDirectory() as d,patch.dict("sys.modules",modules):
            with self.assertRaises(RuntimeError):
                run_dubbing(Path(d)/"clip.mp4","es","auto",d,lambda n,m:None)
            modules["voice_cloning"].delete_voice.assert_called_once_with("voice1")
    def test_duration_limit_prevents_processing(self):
        modules=fake_modules()
        modules["video_utils"].get_duration.return_value=61
        with tempfile.TemporaryDirectory() as d,patch.dict("sys.modules",modules):
            with self.assertRaises(ValueError):
                run_dubbing(Path(d)/"clip.mp4","es","auto",d,lambda n,m:None)
            modules["voice_cloning"].clone_voice.assert_not_called()

if __name__=="__main__":unittest.main()
