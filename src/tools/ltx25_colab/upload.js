// Shared by the video form and the CPU-only upload notebook.
(() => {
  const error = (code, message) => Object.assign(new Error(message), {code});
  function bounded(promise, timeoutMs, signal) {
    return new Promise((resolve, reject) => {
      const abort = () => finish(reject, error('CANCELLED', 'アップロードを中止しました / Upload cancelled'));
      const timer = setTimeout(() => finish(reject, error('TIMEOUT', '応答がありません。追加送信を停止しました / No response; further sending stopped')), timeoutMs);
      function finish(fn, value) { clearTimeout(timer); signal?.removeEventListener('abort', abort); fn(value); }
      Promise.resolve(promise).then(v => finish(resolve, v), e => finish(reject, e));
      if (signal?.aborted) { abort(); return; }
      signal?.addEventListener('abort', abort, {once:true});
    });
  }
  const hex = bytes => Array.from(new Uint8Array(bytes), b => b.toString(16).padStart(2,'0')).join('');
  function encode(bytes) {
    let binary = '';
    for (let i=0;i<bytes.length;i+=8192) binary += String.fromCharCode(...bytes.subarray(i,i+8192));
    return btoa(binary);
  }
  function create(call, onProgress, {timeoutMs=30000, cleanupMs=3000}={}) {
    let controller=null, pendingId=null, state={phase:'idle',sent:0,total:0}, blocked=false;
    const update = extra => { state={...state,...extra}; onProgress(state); };
    async function clean() {
      if (!pendingId) return;
      await bounded(call('upload_abort', {id:pendingId}), cleanupMs);
      pendingId=null;
    }
    return {
      get state(){return state;}, get blocked(){return blocked;},
      cancel(){controller?.abort();},
      async recover(){
        await bounded(call('upload_ping'), cleanupMs);
        await clean(); blocked=false; update({phase:'recovered'});
      },
      async upload(file, kind) {
        if (controller || blocked) throw error('BLOCKED', '先に接続を確認してください / Check the connection first');
        const limit=(kind==='image'?20:100)*1024*1024;
        if (!file.size || file.size>limit) throw error('SIZE', '形式・サイズを確認してください（画像20MB・音源100MBまで） / Check the file (images 20 MB, audio 100 MB max)');
        if (!globalThis.crypto?.subtle) throw error('CRYPTO','内容照合を利用できません。Drive内のパスを指定してください / Content verification is unavailable; use a Drive path');
        controller=new AbortController(); const signal=controller.signal;
        pendingId=hex(crypto.getRandomValues(new Uint8Array(16)));
        const id=pendingId, started=performance.now();
        const send=(action, values) => bounded(call(action,{id,...values}),timeoutMs,signal);
        update({phase:'starting',sent:0,total:file.size,name:file.name,cleaned:false});
        try {
          const begin=await send('upload_begin',{kind,name:file.name,size:file.size});
          if (begin.chunk_bytes!==512*1024 || begin.received!==0) throw error('PROTOCOL','転送の準備を確認できません / Invalid upload response');
          for (let offset=0;offset<file.size;offset+=begin.chunk_bytes) {
            if (signal.aborted) throw error('CANCELLED','アップロードを中止しました / Upload cancelled');
            const bytes=new Uint8Array(await bounded(file.slice(offset,offset+begin.chunk_bytes).arrayBuffer(),timeoutMs,signal));
            const digest=hex(await bounded(crypto.subtle.digest('SHA-256',bytes),timeoutMs,signal));
            if (signal.aborted) throw error('CANCELLED','アップロードを中止しました / Upload cancelled');
            const reply=await send('upload_chunk',{offset,base64:encode(bytes),sha256:digest});
            if (reply.received!==offset+bytes.length) throw error('PROTOCOL','受信サイズが一致しません / Received size mismatch');
            update({phase:'uploading',sent:reply.received});
          }
          update({phase:'verifying'});
          const result=await send('upload_finish',{});
          if (signal.aborted) throw error('CANCELLED','アップロードを中止しました / Upload cancelled');
          if (result.verified!==true || result.bytes!==file.size) throw error('PROTOCOL','内容の一致を確認できません / Content verification failed');
          pendingId=null;
          update({phase:'complete',sent:file.size,result,seconds:(performance.now()-started)/1000});
          return result;
        } catch(e) {
          let cleaned=false;
          try { await clean(); cleaned=true; } catch { blocked=true; }
          if (e.code==='TIMEOUT') blocked=true;
          update({phase:e.code==='CANCELLED'?'cancelled':'error',error:e.message,cleaned});
          throw e;
        } finally { controller=null; }
      }
    };
  }
  function describe(state, language='ja') {
    const en=language==='en', amount=`${(state.sent/1e6).toFixed(1)} / ${(state.total/1e6).toFixed(1)} MB · ${Math.floor(100*state.sent/(state.total||1))}%`;
    if (state.phase==='starting') return en?'Preparing upload…':'アップロードを準備中…';
    if (state.phase==='uploading') return (en?'Uploading: ':'アップロード中：')+amount;
    if (state.phase==='verifying') return en?'Upload received. Verifying saved content…':'転送完了。保存した内容を照合中…';
    if (state.phase==='complete') return en?'Upload complete · Source content verified':'アップロード完了 · 元データとの一致を確認しました';
    if (state.phase==='recovered') return en?'Connection confirmed. You can upload again.':'接続を確認しました。再アップロードできます。';
    const cleanup=state.cleaned?(en?'Temporary upload deleted.':'転送途中のファイルを削除しました。'):(en?'Cleanup is not yet confirmed. Use Check connection.':'一時ファイルの削除は未確認です。「接続を確認」を押してください。');
    return `${state.error||''}\n${cleanup}`;
  }
  window.LTX25Upload={create,describe,bounded};
})();
