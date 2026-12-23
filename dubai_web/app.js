'use strict';

const $ = id => document.getElementById(id);
let selectedFile = null;
let fileURL = '';
let busy = false;
let backendReady = false;
let languages = {};
let jobId = null;
let pollTimer = null;

function status(message, isError = false) {
  $('status').textContent = message;
  $('status').classList.toggle('error', isError);
}
function updateControls() {
  $('dubBtn').disabled = !backendReady || !selectedFile || !$('consent').checked || busy;
  $('dubBtn').textContent = busy ? 'Dubbing…' : 'Dub video';
  ['fileInput','browseBtn','removeFile','sourceLanguage','targetLanguage','consent'].forEach(id => $(id).disabled = busy);
}
function resetResult() {
  $('resultVideo').pause();
  $('resultVideo').removeAttribute('src');
  $('resultVideo').load();
  $('resultPane').hidden = true;
  $('downloadVideo').removeAttribute('href');
  $('resultWarning').hidden = true;
  $('transcriptPane').hidden = true;
  $('transcriptRows').replaceChildren();
  $('progressBox').hidden = true;
}
function clearVideo() {
  const video = $('video');
  video.pause();
  video.removeAttribute('src');
  video.load();
  if (fileURL) URL.revokeObjectURL(fileURL);
  fileURL = '';
  video.hidden = true;
}
function loadFile(file) {
  if (!file || busy) return;
  if (!/\.(mp4|mov|webm|m4v|avi|mkv)$/i.test(file.name)) {
    status('Choose MP4, MOV, AVI, MKV or WebM.', true); return;
  }
  if (file.size > 200 * 1024 * 1024 || !file.size) {
    status('Choose a nonempty video under 200 MB.', true); return;
  }
  resetResult(); clearVideo();
  selectedFile = file;
  fileURL = URL.createObjectURL(file);
  $('video').src = fileURL;
  $('video').hidden = false;
  $('uploadEmpty').hidden = true;
  $('removeFile').hidden = false;
  $('fileName').textContent = file.name + ' · ' + (file.size / 1048576).toFixed(1) + ' MB';
  $('consent').checked = false;
  status('Video ready. Choose a language and confirm speaker permission.');
  updateControls();
}
function fillLanguages(options) {
  const oldSource = $('sourceLanguage').value || 'auto';
  const oldTarget = $('targetLanguage').value || 'es';
  for (const id of ['sourceLanguage','targetLanguage']) {
    const control = $(id);
    control.replaceChildren();
    if (id === 'sourceLanguage') control.add(new Option('Auto-detect', 'auto'));
    for (const [code,name] of Object.entries(options)) control.add(new Option(name,code));
    control.value = id === 'sourceLanguage' ? (oldSource in options ? oldSource : 'auto') : (oldTarget in options ? oldTarget : 'es');
  }
}
async function getConfig() {
  try {
    const response = await fetch('/api/config', {cache:'no-store'});
    if (!response.ok) throw new Error('API unavailable');
    const data = await response.json();
    backendReady = data.ready;
    languages = data.languages;
    fillLanguages(languages);
    $('backendState').textContent = backendReady ? 'Backend connected' : 'Setup required';
    $('backendState').classList.toggle('ready',backendReady);
    $('backendState').classList.toggle('error',!backendReady);
    $('backendNote').hidden = backendReady;
    $('backendNote').textContent = data.issues.join(' ');
  } catch {
    backendReady = false;
    $('backendState').textContent = 'Backend offline';
    $('backendState').classList.add('error');
    $('backendNote').hidden = false;
    $('backendNote').textContent = 'Start the Python server using python dubai_server.py, then refresh this page.';
  }
  updateControls();
}
function showProgress(value,message) {
  $('progressBox').hidden = false;
  $('progress').value = value;
  $('percent').textContent = value + '%';
  $('stage').textContent = message;
}
async function errorText(response) {
  try {
    const body = await response.json();
    if (typeof body.detail === 'string') return body.detail;
  } catch {}
  return 'The server returned an error (' + response.status + ').';
}
function timestamp(seconds) {
  const value = Math.max(0, Number(seconds) || 0);
  const minutes = String(Math.floor(value / 60)).padStart(2, '0');
  const remainder = (value % 60).toFixed(1).padStart(4, '0');
  return minutes + ':' + remainder;
}
function renderTranscript(result) {
  const rows = $('transcriptRows');
  rows.replaceChildren();
  const segments = Array.isArray(result.segments) ? result.segments : [];
  if (!segments.length) {
    $('transcriptPane').hidden = true;
    return;
  }
  const speakers = new Map();
  $('originalHeader').textContent = 'Original · ' + (languages[result.source_language] || result.source_language);
  $('translatedHeader').textContent = 'Translation · ' + (languages[result.target_language] || result.target_language);
  for (const segment of segments) {
    if (!speakers.has(segment.speaker)) speakers.set(segment.speaker, speakers.size + 1);
    const tr = document.createElement('tr');
    const speakerCell = document.createElement('th');
    speakerCell.scope = 'row';
    const speakerName = document.createElement('span');
    speakerName.className = 'speaker-name';
    speakerName.textContent = 'Speaker ' + speakers.get(segment.speaker);
    const time = document.createElement('span');
    time.className = 'segment-time';
    time.textContent = timestamp(segment.start) + ' – ' + timestamp(segment.end);
    speakerCell.append(speakerName, time);
    const original = document.createElement('td');
    original.textContent = segment.text;
    original.dir = 'auto';
    const translation = document.createElement('td');
    translation.className = 'translated-text';
    translation.textContent = segment.translated_text;
    translation.dir = 'auto';
    tr.append(speakerCell, original, translation);
    rows.append(tr);
  }
  $('transcriptPane').hidden = false;
}
function finish() {
  busy = false;
  jobId = null;
  clearTimeout(pollTimer);
  updateControls();
}
async function pollJob(failures = 0) {
  if (!busy || !jobId) return;
  try {
    const response = await fetch('/api/jobs/' + encodeURIComponent(jobId), {cache:'no-store'});
    if (!response.ok) {
      if (response.status === 404) {
        status(await errorText(response),true); finish(); return;
      }
      throw new Error(await errorText(response));
    }
    const job = await response.json();
    showProgress(job.progress,job.message);
    if (job.state === 'failed') {
      status(job.message,true); finish(); return;
    }
    if (job.state === 'completed') {
      $('resultVideo').src = job.video_url;
      $('downloadVideo').href = job.download_url;
      $('resultMeta').textContent = (languages[job.result.source_language] || job.result.source_language) +
          ' → ' + (languages[job.result.target_language] || job.result.target_language) +
          ' · ' + job.result.speaker_count + ' speaker(s) · ' + job.result.duration.toFixed(1) + ' seconds';
      if (job.result.warning) {
        $('resultWarning').textContent = job.result.warning;
        $('resultWarning').hidden = false;
      }
      renderTranscript(job.result);
      $('resultPane').hidden = false;
      status('Dubbing complete. Preview or download your dubbed MP4 below.');
      finish();
      $('resultPane').scrollIntoView({behavior:matchMedia('(prefers-reduced-motion: reduce)').matches?'instant':'smooth',block:'start'});
      return;
    }
    status('Processing your video… Keep the Python server running.');
    pollTimer = setTimeout(()=>pollJob(0),1100);
  } catch (error) {
    if (failures < 10) {
      status('Connection interrupted. Reconnecting…',true);
      pollTimer = setTimeout(()=>pollJob(failures+1),2500);
    } else {
      status('Connection lost. The server may still be processing; check your terminal before submitting another job.',true);
      finish();
    }
  }
}
async function submit() {
  if (!backendReady || busy || !selectedFile || !$('consent').checked) return;
  resetResult();
  busy = true; updateControls();
  showProgress(0,'Uploading video');
  status('Uploading your video to the local server…');
  const body = new FormData();
  body.append('video', selectedFile);
  body.append('source',$('sourceLanguage').value);
  body.append('target',$('targetLanguage').value);
  body.append('consent',String($('consent').checked));
  try {
    const response = await fetch('/api/dub',{method:'POST',headers:{'X-DubAI-Local':'1'},body});
    if (!response.ok) throw new Error(await errorText(response));
    const data = await response.json();
    jobId = data.job_id;
    pollJob();
  } catch(error) {
    status(error.message,true);
    $('progressBox').hidden = true;
    finish();
  }
}
$('browseBtn').addEventListener('click', () => $('fileInput').click());
$('fileInput').addEventListener('change', e => {loadFile(e.target.files[0]); e.target.value='';});
$('video').addEventListener('error', () => {if(fileURL) status('Browser preview is unavailable for this codec. The backend can still try processing it.',true);});
$('video').addEventListener('loadedmetadata',()=>{if($('video').duration>60)status('This clip exceeds 60 seconds. Trim it before dubbing.',true);});
for(const event of ['dragover','dragenter']) $('dropZone').addEventListener(event,event=>{event.preventDefault();if(!busy)$('dropZone').classList.add('dragover');});
$('dropZone').addEventListener('dragleave', () => $('dropZone').classList.remove('dragover'));
$('dropZone').addEventListener('drop', e => {e.preventDefault();$('dropZone').classList.remove('dragover');loadFile(e.dataTransfer.files[0]);});
$('removeFile').addEventListener('click',()=>{if(busy)return;resetResult();clearVideo();selectedFile=null;$('uploadEmpty').hidden=false;$('removeFile').hidden=true;$('fileName').textContent='No file selected';$('consent').checked=false;status('Upload a video to get started.');updateControls();});
$('consent').addEventListener('change',updateControls);
$('dubBtn').addEventListener('click',submit);
getConfig();
if (window.gsap && !matchMedia('(prefers-reduced-motion: reduce)').matches) {
  gsap.from('.studio-heading', {opacity:0,y:8,duration:.35,ease:'power1.out'});
  gsap.from('.studio', {opacity:0,y:12,duration:.45,delay:.08,ease:'power1.out'});
}
