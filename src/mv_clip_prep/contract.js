/* MV plans and placed projects. Shared by the offline UI and Node tests. */
export const FORMAT = 'mv-video-plan/1';
export const PROJECT = 'mv-colab-project/1';
export const REFERENCE_FORMAT = 'mv-video-plan/2';
export const REFERENCE_PROJECT = 'mv-colab-project/2';
export function mediaFolder(kind) {
  return {image:'images',audio:'audio',reference:'references'}[kind];
}
export function leaf(s) {
  return typeof s === 'string' && s.length > 0 && s.length <= 180 &&
    !/[<>:"/\\|?*\x00-\x1f]/.test(s) && !/[. ]$/.test(s) &&
    !/^(\.|\.\.|con|prn|aux|nul|com[1-9]|lpt[1-9])(?:\.|$)/i.test(s);
}
export function validate(p, project = false) {
  const fail = s => { throw new Error('JSON: ' + s); };
  const str = s => typeof s === 'string' && s.trim().length > 0;
  const id = s => typeof s === 'string' && /^[A-Za-z0-9][A-Za-z0-9_-]{0,79}$/.test(s);
  const num = n => typeof n === 'number' && Number.isFinite(n);
  const v2 = p?.format === (project ? REFERENCE_PROJECT : REFERENCE_FORMAT);
  if (!v2 && p?.format !== (project ? PROJECT : FORMAT)) fail('format');
  if (!id(p.project_id) || !str(p.title) || p.title.length > 180) fail('project_id / title');
  if (!['landscape','portrait','square'].includes(p.shape) || !num(p.song_duration) || p.song_duration <= 0) fail('shape / song_duration');
  if (!Array.isArray(p.assets) || !p.assets.length || p.assets.length > 1000 || !Array.isArray(p.cuts) || !p.cuts.length || p.cuts.length > 1000) fail('assets / cuts');
  const assets = new Map();
  for (const a of p.assets) {
    if (!a || !id(a.id) || assets.has(a.id) || !(a.kind==='image'||a.kind==='audio'||(v2&&a.kind==='reference')) || !(a.filename === null || leaf(a.filename))) fail('asset');
    if (a.filename && !accepts(a.kind, a.filename)) fail(a.id + ': extension');
    if (a.filename_hint != null && (a.filename !== null || !leaf(a.filename_hint) || !accepts(a.kind, a.filename_hint))) fail(a.id + ': filename_hint');
    if (project && !(a.path === null && a.bytes === null)) {
      const parts = typeof a.path === 'string' ? a.path.split('/') : [];
      if (parts.length !== 2 || parts[0] !== mediaFolder(a.kind) || !leaf(parts[1]) || !accepts(a.kind, parts[1]) || !Number.isSafeInteger(a.bytes) || a.bytes <= 0) fail(a.id + ': path / bytes');
    }
    assets.set(a.id, a);
  }
  if (p.audio_id !== null && assets.get(p.audio_id)?.kind !== 'audio') fail('audio_id');
  let cursor = 0; const cuts = new Set(), references = new Set();
  let seenCutin = false;
  for (const c of p.cuts) {
    if (!c || !id(c.id) || cuts.has(c.id) || !['main','cutin'].includes(c.kind) || !str(c.label) || typeof c.section !== 'string') fail('cut');
    cuts.add(c.id);
    if (!['i2v','flf2v'].includes(c.mode) || !['file','none'].includes(c.audio_mode) || !str(c.prompt) || c.prompt.length > 12000) fail(c.id + ': mode / prompt');
    if (!num(c.seconds) || c.seconds < 1 || c.seconds > 30) fail(c.id + ': seconds');
    if (assets.get(c.start_image)?.kind !== 'image' || (c.mode === 'flf2v' ? assets.get(c.end_image)?.kind !== 'image' : c.end_image !== null)) fail(c.id + ': images');
    if (Object.hasOwn(c,'reference_image') !== v2) fail(c.id + ': reference_image / format');
    if (v2 && c.reference_image !== null) {
      if (assets.get(c.reference_image)?.kind !== 'reference') fail(c.id + ': reference_image');
      references.add(c.reference_image);
    }
    if (v2 && /\bpic1\b/i.test(c.prompt)) fail(c.id + ': prompt (pic1)');
    if (c.audio_mode === 'file' && p.audio_id === null) fail(c.id + ': audio');
    if (c.kind === 'main') {
      if ((v2 && seenCutin) || !num(c.start) || !num(c.end) || Math.abs(c.start - cursor) > .001 || Math.abs(c.end - c.start - c.seconds) > .001) fail(c.id + ': timeline');
      cursor = c.end;
    } else {
      seenCutin = true;
      if (c.start !== null || c.end !== null || c.audio_mode !== 'none' || (v2 && c.section!=='')) fail(c.id + ': cutin');
    }
  }
  for (const a of assets.values()) if (a.kind==='reference' && !references.has(a.id)) fail(a.id + ': unused reference');
  if (Math.abs(cursor - p.song_duration) > .001) fail('song coverage');
  return p;
}
export function accepts(kind, name) { return (kind === 'audio' ? /\.(wav|mp3|flac|m4a|ogg)$/i : /\.(png|jpe?g|webp)$/i).test(name); }
export function needed(p, c) { return [c.start_image, c.end_image, c.reference_image, c.audio_mode === 'file' ? p.audio_id : null].filter(Boolean); }
export function ready(p, c, matched) { return needed(p,c).every(id => matched.has(id)); }
