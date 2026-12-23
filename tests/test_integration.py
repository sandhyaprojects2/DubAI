"""API tests: no models, credentials, network requests, or voice cloning."""
import sys
import time
from pathlib import Path
import unittest
from unittest.mock import patch
from fastapi.testclient import TestClient
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import dubai_server as server

def fake_pipeline(path, target, source, directory, update):
    assert Path(path).read_bytes() == b"example-video"
    update(50,"Testing")
    (Path(directory)/"dubbed_video.mp4").write_bytes(b"test-mp4-content")
    return {"source_language":"en","target_language":target,"speaker_count":1,"duration":5.0,"segments":[{"start":0.0,"end":2.0,"speaker":"SPEAKER_00","text":"Hello","translated_text":"Hola"}]}

def failed_pipeline(*args):
    raise ValueError("No speech detected in this video.")

class APITest(unittest.TestCase):
    def setUp(self):
        self.client=TestClient(server.app)
        self.headers={"X-DubAI-Local":"1"}
        with server.lock:
            server.jobs.clear()
    def submit(self, **changes):
        fields={"source":"auto","target":"es","consent":"true"}
        fields.update(changes)
        return self.client.post("/api/dub",headers=self.headers,
                                files={"video":("test.mp4",b"example-video","video/mp4")},data=fields)
    def await_job(self,job_id):
        for _ in range(100):
            result=self.client.get("/api/jobs/"+job_id)
            self.assertEqual(result.status_code,200)
            job=result.json()
            if job["state"] in ("completed","failed"):
                time.sleep(.02)
                return job
            time.sleep(.01)
        self.fail("Job timed out")
    def test_frontend(self):
        self.assertEqual(self.client.get("/").status_code,200)
        self.assertIn("Dub video",self.client.get("/").text)
        self.assertNotIn("Localized script",self.client.get("/").text)
        self.assertEqual(self.client.get("/app.js").status_code,200)
    def test_setup(self):
        with patch.object(server,"setup_issues",return_value=["Missing credentials"]):
            self.assertFalse(self.client.get("/api/config").json()["ready"])
            self.assertEqual(self.submit().status_code,503)
    def test_consent_and_language(self):
        with patch.object(server,"setup_issues",return_value=[]):
            self.assertEqual(self.submit(consent="false").status_code,400)
            self.assertEqual(self.submit(target="invalid").status_code,400)
            self.assertEqual(self.client.post("/api/dub",files={"video":("a.mp4",b"file")},
                data={"target":"es","consent":"true"}).status_code,403)
    def test_upload_progress_and_output(self):
        with patch.object(server,"setup_issues",return_value=[]),patch.object(server,"run_dubbing",fake_pipeline):
            response=self.submit()
            self.assertEqual(response.status_code,202,response.text)
            job=self.await_job(response.json()["job_id"])
            self.assertEqual(job["state"],"completed",job)
            self.assertEqual(job["progress"],100)
            self.assertEqual(job["result"]["segments"][0]["text"],"Hello")
            self.assertEqual(job["result"]["segments"][0]["translated_text"],"Hola")
            self.assertEqual(self.client.get(job["video_url"]).content,b"test-mp4-content")
            download=self.client.get(job["download_url"])
            self.assertIn("attachment",download.headers["content-disposition"])
            self.assertEqual(self.client.get(job["video_url"],headers={"Range":"bytes=0-3"}).status_code,206)
    def test_failure(self):
        with patch.object(server,"setup_issues",return_value=[]),patch.object(server,"run_dubbing",failed_pipeline):
            response=self.submit()
            self.assertEqual(response.status_code,202)
            job=self.await_job(response.json()["job_id"])
            self.assertEqual(job["state"],"failed")
            self.assertIn("No speech",job["message"])

if __name__=="__main__": unittest.main()
