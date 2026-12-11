// A read-only player. Only the current cut's two images and the shared song are opened.
export function createSequencePreview(panel, sourceFor, t) {
  const find = selector => panel.querySelector(selector);
  const screen = find('.sequence-screen');
  const play = find('#sequence-play');
  const seek = find('#sequence-seek');
  const time = find('#sequence-time');
  const caption = find('#sequence-cut');
  const audioNote = find('#sequence-audio');
  const layers = [...panel.querySelectorAll('.sequence-frame')].map(node => ({
    node, image:node.querySelector('img'), message:node.querySelector('span')
  }));
  let project, cuts = [], cut, position = 0;
  let track, playing = false, animation, clockOrigin = 0, playAttempt = 0;

  function clearLayer(layer) {
    layer.handle = null;
    layer.id = null;
    layer.image.onload = layer.image.onerror = null;
    layer.image.removeAttribute('src');
    layer.image.hidden = true;
    if (layer.url) URL.revokeObjectURL(layer.url);
    layer.url = null;
  }

  async function showImage(layer, id) {
    const handle = id && sourceFor(id);
    layer.message.textContent = id ? t('missingFrame') + ' · ' + id : '';
    if (layer.id === id && layer.handle === handle) return;
    clearLayer(layer);
    layer.id = id;
    layer.handle = handle;
    if (!handle) return;
    try {
      const file = await handle.getFile();
      if (layer.handle !== handle || layer.id !== id || layer.url) return;
      layer.url = URL.createObjectURL(file);
      layer.image.onload = () => { layer.image.hidden = false; };
      layer.image.onerror = () => { layer.image.hidden = true; };
      layer.image.src = layer.url;
    } catch { /* Keep the missing-frame label visible. */ }
  }

  function updateCut() {
    cut = cuts.find(item => position < item.end) || cuts[cuts.length - 1];
    caption.textContent = [cut.id, cut.section, cut.label].filter(Boolean).join(' · ');
    void showImage(layers[0], cut.start_image);
    void showImage(layers[1], cut.end_image);
  }

  function stamp(seconds) {
    const tenths = Math.floor(seconds * 10);
    return Math.floor(tenths / 600) + ':' + String(Math.floor(tenths / 10) % 60).padStart(2,'0') + '.' + tenths % 10;
  }

  function draw() {
    if (!cut || position < cut.start || position >= cut.end) updateCut();
    const width = Math.min(1, (cut.end - cut.start) / 2);
    const midpoint = (cut.start + cut.end) / 2;
    const mix = cut.end_image ? Math.min(1, Math.max(0, (position - midpoint) / width + 0.5)) : 0;
    layers[1].node.style.opacity = String(mix);
    seek.value = String(position);
    const label = stamp(position) + ' / ' + stamp(project.song_duration);
    if (time.textContent !== label) {
      time.textContent = label;
      seek.setAttribute('aria-valuetext', label);
    }
  }

  function controls() {
    play.textContent = t(playing ? 'pause' : 'playback');
    play.disabled = Boolean(track && !track.ready && !track.failed);
    audioNote.textContent = !track ? t('silentPreview') : track.failed ? t('audioFailed') : '';
  }

  function pause() {
    playing = false;
    playAttempt++;
    cancelAnimationFrame(animation);
    track?.audio.pause();
    controls();
  }

  function tick() {
    if (!playing) return;
    const audio = track?.audio;
    if (audio && !track.failed && !audio.paused && !audio.ended) {
      position = audio.currentTime;
      clockOrigin = performance.now() - position * 1000;
    } else {
      position = (performance.now() - clockOrigin) / 1000;
    }
    position = Math.min(project.song_duration, position);
    draw();
    if (position >= project.song_duration) pause();
    else animation = requestAnimationFrame(tick);
  }

  function start() {
    if (position >= project.song_duration) position = 0;
    const attempt = ++playAttempt;
    clockOrigin = performance.now() - position * 1000;
    playing = true;
    if (track?.ready && !track.failed && position < track.audio.duration) {
      track.audio.currentTime = position;
      track.audio.play().catch(error => {
        if (attempt !== playAttempt) return;
        if (error.name === 'NotAllowedError') pause();
        else { track.failed = true; controls(); }
      });
    }
    controls();
    tick();
  }

  function clearTrack() {
    if (!track) return;
    const {audio, url} = track;
    track = null;
    audio.onloadedmetadata = audio.onerror = null;
    audio.pause();
    audio.removeAttribute('src');
    audio.load();
    if (url) URL.revokeObjectURL(url);
  }

  async function useTrack(handle) {
    const audio = new Audio();
    const current = track = {handle, audio};
    audio.preload = 'metadata';
    audio.onloadedmetadata = () => { current.ready = true; controls(); };
    audio.onerror = () => { current.failed = true; controls(); };
    try {
      const file = await handle.getFile();
      if (track !== current) return;
      current.url = URL.createObjectURL(file);
      audio.src = current.url;
    } catch {
      if (track === current) { current.failed = true; controls(); }
    }
  }

  play.onclick = () => playing ? pause() : start();
  seek.oninput = () => {
    const resume = playing;
    pause();
    position = Number(seek.value);
    draw();
    if (resume && position < project.song_duration) start();
  };

  function sync(next) {
    if (next !== project) {
      pause();
      clearTrack();
      layers.forEach(clearLayer);
      project = next;
      position = 0;
      cut = null;
      cuts = next?.cuts.filter(item => item.kind === 'main') || [];
    }
    panel.hidden = !cuts.length;
    if (panel.hidden) return;
    screen.dataset.shape = project.shape;
    seek.max = String(project.song_duration);
    const handle = sourceFor(project.audio_id);
    if (handle !== track?.handle) {
      pause();
      clearTrack();
      if (handle) void useTrack(handle);
    }
    updateCut();
    draw();
    controls();
  }
  return {sync, pause};
}
