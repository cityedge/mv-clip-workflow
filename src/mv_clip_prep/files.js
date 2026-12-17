import {validate, PROJECT, REFERENCE_PROJECT, REFERENCE_FORMAT, mediaFolder, leaf, accepts} from './contract.js';
export const JSON_LIMIT = 2 * 1024 * 1024;
export async function readJSON(handle) {
  const f = await handle.getFile();
  if (f.size > JSON_LIMIT) throw new Error('JSON exceeds 2 MiB / JSONが大きすぎます');
  return JSON.parse(await f.text());
}
export async function optional(dir, name, kind='file') {
  try { return await (kind === 'file' ? dir.getFileHandle(name) : dir.getDirectoryHandle(name)); }
  catch(e) { if (e.name === 'NotFoundError') return null; throw e; }
}
export async function writeJSON(dir, name, value) {
  const h = await dir.getFileHandle(name, {create:true}), w = await h.createWritable();
  try { await w.write(JSON.stringify(value,null,2)+'\n'); await w.close(); }
  catch(e) { await w.abort().catch(()=>{}); throw e; }
}
const CHUNK = 1024 * 1024;
export async function equalFiles(a,b) {
  if (a.size !== b.size) return false;
  for (let i=0;i<a.size;i+=CHUNK) {
    const x = new Uint8Array(await a.slice(i,i+CHUNK).arrayBuffer());
    const y = new Uint8Array(await b.slice(i,i+CHUNK).arrayBuffer());
    if (x.some((v,j)=>v!==y[j])) return false;
  }
  return true;
}
export async function scanProject(root) {
  const files = new Map(), byName = new Map(), plans = new Map();
  async function visit(directory, prefix) {
    const children = [];
    const media = [];
    let planFile;
    for await (const [name, handle] of directory.entries()) {
      if (prefix && name === 'move-journal.json' && handle.kind === 'file') return;
      if (prefix && name === 'project.json' && handle.kind === 'file' && (await handle.getFile()).size <= JSON_LIMIT) {
        try { if ([PROJECT,REFERENCE_PROJECT].includes((await readJSON(handle))?.format)) return; }
        catch (error) { if (!(error instanceof SyntaxError)) throw error; }
      }
      if (name.startsWith('.')) continue;
      const relative = prefix + name;
      if (handle.kind === 'directory') {
        children.push([handle, relative + '/']);
      } else if (name === 'mv-video-plan.json') {
        planFile = handle;
      } else if (accepts('image', name) || accepts('audio', name)) {
        media.push([relative, handle]);
      }
    }
    if (planFile) plans.set(prefix + planFile.name, planFile);
    for (const [relative, handle] of media) {
      files.set(relative, handle);
      if (!byName.has(handle.name)) byName.set(handle.name, []);
      byName.get(handle.name).push(relative);
    }
    for (const [child, path] of children) await visit(child, path);
  }
  await visit(root, '');
  for (const paths of byName.values()) paths.sort();
  return {files, byName, plans};
}

export async function choosePlan(plans, requestedPath) {
  if (plans.has(requestedPath)) return requestedPath;
  if (!plans.size) return '';
  const paths = [...plans.keys()].sort();
  const first = plans.has('mv-video-plan.json') ? 'mv-video-plan.json' : paths[0];
  if (paths.length === 1) return first;
  const file = await plans.get(first).getFile();
  if (file.size > JSON_LIMIT) return '';
  for (const path of paths) {
    if (path !== first && !await equalFiles(file, await plans.get(path).getFile())) return '';
  }
  return first;
}

export function matchAssets({files, byName}, plan, planPath='') {
  const matched = new Map();
  const suggestions = new Map();
  for (const asset of plan.assets) {
    const name = asset.filename ?? asset.filename_hint;
    if (!name) continue;
    // A legacy filename has no provenance. Keep both interpretations until local files resolve it.
    const confirmed = asset.filename != null && Object.hasOwn(asset, 'filename_hint');
    const base = name.replace(/ ?\([0-9]+\)(?=\.[^.]+$)/, '');
    const exact = byName.get(name);
    const alternate = !confirmed && base !== name && leaf(base) && byName.get(base);
    const paths = [...(exact || []), ...(alternate || [])];
    if (!paths.length) continue;
    if (base !== name && paths.length > 1) {
      // Exact-name candidates come first when both spellings exist in the root.
      const rootPath = paths.find(path => !path.includes('/'));
      if (rootPath) matched.set(asset.id, rootPath);
      suggestions.set(asset.id, {state:'multipleNumbered', paths, rootPath});
      continue;
    }
    const preferred = exact ? name : base;
    const packaged = planPath.slice(0,planPath.lastIndexOf('/')+1)+mediaFolder(asset.kind)+'/'+preferred;
    const selected = files.has(preferred) ? preferred :
      plan.format===REFERENCE_FORMAT && paths.includes(packaged) ? packaged : paths[0];
    matched.set(asset.id, selected);
    if (!exact) suggestions.set(asset.id, {state:'suffixMatch', paths});
  }
  return {files, byName, matched, suggestions};
}
function legacyFolderName(title) {
  let s = title.replace(/[<>:"/\\|?*\x00-\x1f]/g,'_').replace(/[. ]+$/,'').slice(0,100);
  if (!leaf(s) || /^(models|output)$/i.test(s)) s = 'MV_' + s;
  return s;
}
export function folderName(title) {
  const cleaned = title.replace(/[.．\s<>:"/\\|?*\x00-\x1f]+/gu, '_');
  const name = Array.from(cleaned).slice(0, 100).join('').replace(/^_+|_+$/g, '');
  if (!name) return 'MV';
  return leaf(name) && !/^(models|output)$/i.test(name) ? name : 'MV_' + name;
}

export async function initialFolder(root, plan) {
  const suggested = folderName(plan.title);
  const previous = legacyFolderName(plan.title);
  if (previous === suggested || !leaf(previous)) return suggested;
  // Resume the previous default only when its manifest or move journal identifies this project.
  const names = new Set();
  for await (const [name, handle] of root.entries()) {
    if (handle.kind === 'directory') names.add(name);
  }
  if (names.has(suggested) || !names.has(previous)) return suggested;
  const directory = await root.getDirectoryHandle(previous);
  for (const filename of ['project.json', 'move-journal.json']) {
    const handle = await optional(directory, filename);
    if (handle && (await handle.getFile()).size && (await readJSON(handle)).project_id === plan.project_id) {
      return previous;
    }
  }
  return suggested;
}
export function reusable(asset, previous) {
  if (previous?.id !== asset.id || previous.kind !== asset.kind || !previous.path) return false;
  if (previous.path.split('/').at(-1) === asset.filename) return true;
  if (Object.hasOwn(asset,'filename_hint') && asset.filename !== null) {
    return asset.filename === previous.filename && Object.hasOwn(previous,'filename_hint');
  }
  // A legacy upload name may now be recorded as a hint for the same asset.
  return (previous.filename ?? previous.filename_hint ?? null) ===
         (asset.filename ?? asset.filename_hint ?? null);
}
export async function loadExisting(root, folder, plan) {
  const dir = await optional(root,folder,'directory');
  if (!dir) return null;
  const owner = await optional(dir,'project.json'), journal = await optional(dir,'move-journal.json');
  // A folder is reusable only if it belongs to this project. Never adopt unrelated folders.
  if (!owner && !journal) throw new Error('同名フォルダーがあります / Folder already exists');
  const j = journal ? await readJSON(journal) : null;
  // A failed first createWritable can leave a zero-byte manifest. The durable journal
  // still owns the folder, and no originals have been deleted at that point.
  const p = owner && (await owner.getFile()).size ? validate(await readJSON(owner),true) : null;
  if (!p && !j) throw new Error('配置記録を確認できません / Missing ownership record');
  if ((p && p.project_id !== plan.project_id) || (j && j.project_id !== plan.project_id)) throw new Error('別の作品のフォルダーです / Another project owns this folder');
  return {dir,p,j};
}
export async function organize(root, plan, folder, selected, notify=()=>{}) {
  validate(plan);
  if (!leaf(folder) || /^(models|output)$/i.test(folder)) throw new Error('フォルダー名を変更してください / Invalid folder name');
  const old = await loadExisting(root,folder,plan);
  const dir = old?.dir || await root.getDirectoryHandle(folder,{create:true});
  const journal = old?.j || {project_id:plan.project_id, entries:[]};
  if (!Array.isArray(journal.entries)) throw new Error('Invalid move journal');
  await writeJSON(dir,'move-journal.json',journal);
  const out = structuredClone(plan);
  out.format = plan.format===REFERENCE_FORMAT ? REFERENCE_PROJECT : PROJECT;
  const pending = new Map();
  for (const a of out.assets) {
    a.path=null; a.bytes=null;
    const source = selected.get(a.id);
    if (!source) {
      const previous = old?.p?.assets.find(x=>reusable(a,x));
      if (previous) {
        const [sub, file] = previous.path.split('/');
        const d = await optional(dir,sub,'directory'), h = d && await optional(d,file);
        if (h && (await h.getFile()).size === previous.bytes) { a.path=previous.path; a.bytes=previous.bytes; }
      }
      continue;
    }
    const parts = source.split('/');
    if (!parts.every(leaf) || parts[0].toLowerCase() === folder.toLowerCase()) throw new Error('Invalid source path: '+source);
    const name = parts.pop();
    if (!accepts(a.kind,name)) throw new Error('Invalid selected file: '+a.id);
    let parent = root;
    for (const part of parts) parent = await parent.getDirectoryHandle(part);
    const sub = mediaFolder(a.kind);
    const destDir = await dir.getDirectoryHandle(sub,{create:true});
    let entry = journal.entries.find(x=>x.source===source && x.path.startsWith(sub+'/'));
    let outputName = name;
    if (entry) {
      outputName = entry.path.slice(sub.length+1);
      if (!leaf(outputName)) throw new Error('Invalid move journal path');
    } else {
      const taken = new Set(journal.entries.map(x=>x.path.toLowerCase()));
      for (let suffix=2; taken.has((sub+'/'+outputName).toLowerCase()); suffix++) {
        const dot = name.lastIndexOf('.');
        outputName = name.slice(0,dot).slice(0,160)+'_'+suffix+name.slice(dot);
      }
    }
    const path = sub+'/'+outputName;
    const src = await optional(parent,name), target = await optional(destDir,outputName);
    if (target && !entry) throw new Error('移動先に別のファイルがあります / Destination exists: '+path);
    if (!src) {
      if (!target || !entry?.verified || (await target.getFile()).size !== entry.bytes) throw new Error('素材がありません / Missing: '+name);
      a.path=path; a.bytes=entry.bytes; continue;
    }
    const file = await src.getFile();
    if (!file.size) throw new Error('空の素材です / Empty file: '+name);
    if (!entry) { entry={source,path,bytes:file.size,verified:false,deleted:false}; journal.entries.push(entry); }
    entry.assetIds ??= [];
    if (!entry.assetIds.includes(a.id)) entry.assetIds.push(a.id);
    entry.deleted=false;
    await writeJSON(dir,'move-journal.json',journal);
    if (!target || !(await equalFiles(file, await target.getFile()))) {
      // An interrupted copy may only be replaced when this journal owns its destination.
      if (entry.verified) throw new Error('保存済み素材と内容が異なります / Existing content differs: '+name);
      notify(source);
      const h = target || await destDir.getFileHandle(outputName,{create:true});
      const w = await h.createWritable();
      try { for(let n=0;n<file.size;n+=CHUNK) await w.write(await file.slice(n,n+CHUNK).arrayBuffer()); await w.close(); }
      catch(e) { await w.abort().catch(()=>{}); throw e; }
    }
    const verified = await destDir.getFileHandle(outputName);
    if (!(await equalFiles(file,await verified.getFile()))) throw new Error('保存の照合に失敗 / Copy verification failed: '+name);
    entry.bytes=file.size; entry.verified=true;
    await writeJSON(dir,'move-journal.json',journal);
    a.path=path; a.bytes=file.size;
    if (!pending.has(source)) pending.set(source,{copies:new Map(),parent,name});
    pending.get(source).copies.set(entry,verified);
  }
  validate(out,true);
  if (new Blob([JSON.stringify(out,null,2)+'\n']).size>JSON_LIMIT) throw new Error('project.json exceeds 2 MiB / project.json が大きすぎます');
  // Publish recoverable paths before deleting any originals. createWritable commits on close.
  await writeJSON(dir,'project.json',out);
  const retained=[];
  for (const [source,{copies,parent,name}] of pending) {
    try {
      const current = await (await parent.getFileHandle(name)).getFile();
      // A single local file may have been explicitly chosen as both a still and a portrait.
      for (const verified of copies.values()) {
        if (!(await equalFiles(current,await verified.getFile()))) throw new Error('source changed');
      }
      await parent.removeEntry(name);
      for (const entry of copies.keys()) entry.deleted=true;
      await writeJSON(dir,'move-journal.json',journal);
    } catch(e) { retained.push(source); }
  }
  return {project:out,retained};
}
