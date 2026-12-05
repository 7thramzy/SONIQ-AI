'use client';
import { useRef, useState } from 'react';

const API = process.env.NEXT_PUBLIC_SONIQ_API_URL || '/api';
type Project = { id: string; name: string; created_at?: string };
type Asset = { id: string; project_id?: string; filename: string; content_type?: string; size_bytes: number; created_at?: string };
type Job = { id: string; asset_id: string; kind?: string; status: string; result_json?: string | null; error?: string | null; created_at?: string; updated_at?: string };
type StemAsset = { id: string; filename: string; size_bytes: number; url: string };
type MixPlan = { id: string; project_id: string; name: string; source_asset_id: string; stems: { asset_id: string; gain_db: number; muted: boolean }[]; peak_target_dbfs: number | null; created_at: string; updated_at: string };
type MixResult = { output_asset_id?: string; output_filename?: string; stem_asset_ids?: string[]; duration_seconds?: number; format?: string };
type AnalysisFeatures = {
  f0_contour_times_seconds?: number[];
  f0_contour_hz?: (number | null)[];
  f0_voiced_ratio?: number | null;
  quarter_tone_frame_ratio?: number | null;
  glide_frame_ratio?: number | null;
  vibrato_rate_hz?: number | null;
  vibrato_extent_cents?: number | null;
  vocal_phrases?: { index: number; start_seconds: number; end_seconds: number; duration_seconds: number; median_f0_hz: number; min_f0_hz: number; max_f0_hz: number; voiced_frames: number }[];
  pitch_event_candidates?: { index: number; start_seconds: number; end_seconds: number; duration_seconds: number; median_f0_hz: number; pitch_spread_cents: number; median_slope_cents_per_second: number; frames: number }[];
  waveform_times_seconds?: number[];
  waveform_rms?: number[];
  f0_min_hz?: number | null;
  f0_max_hz?: number | null;
  f0_median_hz?: number | null;
  tempo_bpm?: number | null;
  duration_seconds?: number;
};
type AnalysisPayload = { features?: AnalysisFeatures };

function readAnalysis(job: Job | null): AnalysisFeatures | null {
  if (!job?.result_json) return null;
  try {
    return (JSON.parse(job.result_json) as AnalysisPayload).features ?? null;
  } catch {
    return null;
  }
}

function pitchPath(features: AnalysisFeatures): string {
  const times = features.f0_contour_times_seconds ?? [];
  const values = features.f0_contour_hz ?? [];
  const points = times.map((time, index) => ({ time, hz: values[index] }))
    .filter((point): point is { time: number; hz: number } =>
      Number.isFinite(point.time) && typeof point.hz === 'number' && Number.isFinite(point.hz) && point.hz > 0);
  if (points.length < 2) return '';
  const minTime = times[0] ?? 0;
  const maxTime = times[times.length - 1] ?? minTime + 1;
  const rawMinHz = Math.min(...points.map(point => point.hz));
  const rawMaxHz = Math.max(...points.map(point => point.hz));
  const minHz = rawMinHz === rawMaxHz ? rawMinHz - 0.5 : rawMinHz;
  const maxHz = rawMinHz === rawMaxHz ? rawMaxHz + 0.5 : rawMaxHz;
  const timeSpan = Math.max(maxTime - minTime, 0.001);
  const hzSpan = Math.max(maxHz - minHz, 1);
  let path = '';
  let drawing = false;
  times.forEach((time, index) => {
    const hz = values[index];
    if (typeof hz !== 'number' || !Number.isFinite(hz) || hz <= 0) {
      drawing = false;
      return;
    }
    const x = 12 + ((time - minTime) / timeSpan) * 876;
    const y = 164 - ((hz - minHz) / hzSpan) * 148;
    path += `${drawing ? ' L' : ' M'} ${x.toFixed(2)} ${y.toFixed(2)}`;
    drawing = true;
  });
  return path;
}

function waveformPath(features: AnalysisFeatures): string {
  const times = features.waveform_times_seconds ?? [];
  const values = features.waveform_rms ?? [];
  if (times.length < 2 || values.length !== times.length) return '';
  const peak = Math.max(...values, 1e-9);
  const start = times[0] ?? 0;
  const span = Math.max((times[times.length - 1] ?? start) - start, 0.001);
  return times.map((time, index) => {
    const x = 12 + ((time - start) / span) * 876;
    const amplitude = Math.max(0, Math.min(1, (values[index] ?? 0) / peak));
    const halfHeight = amplitude * 34;
    return `M ${x.toFixed(2)} 45 L ${x.toFixed(2)} ${(45 - halfHeight).toFixed(2)} M ${x.toFixed(2)} 45 L ${x.toFixed(2)} ${(45 + halfHeight).toFixed(2)}`;
  }).join(' ');
}

export default function Home() {
  const [name, setName] = useState('مشروعي الصوتي');
  const [apiKey, setApiKey] = useState('');
  const [project, setProject] = useState<Project | null>(null);
  const [projects, setProjects] = useState<Project[]>([]);
  const [projectNameDraft, setProjectNameDraft] = useState('');
  const [loadingProjects, setLoadingProjects] = useState(false);
  const [assets, setAssets] = useState<Asset[]>([]);
  const [mixPlans, setMixPlans] = useState<MixPlan[]>([]);
  const [mixPlanName, setMixPlanName] = useState('المزيج الرئيسي');
  const [selectedMixPlanId, setSelectedMixPlanId] = useState('');
  const [asset, setAsset] = useState<Asset | null>(null);
  const [job, setJob] = useState<Job | null>(null);
  const [processingJob, setProcessingJob] = useState<Job | null>(null);
  const [separationJob, setSeparationJob] = useState<Job | null>(null);
  const [mixdownJob, setMixdownJob] = useState<Job | null>(null);
  const [projectJobs, setProjectJobs] = useState<Job[]>([]);
  const [mixdownAudioUrl, setMixdownAudioUrl] = useState<string | null>(null);
  const [stemAssets, setStemAssets] = useState<StemAsset[]>([]);
  const stemPlayers = useRef<Record<string, HTMLAudioElement | null>>({});
  const [stemsPlaying, setStemsPlaying] = useState(false);
  const [stemLevels, setStemLevels] = useState<Record<string, number>>({});
  const [mutedStemIds, setMutedStemIds] = useState<string[]>([]);
  const [soloStemId, setSoloStemId] = useState<string | null>(null);
  const [processedAudioUrl, setProcessedAudioUrl] = useState<string | null>(null);
  const [previewVersion, setPreviewVersion] = useState<'original' | 'processed' | 'mixdown'>('original');
  const [highpassHz, setHighpassHz] = useState('80');
  const [thresholdDb, setThresholdDb] = useState('-18');
  const [compressorRatio, setCompressorRatio] = useState('2.5');
  const [peakTargetDbfs, setPeakTargetDbfs] = useState('-1');
  const [file, setFile] = useState<File | null>(null);
  const [audioUrl, setAudioUrl] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const analysis = readAnalysis(job);
  const contour = analysis ? pitchPath(analysis) : '';
  const waveform = analysis ? waveformPath(analysis) : '';

  async function call(path: string, init: RequestInit = {}) {
    const headers = new Headers(init.headers);
    if (apiKey) headers.set('Authorization', 'Bearer ' + apiKey);
    const response = await fetch(API + path, { ...init, headers });
    if (!response.ok) throw new Error((await response.text()) || ('HTTP ' + response.status));
    return response.json();
  }

  function releaseWorkspaceMedia() {
    [audioUrl, processedAudioUrl, mixdownAudioUrl].forEach(url => {
      if (url) URL.revokeObjectURL(url);
    });
    stemAssets.forEach(item => URL.revokeObjectURL(item.url));
    Object.values(stemPlayers.current).forEach(player => player?.pause());
    stemPlayers.current = {};
    setStemsPlaying(false);
    setAudioUrl(null);
    setProcessedAudioUrl(null);
    setMixdownAudioUrl(null);
    setStemAssets([]);
    setStemLevels({});
    setMutedStemIds([]);
    setSoloStemId(null);
    setPreviewVersion('original');
    setAsset(null);
    setJob(null);
    setProcessingJob(null);
    setSeparationJob(null);
    setMixdownJob(null);
    setFile(null);
  }

  async function loadProjects() {
    setLoadingProjects(true);
    setError('');
    try {
      const items = await call('/v1/projects') as Project[];
      setProjects(items);
    } catch (e) { setError(String(e)); }
    finally { setLoadingProjects(false); }
  }

  async function refreshProjectData() {
    if (!project) return;
    try {
      const [assetItems, jobItems, planItems] = await Promise.all([
        call('/v1/projects/' + project.id + '/assets') as Promise<Asset[]>,
        call('/v1/projects/' + project.id + '/jobs') as Promise<Job[]>,
        call('/v1/projects/' + project.id + '/mix-plans') as Promise<MixPlan[]>,
      ]);
      setAssets(assetItems);
      setProjectJobs(jobItems);
      setMixPlans(planItems);
    } catch (e) { setError(String(e)); }
  }

  async function restoreSeparatedStems(sourceAssetId: string, projectId: string, jobs: Job[]) {
    const separation = jobs.find(item =>
      item.asset_id === sourceAssetId && item.kind === 'source_separation' && item.status === 'completed'
    );
    if (!separation?.result_json) return;
    const parsed = JSON.parse(separation.result_json) as {
      stems?: { asset_id?: string; filename?: string; size_bytes?: number }[];
    };
    const registered = (parsed.stems || []).filter(stem => stem.asset_id && stem.filename);
    const headers = new Headers();
    if (apiKey) headers.set('Authorization', 'Bearer ' + apiKey);
    const loaded: StemAsset[] = [];
    try {
      for (const stem of registered) {
        const response = await fetch(API + '/v1/projects/' + projectId + '/assets/' + stem.asset_id + '/content', { headers });
        if (!response.ok) throw new Error('تعذّر استعادة المسار ' + stem.filename + ': ' + response.status);
        loaded.push({
          id: stem.asset_id as string,
          filename: stem.filename as string,
          size_bytes: stem.size_bytes || 0,
          url: URL.createObjectURL(await response.blob()),
        });
      }
    } catch (error) {
      loaded.forEach(item => URL.revokeObjectURL(item.url));
      throw error;
    }
    setSeparationJob(separation);
    setStemAssets(loaded);
    setStemLevels(Object.fromEntries(loaded.map(stem => [stem.id, 1])));
    setMutedStemIds([]);
    setSoloStemId(null);
  }

  async function loadAsset(nextAsset: Asset, projectId = project?.id, jobs = projectJobs) {
    if (!projectId) return;
    [audioUrl, processedAudioUrl, mixdownAudioUrl].forEach(url => {
      if (url) URL.revokeObjectURL(url);
    });
    stemAssets.forEach(item => URL.revokeObjectURL(item.url));
    Object.values(stemPlayers.current).forEach(player => player?.pause());
    stemPlayers.current = {};
    setStemsPlaying(false);
    setAudioUrl(null);
    setProcessedAudioUrl(null);
    setMixdownAudioUrl(null);
    setStemAssets([]);
    setStemLevels({});
    setMutedStemIds([]);
    setSoloStemId(null);
    setPreviewVersion('original');
    setAsset(nextAsset);
    setJob(null);
    setProcessingJob(null);
    setSeparationJob(null);
    setMixdownJob(null);
    const headers = new Headers();
    if (apiKey) headers.set('Authorization', 'Bearer ' + apiKey);
    const response = await fetch(API + '/v1/projects/' + projectId + '/assets/' + nextAsset.id + '/content', { headers });
    if (!response.ok) throw new Error('تعذّر تحميل معاينة الملف: ' + response.status);
    setAudioUrl(URL.createObjectURL(await response.blob()));
    const latestAnalysis = jobs.find(item =>
      item.asset_id === nextAsset.id && item.kind === 'audio_analysis' && item.status === 'completed'
    );
    if (latestAnalysis) setJob(latestAnalysis);
    await restoreSeparatedStems(nextAsset.id, projectId, jobs);
  }

  async function activateProject(selected: Project) {
    releaseWorkspaceMedia();
    setProject(selected);
    setProjectNameDraft(selected.name);
    setError('');
    const [assetItems, jobItems, planItems] = await Promise.all([
      call('/v1/projects/' + selected.id + '/assets') as Promise<Asset[]>,
      call('/v1/projects/' + selected.id + '/jobs') as Promise<Job[]>,
      call('/v1/projects/' + selected.id + '/mix-plans') as Promise<MixPlan[]>,
    ]);
    setAssets(assetItems);
    setProjectJobs(jobItems);
    setMixPlans(planItems);
    setSelectedMixPlanId('');
    if (assetItems.length) {
      await loadAsset(assetItems[0], selected.id, jobItems);
    }
  }

  async function openProject(projectId: string) {
    const selected = projects.find(item => item.id === projectId);
    if (!selected) return;
    setBusy(true);
    try { await activateProject(selected); }
    catch (e) { setError(String(e)); }
    finally { setBusy(false); }
  }

  async function renameProject() {
    if (!project || !projectNameDraft.trim()) return;
    setBusy(true); setError('');
    try {
      const updated = await call('/v1/projects/' + project.id, {
        method: 'PATCH',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ name: projectNameDraft }),
      }) as Project;
      setProject(updated);
      setProjectNameDraft(updated.name);
      setProjects(previous => previous.map(item => item.id === updated.id ? updated : item));
    } catch (e) { setError(String(e)); }
    finally { setBusy(false); }
  }

  async function deleteProject() {
    if (!project || !window.confirm('سيتم حذف المشروع وجميع ملفاته ونتائج المعالجة نهائيًا. هل تريد المتابعة؟')) return;
    setBusy(true); setError('');
    try {
      await call('/v1/projects/' + project.id, { method: 'DELETE' });
      releaseWorkspaceMedia();
      setProject(null);
      setProjectNameDraft('');
      setAssets([]);
      setProjectJobs([]);
      setMixPlans([]);
      setSelectedMixPlanId('');
      await loadProjects();
    } catch (e) { setError(String(e)); }
    finally { setBusy(false); }
  }

  async function createProject() {
    setBusy(true); setError('');
    try {
      const p = await call('/v1/projects', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ name }),
      }) as Project;
      setProjects(previous => [p, ...previous.filter(item => item.id !== p.id)]);
      await activateProject(p);
    } catch (e) { setError(String(e)); }
    finally { setBusy(false); }
  }

  async function upload() {
    if (!project || !file) return;
    setBusy(true); setError('');
    try {
      let a: Asset;
      const authHeaders = new Headers();
      if (apiKey) authHeaders.set('Authorization', 'Bearer ' + apiKey);
      authHeaders.set('Content-Type', 'application/json');
      const intentResponse = await fetch(API + '/v1/projects/' + project.id + '/assets/upload-intents', {
        method: 'POST',
        headers: authHeaders,
        body: JSON.stringify({ filename: file.name, content_type: file.type || 'application/octet-stream', size_bytes: file.size }),
      });
      if (intentResponse.status === 409) {
        const data = new FormData(); data.append('file', file);
        a = await call('/v1/projects/' + project.id + '/assets', { method: 'POST', body: data });
      } else {
        if (!intentResponse.ok) throw new Error((await intentResponse.text()) || ('HTTP ' + intentResponse.status));
        const intent = await intentResponse.json() as { upload_id: string; upload_url: string; headers: Record<string, string> };
        const uploaded = await fetch(intent.upload_url, { method: 'PUT', headers: intent.headers, body: file });
        if (!uploaded.ok) throw new Error('تعذّر رفع الملف مباشرة إلى التخزين: ' + uploaded.status);
        a = await call('/v1/projects/' + project.id + '/assets/finalize', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ upload_id: intent.upload_id, size_bytes: file.size, filename: file.name, content_type: file.type || 'application/octet-stream' }),
        });
      }
      setAsset(a);
      setAssets(previous => [a, ...previous.filter(item => item.id !== a.id)]);
      setJob(null); setProcessingJob(null); setSeparationJob(null); setMixdownJob(null);
      setMixdownAudioUrl(previous => { if (previous) URL.revokeObjectURL(previous); return null; });
      stemAssets.forEach(item => URL.revokeObjectURL(item.url));
      setStemAssets([]);
      setStemLevels({});
      setMutedStemIds([]);
      setSoloStemId(null);
      setProcessedAudioUrl(previous => { if (previous) URL.revokeObjectURL(previous); return null; });
      const headers = new Headers();
      if (apiKey) headers.set('Authorization', 'Bearer ' + apiKey);
      const preview = await fetch(API + '/v1/projects/' + project.id + '/assets/' + a.id + '/content', { headers });
      if (!preview.ok) throw new Error('تم رفع الملف، لكن تعذّر تحميل معاينة التشغيل: ' + preview.status);
      const blobUrl = URL.createObjectURL(await preview.blob());
      setAudioUrl(previous => { if (previous) URL.revokeObjectURL(previous); return blobUrl; });
    } catch (e) { setError(String(e)); }
    finally { setBusy(false); }
  }

  async function analyze() {
    if (!project || !asset) return;
    setBusy(true); setError('');
    try {
      const j = await call('/v1/projects/' + project.id + '/assets/' + asset.id + '/analyze', { method: 'POST' });
      setJob(j);
      const timer = setInterval(async () => {
        try {
          const next = await call('/v1/jobs/' + j.id);
          setJob(next);
          if (['completed', 'failed'].includes(next.status)) {
            clearInterval(timer);
            void refreshProjectData();
          }
        } catch (e) { clearInterval(timer); setError(String(e)); }
      }, 2500);
    } catch (e) { setError(String(e)); }
    finally { setBusy(false); }
  }

  async function separateAudio() {
    if (!project || !asset) return;
    setBusy(true); setError('');
    try {
      const queued = await call('/v1/projects/' + project.id + '/assets/' + asset.id + '/separate', { method: 'POST' });
      setSeparationJob(queued);
      const timer = setInterval(async () => {
        try {
          const next = await call('/v1/jobs/' + queued.id);
          setSeparationJob(next);
          if (next.status === 'completed') {
            clearInterval(timer);
            const result = JSON.parse(next.result_json || '{}') as { stems?: { asset_id?: string; filename?: string; size_bytes?: number }[] };
            const registered = (result.stems || []).filter(stem => stem.asset_id && stem.filename);
            const headers = new Headers();
            if (apiKey) headers.set('Authorization', 'Bearer ' + apiKey);
            const loaded = await Promise.all(registered.map(async stem => {
              const response = await fetch(API + '/v1/projects/' + project.id + '/assets/' + stem.asset_id + '/content', { headers });
              if (!response.ok) throw new Error('تعذّر تحميل المسار ' + stem.filename + ': ' + response.status);
              return {
                id: stem.asset_id as string,
                filename: stem.filename as string,
                size_bytes: stem.size_bytes || 0,
                url: URL.createObjectURL(await response.blob()),
              };
            }));
            stemAssets.forEach(item => URL.revokeObjectURL(item.url));
            setStemAssets(loaded);
            setStemLevels(Object.fromEntries(loaded.map(stem => [stem.id, 1])));
            setMutedStemIds([]);
            setSoloStemId(null);
            void refreshProjectData();
          } else if (next.status === 'failed') {
            clearInterval(timer);
          }
        } catch (e) { clearInterval(timer); setError(String(e)); }
      }, 2500);
    } catch (e) { setError(String(e)); }
    finally { setBusy(false); }
  }

  function buildMixPayload() {
    if (!asset) throw new Error('حدد ملف المصدر أولًا.');
    const stems = stemAssets.map(stem => {
      const level = stemLevels[stem.id] ?? 1;
      const isMuted = mutedStemIds.includes(stem.id) || (soloStemId !== null && soloStemId !== stem.id) || level <= 0;
      return {
        asset_id: stem.id,
        gain_db: level > 0 ? Math.max(-60, Math.min(12, 20 * Math.log10(level))) : -60,
        muted: isMuted,
      };
    });
    if (stems.length < 2 || stems.every(stem => stem.muted)) {
      throw new Error('يجب توفير مسارين على الأقل وإبقاء مسار واحد مسموعًا.');
    }
    return { source_asset_id: asset.id, stems, peak_target_dbfs: -1 };
  }

  async function saveMixPlan() {
    if (!project || !asset) return;
    setBusy(true); setError('');
    try {
      const payload = { name: mixPlanName, ...buildMixPayload() };
      const saved = await call('/v1/projects/' + project.id + '/mix-plans', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      }) as MixPlan;
      setMixPlans(previous => [saved, ...previous]);
      setSelectedMixPlanId(saved.id);
    } catch (e) { setError(String(e)); }
    finally { setBusy(false); }
  }

  async function updateMixPlan() {
    if (!project || !asset || !selectedMixPlanId) return;
    const selected = mixPlans.find(plan => plan.id === selectedMixPlanId);
    if (!selected || selected.source_asset_id !== asset.id) {
      setError('لا يمكن تحديث الخطة من ملف مصدر مختلف. افتح ملف المصدر المرتبط بها أولًا.');
      return;
    }
    setBusy(true); setError('');
    try {
      const payload = { name: mixPlanName, ...buildMixPayload() };
      const updated = await call('/v1/projects/' + project.id + '/mix-plans/' + selectedMixPlanId, {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      }) as MixPlan;
      setMixPlans(previous => previous.map(plan => plan.id === updated.id ? updated : plan));
      setMixPlanName(updated.name);
    } catch (e) { setError(String(e)); }
    finally { setBusy(false); }
  }

  async function applyMixPlan() {
    const plan = mixPlans.find(item => item.id === selectedMixPlanId);
    if (!plan || !asset) return;
    if (plan.source_asset_id !== asset.id) {
      setError('هذه الخطة محفوظة لملف مصدر آخر. افتح ملف المصدر المطابق أولًا.');
      return;
    }
    const available = new Set(stemAssets.map(stem => stem.id));
    if (plan.stems.some(stem => !available.has(stem.asset_id))) {
      setError('بعض المسارات المحفوظة غير متاحة حاليًا. أعد فصل الملف أو راجع سجل النسخ.');
      return;
    }
    const planById = new Map(plan.stems.map(stem => [stem.asset_id, stem]));
    setStemLevels(Object.fromEntries(stemAssets.map(stem => {
      const saved = planById.get(stem.id);
      return [stem.id, saved ? Math.max(0, Math.min(1, Math.pow(10, saved.gain_db / 20))) : 0];
    })));
    setMutedStemIds(stemAssets.filter(stem => {
      const saved = planById.get(stem.id);
      return !saved || saved.muted;
    }).map(stem => stem.id));
    setSoloStemId(null);
    setError('');
  }

  async function deleteMixPlan() {
    if (!project || !selectedMixPlanId) return;
    setBusy(true); setError('');
    try {
      await call('/v1/projects/' + project.id + '/mix-plans/' + selectedMixPlanId, { method: 'DELETE' });
      setMixPlans(previous => previous.filter(item => item.id !== selectedMixPlanId));
      setSelectedMixPlanId('');
    } catch (e) { setError(String(e)); }
    finally { setBusy(false); }
  }

  async function toggleSyncedStemPlayback() {
    const players = stemAssets.map(stem => stemPlayers.current[stem.id]).filter(
      (player): player is HTMLAudioElement => Boolean(player)
    );
    if (!players.length) return;
    if (stemsPlaying) {
      players.forEach(player => player.pause());
      setStemsPlaying(false);
      return;
    }
    const startAt = Number.isFinite(players[0].currentTime) ? players[0].currentTime : 0;
    players.forEach(player => {
      player.pause();
      try { player.currentTime = startAt; } catch { /* metadata may still be loading */ }
    });
    try {
      await Promise.all(players.map(player => player.play()));
      setStemsPlaying(true);
    } catch {
      players.forEach(player => player.pause());
      setStemsPlaying(false);
      setError('تعذّر تشغيل جميع المسارات معًا. جرّب الضغط مرة أخرى بعد تحميلها.');
    }
  }

  async function createMixdown() {
    if (!project || !asset || stemAssets.length < 2) return;
    setBusy(true); setError('');
    try {
      const payload = buildMixPayload();
      const queued = await call('/v1/projects/' + project.id + '/mixdowns', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      });
      setMixdownJob(queued);
      const timer = setInterval(async () => {
        try {
          const next = await call('/v1/jobs/' + queued.id);
          setMixdownJob(next);
          if (next.status === 'completed') {
            clearInterval(timer);
            const result = JSON.parse(next.result_json || '{}') as MixResult;
            if (!result.output_asset_id) throw new Error('اكتملت مهمة المزج دون معرّف ملف الناتج.');
            const headers = new Headers();
            if (apiKey) headers.set('Authorization', 'Bearer ' + apiKey);
            const response = await fetch(API + '/v1/projects/' + project.id + '/assets/' + result.output_asset_id + '/content', { headers });
            if (!response.ok) throw new Error('تعذّر تحميل ملف المزيج: ' + response.status);
            const nextUrl = URL.createObjectURL(await response.blob());
            setMixdownAudioUrl(previous => { if (previous) URL.revokeObjectURL(previous); return nextUrl; });
            setPreviewVersion('mixdown');
            void refreshProjectData();
          } else if (next.status === 'failed') {
            clearInterval(timer);
          }
        } catch (e) { clearInterval(timer); setError(String(e)); }
      }, 2000);
    } catch (e) { setError(String(e)); }
    finally { setBusy(false); }
  }

  async function processAudio() {
    if (!project || !asset) return;
    setBusy(true); setError('');
    try {
      const payload = {
        highpass_hz: highpassHz.trim() ? Number(highpassHz) : null,
        compressor_threshold_db: thresholdDb.trim() ? Number(thresholdDb) : null,
        compressor_ratio: Number(compressorRatio),
        peak_target_dbfs: peakTargetDbfs.trim() ? Number(peakTargetDbfs) : null,
      };
      const queued = await call('/v1/projects/' + project.id + '/assets/' + asset.id + '/process', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      });
      setProcessingJob(queued);
      const timer = setInterval(async () => {
        try {
          const next = await call('/v1/jobs/' + queued.id);
          setProcessingJob(next);
          if (next.status === 'completed') {
            clearInterval(timer);
            const result = JSON.parse(next.result_json || '{}') as { output_asset_id?: string };
            if (!result.output_asset_id) throw new Error('اكتملت المهمة دون معرّف ملف الناتج.');
            const headers = new Headers();
            if (apiKey) headers.set('Authorization', 'Bearer ' + apiKey);
            const response = await fetch(API + '/v1/projects/' + project.id + '/assets/' + result.output_asset_id + '/content', { headers });
            if (!response.ok) throw new Error('تعذّر تحميل الملف المعالج: ' + response.status);
            const nextUrl = URL.createObjectURL(await response.blob());
            setProcessedAudioUrl(previous => { if (previous) URL.revokeObjectURL(previous); return nextUrl; });
            setPreviewVersion('processed');
            void refreshProjectData();
          } else if (next.status === 'failed') {
            clearInterval(timer);
          }
        } catch (e) { clearInterval(timer); setError(String(e)); }
      }, 2000);
    } catch (e) { setError(String(e)); }
    finally { setBusy(false); }
  }

  return <main className="shell">
    <header className="top"><div className="brand">SONIQ <span style={{ color: '#a78bfa' }}>AI</span></div><span className="status">نسخة تأسيسية · Cloud-first</span></header>
    <section className="hero"><p className="muted">استوديو هندسة صوتية بالذكاء الاصطناعي</p><h1>صوتك، بإمكانات استوديو ذكي.</h1><p className="muted">مساحة عربية لتحليل الملفات الصوتية وتجهيز مسار عمل احترافي للمزج والمعالجة.</p></section>
    <section className="panel"><h2>مفتاح الوصول (اختياري)</h2><input className="field" type="password" autoComplete="off" value={apiKey} onChange={e => setApiKey(e.target.value)} placeholder="Bearer API key إذا كان مفعّلًا" aria-label="مفتاح API" /><p className="muted">يبقى في ذاكرة الصفحة الحالية فقط. هذا المفتاح المشترك للتطوير، وليس نظام حسابات أو مصادقة إنتاجية.</p></section>
    <section className="panel project-management">
      <h2>١. إدارة المشاريع</h2>
      <div className="row">
        <input className="field" value={name} onChange={e => setName(e.target.value)} aria-label="اسم المشروع الجديد" placeholder="اسم المشروع الجديد" />
        <button className="btn" onClick={createProject} disabled={busy || !name.trim()}>إنشاء مشروع</button>
      </div>
      <div className="row project-picker">
        <select className="field" aria-label="اختر مشروعًا سابقًا" value={project?.id || ''} onChange={e => void openProject(e.target.value)} disabled={busy}>
          <option value="">اختر مشروعًا محفوظًا</option>
          {projects.map(item => <option key={item.id} value={item.id}>{item.name}</option>)}
        </select>
        <button className="btn" type="button" onClick={loadProjects} disabled={busy || loadingProjects}>{loadingProjects ? 'جارٍ التحديث…' : 'تحديث قائمة المشاريع'}</button>
      </div>
      {project && <div className="project-active">
        <p className="muted">المشروع النشط: {project.name} · {project.id}</p>
        <div className="row">
          <input className="field" value={projectNameDraft} onChange={e => setProjectNameDraft(e.target.value)} aria-label="اسم المشروع الحالي" />
          <button className="btn" type="button" onClick={renameProject} disabled={busy || !projectNameDraft.trim() || projectNameDraft.trim() === project.name}>حفظ الاسم</button>
          <button className="btn danger-btn" type="button" onClick={deleteProject} disabled={busy}>حذف المشروع</button>
        </div>
      </div>}
    </section>
    {project && <section className="panel asset-library">
      <div className="row section-heading">
        <h2>٢. ملفات المشروع</h2>
        <button className="btn" type="button" onClick={refreshProjectData} disabled={busy}>تحديث الملفات والسجل</button>
      </div>
      {assets.length ? <div className="asset-list">
        {assets.map(item => <button key={item.id} type="button" className={asset?.id === item.id ? 'asset-choice selected' : 'asset-choice'} onClick={() => void loadAsset(item, project.id)} disabled={busy}>
          <span className="asset-choice-meta"><strong>{item.filename}</strong><small>{(item.size_bytes / 1024 / 1024).toFixed(2)} MB{item.created_at ? ' · ' + new Date(item.created_at).toLocaleString('ar') : ''}</small></span>
        </button>)}
      </div> : <p className="muted">لا توجد ملفات بعد. ارفع ملفًا صوتيًا لإضافته إلى هذا المشروع.</p>}
    </section>}
    {project && <section className="panel job-history">
      <h2>سجل عمليات المشروع</h2>
      {projectJobs.length ? <ol>{projectJobs.map(item => <li key={item.id}><strong>{item.kind}</strong><span className="status">{item.status}</span><span>{new Date(item.created_at || Date.now()).toLocaleString('ar')}</span>{item.error && <span className="error">{item.error}</span>}</li>)}</ol> : <p className="muted">لم تُنفّذ عمليات في هذا المشروع بعد.</p>}
    </section>}
    <section className="panel"><h2>٢. ارفع ملفًا صوتيًا</h2><div className="drop"><input type="file" accept=".wav,.mp3,.flac,.m4a,.aac,.ogg,.opus,audio/*" onChange={e => setFile(e.target.files?.[0] || null)} /><p className="muted">WAV · MP3 · FLAC · M4A · AAC · OGG</p><button className="btn" onClick={upload} disabled={busy || !project || !file}>رفع الملف</button></div>{asset && <p className="muted">{asset.filename} · {(asset.size_bytes / 1024 / 1024).toFixed(2)} MB</p>}</section>
    {asset && audioUrl && <section className="panel audio-timeline">
      <h2>معاينة الصوت والمسار الزمني</h2>
      <p className="muted">استمع إلى الملف الأصلي وراجع مواضع المقاطع والمناطق النغمية بعد اكتمال التحليل. لا يتم تعديل الملف الأصلي.</p>
      {processedAudioUrl || mixdownAudioUrl ? <div className="ab-preview">
        <div className="ab-switch" role="group" aria-label="اختيار إصدار المعاينة">
          <button type="button" className={previewVersion === 'original' ? 'btn ab-button active' : 'btn ab-button'} onClick={() => setPreviewVersion('original')}>A · الأصل</button>
          {processedAudioUrl && <button type="button" className={previewVersion === 'processed' ? 'btn ab-button active' : 'btn ab-button'} onClick={() => setPreviewVersion('processed')}>B · المعالجة</button>}
          {mixdownAudioUrl && <button type="button" className={previewVersion === 'mixdown' ? 'btn ab-button active' : 'btn ab-button'} onClick={() => setPreviewVersion('mixdown')}>C · المزيج</button>}
        </div>
        <p className="muted">{previewVersion === 'original' ? 'تستمع الآن إلى الملف الأصلي دون أي تعديل.' : previewVersion === 'processed' ? 'تستمع الآن إلى النسخة المعالجة؛ الملف الأصلي محفوظ.' : 'تستمع الآن إلى ملف المزيج النهائي؛ المسارات الأصلية محفوظة.'}</p>
        <audio key={previewVersion} controls preload="metadata" src={previewVersion === 'original' ? (audioUrl || undefined) : previewVersion === 'processed' ? (processedAudioUrl || audioUrl || undefined) : (mixdownAudioUrl || audioUrl || undefined)} />
      </div> : <audio controls preload="metadata" src={audioUrl} />}
      <a className="download-link" href={audioUrl} download={asset.filename}>تنزيل الملف المحدد</a>
      {analysis && <div className="waveform-preview">
        <h3>الموجة الصوتية</h3>
        {waveform ? <svg className="waveform-chart" viewBox="0 0 900 90" role="img" aria-label="غلاف شدة الصوت عبر الزمن">
          <path d="M12 45 H888" className="chart-grid" />
          <path d={waveform} className="waveform-line" />
        </svg> : <p className="muted">لا تتوفر بيانات الموجة.</p>}
      </div>}
      {analysis && <div className="timeline-lanes">
        <div className="timeline-lane"><strong>المقاطع الصوتية</strong><div className="timeline-track">
          {analysis.vocal_phrases?.map(item => <span key={item.index} className="timeline-marker phrase-marker" title={'المقطع ' + item.index} style={{left: ((item.start_seconds / (analysis.duration_seconds || 1)) * 100) + '%', width: (Math.max(0.5, item.duration_seconds / (analysis.duration_seconds || 1) * 100)) + '%'}} />)}
        </div></div>
        <div className="timeline-lane"><strong>مناطق الاستقرار</strong><div className="timeline-track">
          {analysis.pitch_event_candidates?.map(item => <span key={item.index} className="timeline-marker pitch-marker" title={'منطقة ' + item.index} style={{left: ((item.start_seconds / (analysis.duration_seconds || 1)) * 100) + '%', width: (Math.max(0.5, item.duration_seconds / (analysis.duration_seconds || 1) * 100)) + '%'}} />)}
        </div></div>
        <div className="timeline-axis"><span>00:00</span><span>{(analysis.duration_seconds || 0).toFixed(1)}s</span></div>
      </div>}
    </section>}
    <section className="panel"><h2>٤. تحليل الملف</h2><p className="muted">يفحص الملف ثم يحلل الإيقاع والطيف ومنحنى الطبقة الصوتية المستمر دون إجباره على نغمات متساوية المسافات.</p><button className="btn" onClick={analyze} disabled={busy || !asset}>بدء التحليل</button>
      {job && <div><p><span className="status">{job.status}</span> · Job {job.id}</p>{analysis && <section className="pitch-panel" aria-label="تحليل الطبقة الصوتية">
        <h3>منحنى الطبقة الصوتية (F0)</h3><p className="muted">التردد بالهرتز عبر الزمن · الفجوات تعني أن المتعقّب لم يكتشف صوتًا واضحًا في تلك الإطارات.</p>
        {contour ? <svg className="pitch-chart" viewBox="0 0 900 180" role="img" aria-label="منحنى التردد الأساسي للصوت عبر الزمن"><path d="M12 16 H888 M12 90 H888 M12 164 H888" className="chart-grid" /><path d={contour} className="pitch-line" /></svg> : <p className="muted">لا توجد عينات F0 كافية لعرض المنحنى.</p>}
        <div className="metrics">
          <span>متوسط F0: {analysis.f0_median_hz ? analysis.f0_median_hz.toFixed(1) + ' Hz' : '—'}</span>
          <span>تغطية الصوت: {analysis.f0_voiced_ratio != null ? (analysis.f0_voiced_ratio * 100).toFixed(1) + '%' : '—'}</span>
          <span>إيقاع مقدّر: {analysis.tempo_bpm ? analysis.tempo_bpm.toFixed(1) + ' BPM' : '—'}</span>
          <span>إطارات قريبة من ربع الصوت: {analysis.quarter_tone_frame_ratio != null ? (analysis.quarter_tone_frame_ratio * 100).toFixed(1) + '%' : '—'}</span>
          <span>مؤشر الانزلاق: {analysis.glide_frame_ratio != null ? (analysis.glide_frame_ratio * 100).toFixed(1) + '%' : '—'}</span>
          <span>سرعة الاهتزاز: {analysis.vibrato_rate_hz != null ? analysis.vibrato_rate_hz.toFixed(1) + ' Hz' : '—'}</span>
          <span>مدى الاهتزاز: {analysis.vibrato_extent_cents != null ? analysis.vibrato_extent_cents.toFixed(1) + ' cents' : '—'}</span>
        </div>
        <div className="phrases">
          <h3>مقاطع الأداء الصوتي</h3>
          <p className="muted">تقسيم أولي بحسب استمرارية الصوت المكتشف؛ لا يمثل كلمات أو مقاطع لغوية.</p>
          {analysis.vocal_phrases?.length ? <ol>{analysis.vocal_phrases.map(phrase => <li key={phrase.index}>
            <strong>المقطع {phrase.index}</strong>
            <span>{phrase.start_seconds.toFixed(2)}s – {phrase.end_seconds.toFixed(2)}s</span>
            <span>{phrase.duration_seconds.toFixed(2)}s</span>
            <span>F0 الوسيط {phrase.median_f0_hz.toFixed(1)} Hz</span>
          </li>)}</ol> : <p className="muted">لم يتم اكتشاف مقاطع صوتية مستمرة كافية.</p>}
        </div>
        <div className="phrases">
          <h3>مناطق الاستقرار النغمي المرشّحة</h3>
          <p className="muted">مقاطع ذات تغيّر لحني منخفض نسبيًا حولها النظام إلى مناطق مرشّحة للمراجعة؛ الانتقالات السريعة لا تُحوّل إلى نغمات ثابتة ولا تُعرض كتعرف موسيقي مؤكد.</p>
          {analysis.pitch_event_candidates?.length ? <ol>{analysis.pitch_event_candidates.map(event => <li key={event.index}>
            <strong>منطقة {event.index}</strong>
            <span>{event.start_seconds.toFixed(2)}s – {event.end_seconds.toFixed(2)}s</span>
            <span>{event.duration_seconds.toFixed(2)}s</span>
            <span>F0 الوسيط {event.median_f0_hz.toFixed(1)} Hz</span>
            <span>اتساع تقريبي {event.pitch_spread_cents.toFixed(1)} cents</span>
          </li>)}</ol> : <p className="muted">لم تظهر مناطق استقرار كافية وفق العتبات الحالية.</p>}
        </div>
        <p className="muted">هذه مؤشرات استكشافية وليست تشخيصًا للمقام أو حكمًا على جودة الأداء.</p>
      </section>}{job.result_json && <details><summary>عرض بيانات التحليل الخام</summary><pre className="result">{JSON.stringify(JSON.parse(job.result_json), null, 2)}</pre></details>}{job.error && <p className="error">{job.error}</p>}</div>}
    </section>

    {asset && <section className="panel processing-panel">
      <h2>٥. معالجة صوتية غير إتلافية</h2>
      <p className="muted">راجع الإعدادات ثم اضغط تنفيذ. سيُنشأ ملف WAV جديد بإعداداتك، ويظل الملف الأصلي محفوظًا كما هو. هذه سلسلة تنظيف أولية وليست ماسترنغ تلقائيًا.</p>
      <div className="processing-grid">
        <label>مرشح الترددات المنخفضة (Hz)<input className="field" type="number" min="1" max="20000" value={highpassHz} onChange={e => setHighpassHz(e.target.value)} /></label>
        <label>عتبة الضغط (dBFS)<input className="field" type="number" min="-80" max="-0.1" step="0.5" value={thresholdDb} onChange={e => setThresholdDb(e.target.value)} /></label>
        <label>نسبة الضغط<input className="field" type="number" min="1" max="20" step="0.1" value={compressorRatio} onChange={e => setCompressorRatio(e.target.value)} /></label>
        <label>هدف الذروة (dBFS)<input className="field" type="number" min="-24" max="0" step="0.5" value={peakTargetDbfs} onChange={e => setPeakTargetDbfs(e.target.value)} /></label>
      </div>
      <button className="btn" onClick={processAudio} disabled={busy || !asset}>تنفيذ وإنشاء نسخة جديدة</button>
      {processingJob && <p className="muted">حالة المعالجة: <span className="status">{processingJob.status}</span></p>}
      {processingJob?.error && <p className="error">{processingJob.error}</p>}
      {processedAudioUrl && <div className="processed-preview"><h3>النسخة المعالجة جاهزة</h3><p className="muted">استخدم المقارنة A/B في مشغل المعاينة أعلى الصفحة للتبديل بين الأصل والنسخة الجديدة.</p><a className="download-link" href={processedAudioUrl} download="soniq-processed.wav">تنزيل النسخة المعالجة</a></div>}
    </section>}
    {asset && <section className="panel stem-panel">
      <h2>٦. فصل المسارات وموازنتها</h2>
      <p className="muted">أنشئ مسارات منفصلة عبر عامل الفصل الاختياري. بعد اكتمال المهمة يمكنك الاستماع لكل مسار وضبط مستوى معاينته أو كتمه أو عزله منفردًا. هذه معاينة Stem Mixer أولية، ويمكنك إنشاء مزيج WAV قابل للتنزيل بعد ضبط المسارات.</p>
      <button className="btn" onClick={separateAudio} disabled={busy || !asset}>فصل الصوت إلى مسارات</button>
      {separationJob && <p className="muted">حالة الفصل: <span className="status">{separationJob.status}</span></p>}
      {separationJob?.error && <p className="error">{separationJob.error}</p>}
      {stemAssets.length > 0 && <div className="stem-list">
        {stemAssets.map(stem => {
          const isMuted = mutedStemIds.includes(stem.id);
          const isSoloedOut = soloStemId !== null && soloStemId !== stem.id;
          const volume = isMuted || isSoloedOut ? 0 : (stemLevels[stem.id] ?? 1);
          return <article className="stem-item" key={stem.id}>
            <div className="stem-heading"><strong>{stem.filename}</strong><span>{(stem.size_bytes / 1024 / 1024).toFixed(2)} MB</span></div>
            <audio controls preload="metadata" src={stem.url} ref={element => {
              stemPlayers.current[stem.id] = element;
              if (element) element.volume = volume;
            }} onEnded={() => {
              Object.values(stemPlayers.current).forEach(player => player?.pause());
              setStemsPlaying(false);
            }} />
            <label className="stem-gain">مستوى المعاينة
              <input type="range" min="0" max="1" step="0.01" value={stemLevels[stem.id] ?? 1} onChange={event => setStemLevels(previous => ({ ...previous, [stem.id]: Number(event.target.value) }))} />
              <span>{Math.round((stemLevels[stem.id] ?? 1) * 100)}%</span>
            </label>
            <div className="stem-actions">
              <button type="button" className={isMuted ? 'btn stem-toggle active' : 'btn stem-toggle'} onClick={() => setMutedStemIds(previous => isMuted ? previous.filter(id => id !== stem.id) : [...previous, stem.id])}>{isMuted ? 'إلغاء الكتم' : 'كتم'}</button>
              <button type="button" className={soloStemId === stem.id ? 'btn stem-toggle active' : 'btn stem-toggle'} onClick={() => setSoloStemId(previous => previous === stem.id ? null : stem.id)}>{soloStemId === stem.id ? 'إلغاء العزل' : 'عزل المسار'}</button>
            </div>
          </article>;
        })}
      </div>}
      {stemAssets.length >= 2 && <div className="row synced-playback">
        <button className="btn" type="button" onClick={toggleSyncedStemPlayback}>
          {stemsPlaying ? 'إيقاف تشغيل المسارات معًا' : 'تشغيل المسارات معًا من نفس الموضع'}
        </button>
        <span className="muted">مزامنة تشغيل يدوية للمسارات المتاحة</span>
      </div>}
      {stemAssets.length >= 2 && <div className="mix-plan-panel">
        <h3>خطط المزج المحفوظة</h3>
        <div className="row">
          <input className="field" value={mixPlanName} onChange={event => setMixPlanName(event.target.value)} aria-label="اسم خطة المزج" placeholder="اسم خطة المزج" />
          <button className="btn" type="button" onClick={saveMixPlan} disabled={busy || !mixPlanName.trim()}>حفظ الخطة الحالية</button>
        </div>
        <div className="row">
          <select className="field" value={selectedMixPlanId} onChange={event => {
            const id = event.target.value;
            setSelectedMixPlanId(id);
            const selected = mixPlans.find(plan => plan.id === id);
            if (selected) setMixPlanName(selected.name);
          }} aria-label="اختر خطة مزج محفوظة">
            <option value="">اختر خطة محفوظة</option>
            {mixPlans.map(plan => <option key={plan.id} value={plan.id}>{plan.name}</option>)}
          </select>
          <button className="btn" type="button" onClick={applyMixPlan} disabled={!selectedMixPlanId || busy}>تطبيق الخطة</button>
          <button className="btn" type="button" onClick={updateMixPlan} disabled={!selectedMixPlanId || busy || !mixPlanName.trim()}>تحديث الخطة المحددة</button>
          <button className="btn stem-toggle" type="button" onClick={deleteMixPlan} disabled={!selectedMixPlanId || busy}>حذف الخطة</button>
        </div>
      </div>}
      {stemAssets.length >= 2 && <div className="mixdown-actions">
        <button className="btn" onClick={createMixdown} disabled={busy || stemAssets.length < 2 || stemAssets.every(stem => mutedStemIds.includes(stem.id) || (soloStemId !== null && soloStemId !== stem.id) || (stemLevels[stem.id] ?? 1) <= 0)}>إنشاء المزيج النهائي WAV</button>
        <p className="muted">سيتم تطبيق مستويات المسارات والكتم والعزل الحالية، ثم إنشاء ملف WAV جديد مع سقف ذروة −1 dBFS. هذا مزيج جمع مسارات وليس ماسترنغ نهائيًا.</p>
        {mixdownJob && <p className="muted">حالة المزج: <span className="status">{mixdownJob.status}</span></p>}
        {mixdownJob?.error && <p className="error">{mixdownJob.error}</p>}
        {mixdownAudioUrl && <div className="processed-preview"><h3>المزيج جاهز</h3><audio controls preload="metadata" src={mixdownAudioUrl} /><a className="download-link" href={mixdownAudioUrl} download="soniq-mixdown.wav">تنزيل المزيج WAV</a></div>}
      </div>}
    </section>}
    {error && <p className="error">{error}</p>}<footer className="muted">SONIQ AI · نحافظ على الأصل وننشئ نتائج مستقلة.</footer>
  </main>;
}
