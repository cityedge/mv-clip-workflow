"""Build the standalone #11 GPU trial. The #09 bundle stays reproducible."""
import ast
import json
import textwrap

import build_repair as base
import build_upscale
import build_cuts

read, replace = base.read, base.replace
GPU = '11_Generate_Clips_GPU_Selective_Trial.ipynb'
VERSION = 'v1.4.0'
OUTPUT = base.OUTPUT.parent/('Colab_MV_Trial_'+VERSION)/GPU
PARAMS = '''#@title ① 使用するモデルを選んで起動 / Select models and start
#@markdown **LTX を1つ以上選択・人物参照込み / Select at least one LTX engine, including person reference**
LTX_2_5 = True #@param {type:"boolean"}
LTX_2_3 = True #@param {type:"boolean"}
FACE_REPAIR = True #@param {type:"boolean"}
#@markdown 2.5 ≈ 41.9 GB · 2.3 ≈ 43.2 GB · 顔補修 / Face repair ≈ 14.25 GB
#@markdown 選択した中でファイルが揃った機能だけを起動します。 / Only fully installed selections will start.
#@markdown **高速読み込み / Fast loading** · オンは同じアカウントで追加認証 / Authorize again with the same account
FAST_MODEL_LOADING = True #@param {type:"boolean"}
'''


def section(source, start, end, body):
    first = source.index(start)
    last = source.index(end, first+1)
    return replace(source, source[first:last], body)


def monitor_transport(rt):
    return replace(rt, 'connection = websocket.create_connection(',
                   'from select_monitor import PromptMonitor, StatusTimeout\n        connection = PromptMonitor(self, ')


def runtime(rt):
    rt = monitor_transport(rt)
    rt = replace(rt, 'entry = self.api("/history/" + prompt_id).get(prompt_id)',
                 'entry = connection.history(prompt_id, deadline)')
    # A timed-out private engine cannot reliably acknowledge another API call.
    # Stop it directly, preserving the timeout reason for the single retry.
    rt = replace(rt, '        except BaseException:\n            if prompt_id:',
                 """        except BaseException as exc:
            if isinstance(exc, StatusTimeout) and self.mv_active:
                self.stop_backend()
                raise
            if prompt_id:""")
    # Only the MV Generator disables the inherited post-job flush. On the
    # pinned ComfyUI even free_memory=True alone can unload every model.
    rt = replace(rt, 'if action == "generate":\n                    self.api("/free",',
                 'if action == "generate" and self.preferences["free_after_generate"]:\n                    self.last_free_request = time.monotonic()\n                    self.api("/free",')
    rt = replace(rt, 'if not self.ready and not resume_cancelled:',
                 'if not self.ready and not resume_cancelled and not (action == "generate" and self.engine_exited()):')
    rt = replace(rt, 'if not self.ready and action == "generate":',
                 'if not self.ready and action == "generate" and not self.engine_exited():')
    rt = replace(rt, 'if prompt_id:\n                try:\n                    self.api("/queue",',
                 'if prompt_id and not self.engine_exited():\n                try:\n                    self.api("/queue",')
    # The shared exception handler also handles a partially accepted prompt.
    rt = section(rt, '                if prompt_id:\n                    self.api("/queue",',
                 '                raise RuntimeError("生成条件を受理できません', '')
    rt = section(rt, '                    self.api("/queue", {"delete": [prompt_id]})',
                 '                    stop_deadline =', '''                    self.cancel_prompt(prompt_id)
                    # Acknowledgement does not mean the GPU has stopped yet.
''')
    rt = replace(rt, '                except (OSError, RuntimeError):\n                    self.stop_backend()',
                 '                except (OSError, RuntimeError, ValueError):\n                    self.stop_backend()')
    rt = replace(rt, '        print(label, flush=True)', '        self.model_loader.panel.phase(label)')
    rt = section(rt,'        print(f"GPU:', '        if torch.cuda.get_device_capability', '''        label = f'{gpu.name} · VRAM {gpu.total_memory/1024**3:.1f} GiB'
        model_loader.panel.machine = label + (f' · RAM {ram:.1f} GiB' if ram else '')
        model_loader.panel.show()
''')
    rt = section(rt,'        if model_loader is None:', '        for path in (self.root,', '''        return model_loader.connect(self, gpu, ram, started)

    def start_selected(self, model_loader, gpu, ram, started):
''')
    rt = section(rt, '        if self.process is not None and self.process.poll() is None and self.ready:',
                 '        # JSON is a subset', '''        versions, paths, model_info = model_loader.prepare(self.install_environment)
        model_loader.panel.phase('人物参照・追加機能を準備 / Installing selected nodes')
''')
    rt = replace(rt, '        install_repair(self)', '        if model_loader.repair:\n            install_repair(self)')
    rt = section(rt, '        print(f"準備完了', '    def install_environment', '''        model_loader.panel.phase("起動完了 / Engine ready")

''')
    rt = replace(rt, 'DECODE_EXTENSION, MSR_DIR, FACE_DIR, REPAIR_DIR,', 'DECODE_EXTENSION, *self.model_loader.nodes,')
    rt = replace(rt, '        print("実行エンジンを起動中 / Starting the engine", flush=True)',
                 '        self.model_loader.panel.phase("実行エンジンを起動中 / Starting the engine")')
    rt = replace(rt, 'for manifest, template in PROFILES.values()', 'for tag in self.engines for manifest, template in [PROFILES[tag]]')
    rt = replace(rt, '''            self.nodes = check_reference_nodes(object_info)
            check_repair(object_info)''','''            from select_session import check_nodes
            self.nodes = check_nodes(object_info, self.engines)
            if self.model_loader.repair:
                check_repair(object_info)''')
    rt = replace(rt, '            plan = prepare_inputs(values.get("image", ""), values.get("audio", ""), directory,',
                 '''            scene_audio = self.input_audio(values)
            vocal = values.get('_vocal_path')
            playback = vocal if action=='preview' and vocal else scene_audio
            plan = prepare_inputs(values.get("image", ""), playback, directory,''')
    rt = replace(rt, 'padding=values.get("padding"))',
                 '''padding=values.get("padding"), vocal_path=vocal,
                                  guide_audio=values.get('voice')!='unguided')''')
    rt = replace(rt, '            guide_memory = values.get("guide_memory", True)',
                 "            guide_memory = self.preferences['guide_reserve'] != 'off'")
    rt = replace(rt, '            plan["guide_memory"] = guide_memory', '''            plan['audio_prepared'] = 'wav_cache' if scene_audio!=values.get('audio','') else 'direct'
            if vocal:
                from select_policy import stamp
                if (stamp(Path(values['audio'])),stamp(Path(vocal)))!=values['_vocal_stamp']:
                    raise ValueError('音源が変更されました / Audio changed during preparation')
            if plan['mode']=='flf2v':
                plan['guide_reserve'] = self.preferences['guide_reserve']
            plan["guide_memory"] = guide_memory''')
    rt = replace(rt, '            self.apply_reference(graph, plan, values, directory)',
                 '''            for node in graph.values():
                if node['class_type']=='LTX25ColabAddGuide':
                    node['inputs']['safe_reserve'] = self.preferences['guide_reserve']=='safe'
            self.apply_reference(graph, plan, values, directory)''')
    # A manual restart has its own status, even when the last job was a face repair.
    rt = replace(rt, 'busy=True, manual_restart=True, phase="restarting"',
                 'busy=True, manual_restart=True, operation="restart", phase="restarting"')
    return replace(rt, '        markup, script = html.split', '''        config = dict(engines=self.engines, repair=self.model_loader.repair, english=self.loader_language=='en', settings=self.settings_info(), manualRestart=True, managedBackend=True, srModels=self.upscale_models())
        html = html.replace('__SESSION_11__', json.dumps(config))
        markup, script = html.split''')


def loader(src):
    # Retain the tested two-range Drive transfer, integrity checks and path binding.
    src = section(src, '    print("高速読み込み用', '    auth.authenticate_user()', '')
    src = replace(src, '        last = -1\n', '')
    src = replace(src, 'nonlocal received, last', 'nonlocal received')
    src = section(src, '                if received * 10', '        try:\n            progress(0)',
                  '                self.panel.progress(received)\n\n')
    src = replace(src, '            print(f"✓ {name}  {time.monotonic()-start:.1f} s", flush=True)',
                  '            self.panel.log(f"{name} · {time.monotonic()-start:.1f} s")')
    src = section(src, '    def fallback(', '    def confirm(', '')
    src = section(src, '        credentials = None', '        if credentials is None:', '        credentials = self.credentials\n')
    src = replace(src, '            stop = threading.Event()', '            stop = self.cancel')
    return replace(src, '        self.confirm(headers=True)', '''        self.panel.phase("モデル参照先を確認 / Checking model locations")
        self.confirm(headers=True)''')


def attach_msr_padding(bundle):
    # Resolve the override only for a concrete engine. Drafts keep both choices.
    ref = replace(bundle['reference.py'], '    for key, (default, low, high) in LIMITS.items():',
        """    pre = raw.get('msr_pre')
    if pre is not None and (type(pre) is not int or not 0 <= pre <= 24):
        raise ValueError('MSR前フレームは0〜24 / MSR pre-frames must be 0–24')
    values['msr_pre'] = pre
    for key, (default, low, high) in LIMITS.items():""")
    bundle['reference.py'] = ref + """


def effective_padding(handles, tag, ref, standard):
    if tag == 'LTX25' and ref['enabled']:
        pre = ref['msr_pre']
        return dict(handles, pre=standard if pre is None else pre)
    return handles
"""
    bundle['workspace_media.py'] = replace(bundle['workspace_media.py'],
        "                values['padding'] = padding(values['padding'], default)",
        """                from reference import effective_padding, settings
                from dual_engine import resolve
                # DualEngine rechecks a submitted project default before enqueueing.
                tag = resolve(values.get('engine','inherit'),
                              values.get('engine_default') or self.default_engine(ctx['folder']))
                values['padding'] = effective_padding(padding(values['padding'], default), tag,
                    settings(values.get('reference')), self.preferences['msr_pre'])""")
    repair = replace(bundle['repair.py'], 'def check_cut(row, prefs, portraits, defaults=ZERO):',
        'def check_cut(row, prefs, portraits, defaults, engine, msr_pre):')
    repair = replace(repair, "        handles = padding(row['padding'], defaults)",
        """        from reference import effective_padding
        from dual_engine import resolve
        row.update(reference_enabled=ref['enabled'], msr_pre=ref['msr_pre'])
        handles = effective_padding(padding(row['padding'], defaults),
                                    resolve(row['engine_choice'],engine), ref, msr_pre)""")
    bundle['repair.py'] = replace(repair, "info['reference_files'], info['padding_default'])",
        "info['reference_files'], info['padding_default'],\n                                         info['engine_default'], self.preferences['msr_pre'])")

    form = bundle['form.html']
    def change(old,new):
        nonlocal form
        form = replace(form,old,new)
    change('aria-label="前フレーム / Pre-frames"></select>',
           'aria-label="前フレーム / Pre-frames"></select><output id="msrApplied" hidden></output>')
    change('    <div class="pair" id="strengths">', '''    <div class="pair" id="strengths">
     <label><span data-t="MSR 前フレーム|MSR pre-frames"></span><select data-field id="msrPre"></select></label>''')
    change('</style>', '''#mv09 #msrApplied{display:flex;align-items:center;min-height:32px;padding:0 5px;color:var(--accent);background:#15252c;border:1px solid #34595b;border-radius:6px;font-size:12px;white-space:nowrap}
#mv09 #strengths:has(#msrPre):has(label:nth-child(3):not([hidden])){grid-template-columns:1.25fr 1fr 1fr}
@container single (max-width:360px){#mv09 #strengths:has(#msrPre):has(label:nth-child(3):not([hidden])){grid-template-columns:1fr 1fr}}
</style>''')
    change("function framePlan(seconds,pad){\n  const pre=pad?.pre", read('select_msr.js')+
           "\nfunction framePlan(seconds,pad,cut){\n  const pre=msrOverride(cut)??pad?.pre")
    change("  const frames=Array.from({length:25},(_,i)=>[String(i),i+'F']);",
        """  const frames=Array.from({length:25},(_,i)=>[String(i),i+'F']);
  options($('msrPre'),[['inherit',t('標準 · |Default · ')+policy.current().msr_pre+'F'],...frames],$('msrPre').value);""")
    change("function refLabel(){", "function refLabel(){\n  msrLabel();")
    change("#refEnabled,#refFile,#strengths input", "#refEnabled,#refFile,#strengths input,#msrPre")
    change("  for(const el of all('[data-field]'))el.disabled=blocked||!ready;",
        """  for(const el of all('[data-field]'))el.disabled=blocked||!ready;
  if(msrOverride()!=null)$('preChoice').disabled=true;""")
    change("reference:pick(ref,['enabled','msr1','msr2','lora','guidance']),",
        """reference:pick(ref,['enabled','msr1','msr2','lora','guidance','msr_pre']),
         effective_pre_frames:msrOverride()??v.padding?.pre??defaultPads.pre,""")
    change("padding:padChoice(),padding_default:defaultPads},",
           "padding:padChoice(),padding_default:defaultPads,effective_pre_frames:msrOverride()??padChoice().pre??defaultPads.pre},")
    change("  delete v.reference_files;", "  v.reference.msr_pre=msrChoice();\n  delete v.reference_files;")
    change("  refs=v.reference_files||[];", "  $('msrPre').value=String(v.reference.msr_pre??'inherit');\n  refs=v.reference_files||[];")
    form = form.replace('c.padding=v.padding;', 'c.padding=v.padding;c.reference_enabled=v.reference.enabled;c.msr_pre=v.reference.msr_pre;')
    change("framePlan(duration,c.padding)", "framePlan(duration,c.padding,c)")
    change("  try{defaultEngine=await call('engine_default',{folder,engine:$('engineDefault').value});}",
           "  try{defaultEngine=await call('engine_default',{folder,engine:$('engineDefault').value});refreshPaddingIssues();}")
    form = section(form,"    for(const c of cuts)if(!c.issue||c.issue==='padding'){",
                   "  }finally{setChoices();}", "    refreshPaddingIssues();\n")
    change("  if(c.issue&&!livePortrait)return c.issue;", """  if(c.issue&&c.issue!=='padding'&&!livePortrait)return c.issue;
  if(framePlan(c.run_seconds??c.seconds,c.padding,c).total>720)return 'padding';""")
    change("  $('refHint').textContent=msr?t('pic1", "  $('refHint').textContent=msr?t('人物参照時はMSRの前フレームを優先します。pic1")
    change("|Missing pic1 instructions", "|With a portrait, MSR pre-frames override normal pre-frames. Missing pic1 instructions")
    bundle['form.html'] = form


def cut_controls(form):
    # Keep 09 frozen. Reuse its field IDs, draft handling and per-side inheritance.
    first = form.index('     <label class="pad"><span data-t="前|Pre"></span><select data-field')
    pads = form[first:form.index('     <label class="check"><input data-field id="tiled"', first)]
    form = replace(form, pads, '')
    pads = pads.replace(' class="pad"', '').replace('前|Pre','前フレーム|Pre-frames').replace('後|Post','後フレーム|Post-frames')
    form = replace(form, '    <div class="pair">\n     <label><span data-t="このカットのエンジン|Cut engine">',
                   '    <div class="cutChoices">\n     <label><span data-t="エンジン|Engine">')
    method = '<select data-field id="methodChoice"></select></label>\n'
    form = replace(form, method, method+pads)
    form = replace(form, '    <label class="expand"><span class="line"><span data-t="動画プロンプト',
                   '    <small class="warn" id="padWarning"></small>\n    <label class="expand"><span class="line"><span data-t="動画プロンプト')
    form = replace(form, "  hint.classList.toggle('warn',!!(warn||flf));",
                   """  hint.classList.toggle('warn',!!(warn||flf));
  $('padWarning').textContent=warn?issueLabel('padding'):flf?
    t('前後フレームの追加で開始・終了画像とずれる場合があります|Trimming can shift the first and last frames') : '';""")
    form = replace(form, "    if(!batch){go('one');details=true;}", "    if(!batch){go('one');details=false;}")
    return replace(form, '</style>', '''#mv09 #one{container:single / inline-size}
#mv09 .cutChoices{display:grid;grid-template-columns:1.22fr 1.06fr 1fr 1fr;gap:6px;align-items:end}
#mv09 .cutChoices select{font-size:12px}
@container single (max-width:405px){
 #mv09 .cutChoices{grid-template-columns:repeat(2,minmax(0,1fr))}
}
</style>''')


def preview_cache(form):
    form = replace(form, '<b id="viewerTitle"></b>', '<b id="viewerTitle"></b><small id="coverProgress"></small>')
    form = replace(form, '  function cancelPending(){', read('select_previews.js')+'\n  function cancelPending(){')
    form = section(form, "  $('rvMode').onclick=()=>{", "  cut.onchange=", "  $('rvMode').onclick=toggleSequence;\n")
    form = replace(form, '    if(!f||loading||listing)return;', '    if(!f||loading||listing)return;\n    pauseAudition();')
    form = form.replace('if(batch)browsing=true;stop();', 'if(batch)browsing=true;pauseAudition();stop();')
    # A saved batch row selects the exact take, just like the preview dropdown.
    form = replace(form, '    if(playingName!==name||loading)stop();', '    pauseAudition();stop();')
    form = replace(form, '    if(video.paused||playingName!==name)void play(file());\n', '')
    form = replace(form, '保存したテイクを再生|Play saved take', '保存したテイクの先頭を表示|Show first frame of saved take')
    form = replace(form, '保存済みの番号で再生|Click a saved ID to play', '保存済みの番号で先頭画像を表示|Select a saved ID for its first frame')
    form = replace(form, "(savedName?'▶ ':'')+action", "(savedName?'✓ ':'')+action")
    form = replace(form, "call('status',{memory:true,", "call('status',{memory:true,batch_preview:!!batch,")
    form = replace(form, '    ++version;', '    covers.pause();++version;')
    form = replace(form, '  function clear(){\n    stop();groups=', '  function clear(keep=false){\n    stop();groups=')
    form = replace(form, '    frames.clear();frame.hidden', '    covers.reset(keep);frame.hidden')
    form = replace(form, '    let data=frames.get(f.token);','    let data=covers.get(f);')
    form = section(form, '        if(frames.size>=10)', '        sync();', '        covers.put(f,data);\n')
    form = replace(form, '    const data=frames.get(clip?.token);','    const data=covers.get(clip);')
    form = replace(form, '    stage(clip);', '''    if(covers.showPeek())return;
    stage(clip);
    covers.schedule();''')
    form = replace(form, '    ticket=id;', '    covers.pause();ticket=id;')
    form = replace(form, '    if(listing)arrivals.push([c,entry]);',
                   '    covers.saved(c.id,entry,state.batch_cover);\n    if(listing)arrivals.push([c,entry]);')
    form = replace(form, "      const list=await rpc(n,'list');",
                   "      const list=await rpc(n,'list',{with_images:true});")
    form = replace(form, '      groups=list;fresh=false;frames.clear();','      groups=list.groups;fresh=false;')
    form = replace(form, '      let id=selected,name=prefer;', '''      covers.index(list.images);
      let id=selected,name=prefer;''')
    form = replace(form, "    sequence=false;if(!sameCut)posterUrl=posterCut='';$('still').hidden=true;",
                   """    sequence=false;
    if(!sameCut){posterUrl=covers.start(id);posterCut=posterUrl?id:'';}
    $('still').hidden=true;""")
    form = replace(form, '  return {files,align,refresh,clear,pause,still,poster,',
                   '  return {covers,files,align,refresh,clear,pause,still,poster,')
    form = replace(form, "      const data=await call('image_thumbnail',{path});",
                   "      const data=await viewer.covers.asset(path);")
    form = replace(form, '  if(!batch&&!keepVideo)viewer.cancelPending();',
                   '  if(!batch&&!keepVideo){viewer.cancelPending();viewer.covers.peek(id);}')
    form = replace(form, '  const changed=selected!==id;', '  viewer.covers.release();\n  const changed=selected!==id;')
    form = replace(form, '  viewer.clear();fillScene(null);', '  viewer.clear(!changed);fillScene(null);')
    form = replace(form, '  lock=true;++epoch;', '  viewer.covers.pause();lock=true;++epoch;')
    return replace(form, '  }finally{lock=false;submitting=false;', '  }finally{viewer.covers.release();lock=false;submitting=false;')


def sequence_follow(form):
    """The viewer owns playback. Only an explicit user action opens the cut editor."""
    form = replace(form, '</style>', read('select_playhead.css')+'\n</style>')
    form = replace(form, '    if(scroll&&active){', '''    const cursor=viewer.playhead.paint(b);
    if(scroll&&(viewer.playhead.id?cursor:active)){''')
    form = replace(form, '  function sync(){\n    const face=faceMode(),clip=target(),id=cut.value;',
                   '''  function sync(){
    playhead.update();
    syncRetake();
    const face=faceMode(),clip=target(),id=cut.value;''')
    # Keep the native select populated before its popup opens, including touch
    # and keyboard use. Playback still starts at the latest take in each group.
    form = replace(form, 'take.disabled=sequence||listing||!file();', 'take.disabled=listing||!file();')
    form = replace(form, '(sequence&&entries.length?[entries.find(f=>f.name===name)||entries[0]]:entries).map', 'entries.map')
    form = replace(form, '  cut.onchange=()=>{if(batch)', '  cut.onchange=()=>{reviewCut();if(batch)')
    form = replace(form, '  take.onchange=()=>{if(batch)', '  take.onchange=()=>{if(sequence)leaveSequence(take.value);reviewCut();if(batch)')
    form = replace(form, '    cut.selectedIndex=i;fillTakes();', '    cut.selectedIndex=i;reviewCut();fillTakes();')
    form = replace(form, "    $('still').hidden=true;draw(id,name);", "    reviewId=id;$('still').hidden=true;draw(id,name);")
    form = replace(form, '    upscale.invalidate();stop();arrivals=[];', '    reviewId=null;upscale.invalidate();stop();arrivals=[];')
    form = replace(form, '    sequence=false;\n    if(!sameCut)', '    sequence=false;reviewId=null;\n    if(!sameCut)')
    # The viewer updates the Single button on media events as well as UI changes.
    form = replace(form, "  run.disabled=tab!=='monitor'&&(blocked||(tab==='one'?!ready:tab==='face'?(!source()||viewer.listing()):!n||items.some(problem)));",
                   """  if(tab!=='one'){
  run.title='';
  run.disabled=tab!=='monitor'&&(blocked||(tab==='face'?(!source()||viewer.listing()):!n||items.some(problem)));""")
    form = replace(form, "    selected?selected+(current()?.completed?t(' を再生成| · Retake'):t(' を生成| · Generate')):t('生成|Generate');",
                   "    '';\n  }")
    form = replace(form, "  if(tab==='upscale')return upscale.start();", """  if(tab==='one'&&viewer.retake())return;
  if(tab==='upscale')return upscale.start();""")
    form = replace(form, '  return {leaveOutput,playOutput,covers,', '  return {playhead,retake,leaveOutput,playOutput,covers,')
    return form


def cut_navigation(form):
    # Only explicit navigation in the left pane changes the workspace. Internal
    # batch loads, queue edits and preview browsing keep their own destinations.
    form = section(form, 'function choose(id){', "$('mvCut').onchange=", '''let cutNavigation=0;
async function openListedCut(id,destination){
  await selectCut(id);
  if(selected!==id)return;
  ++cutNavigation;
  queueStart='';
  if(destination==='upscale')upscale.selectOne();
  if(destination==='one'&&tab!=='one')detailTabs.one=false;
  go(destination);
}
function choose(id){
  if(viewer.playhead.edit(id))return;
  const destination=tab==='face'||tab==='upscale'?tab:'one';
  void exclusive(()=>openListedCut(id,destination));
}
''')
    return replace(form, "  if(c){await selectCut(c.id);if(tab==='monitor')go(previous);}",
                         "  if(c)await openListedCut(c.id,'one');")


def advanced_settings(form):
    form = replace(form,'生成エンジンを再起動|Restart generation engine','ComfyUIを再起動|Restart ComfyUI')
    form = replace(form,"$('restart').onclick=()=>exclusive(", "$('policyRestart').onclick=$('restart').onclick=()=>exclusive(")
    form = replace(form,'!submitting&&state.elapsed!=null&&stamp(state.elapsed)',
                   "!submitting&&state.operation!=='restart'&&state.elapsed!=null&&stamp(state.elapsed)")
    form = replace(form,'    <button id="more"', '''    <button data-tab="advanced" data-t="詳細設定|Advanced"></button>
    <button id="more"''')
    form = replace(form,'   <section id="monitor" hidden>',read('select_settings.html')+'\n   <section id="monitor" hidden>')
    form = replace(form,'</style>',read('select_settings.css')+'\n</style>')
    form = replace(form,'function layout(){',read('select_settings.js')+'\nfunction layout(){')
    form = replace(form,"  const page=session?'session':monitor?", "  const page=session?'session':tab==='advanced'?'advanced':monitor?")
    form = replace(form,"'face','batch','monitor'])$(id).hidden", "'face','batch','monitor','advanced'])$(id).hidden")
    form = replace(form,"  $('headline').hidden=session||", "  $('headline').hidden=tab==='advanced'||session||")
    form = replace(form,"t('戻る|Back'):t('詳細|Details')",
                   "t('戻る|Back'):face?t('補修詳細|Repair details'):t('カット詳細|Cut details')")
    form = replace(form,"  $('viewer').hidden=monitor||session;root.classList.toggle('wide',monitor||session);",
                   """  $('viewer').hidden=monitor||session||tab==='advanced';root.classList.toggle('wide',$('viewer').hidden);""")
    form = replace(form,"  run.hidden=!!(state.busy", "  policy.sync();\n  run.hidden=tab==='advanced'||!!(state.busy")
    form = replace(form,"$('run').onclick=()=>{", "$('run').onclick=()=>{\n  if(tab==='advanced')return;")
    # #11 owns the policy. Existing per-cut flags remain readable to older notebooks.
    # Padding has moved to the cut row. Drop both remaining legacy checkboxes.
    form = section(form,'    <div class="row wrap">\n     <label class="check"><input data-field id="tiled"',
                   '    <small id="frameHint">','')
    form = replace(form,"  $('tiled').checked=!!v.tiled;\n",'')
    form = section(form,"  $('guide').hidden=","  refs=v.reference_files", '')
    form = replace(form,",tiled:$('tiled').checked,guide_memory:scene.mode==='flf2v'&&$('guideMemory').checked", '')
    form = replace(form,"  status.push(active,stopping?", """  if(!state.busy&&state.backend?.stopped)
    status.push(t('ComfyUI停止・次の生成時に復旧|ComfyUI stopped · recovery on next generation'));
  if(state.frame_plan?.retry_reason&&state.operation==='generate')
    status.push(t('自動再試行 1/1|Auto retry 1/1'));
  status.push(active,stopping?""")
    form = replace(form, "    batch.saved++;current()", "    if(state.frame_plan?.retry_reason)batch.recovered=(batch.recovered||0)+1;\n      batch.saved++;current()")
    form = replace(form, "+batch.saved+'/'+items.length);", "+batch.saved+'/'+items.length+(batch.recovered?t(' · 再試行成功 | · Recovered ')+batch.recovered:''));")
    form = replace(form, "'audio_mode','guide_memory','tiled','method'", "'audio_mode','method'")
    form = replace(form,'    job.cut=cutId(v.mv_context',"""    job.runtime_settings=policy.current();
    job.cut=cutId(v.mv_context""")
    return form


def take_controls(form):
    form = replace(form, '<div id="stage">', read('select_delete.html')+'\n   <div id="stage">')
    form = replace(form, '<select id="rvTake" aria-label="プレビューテイク / Preview take"></select>',
                   '<select id="rvTake" aria-label="プレビューテイク / Preview take"></select>'
                   '<button type="button" id="rvDelete" class="danger" disabled data-t="削除|Delete"></button>')
    form = replace(form, '</style>', read('select_delete.css')+'\n</style>')
    form = replace(form, '  function fillTakes(name){',read('select_delete.js')+'\n  function fillTakes(name){')
    form = replace(form, '    const different=id!==selected;', '    deleteControls();\n    const different=id!==selected;')
    form = replace(form, "async function refresh(newest=true,prefer=''){",
                         "async function refresh(newest=true,prefer='',previewId=null){")
    # A slow refresh must respect the latest explicit cut selection, including
    # a newer take discovered in the meantime.
    form = replace(form, "    stop();arrivals=[];", "    const atNavigation=cutNavigation;\n    stop();arrivals=[];")
    return replace(form, '      let id=selected,name=prefer;', '''      if(atNavigation!==cutNavigation){
        newest=false;previewId=null;prefer=files(selected)[0]?.name||'';
      }
      let id=previewId??selected,name=prefer;''')


def upscale_form(form):
    form = replace(form, '    <button data-tab="monitor"', '''    <button data-tab="upscale" data-t="アップスケール|Upscale"></button>
    <button data-tab="monitor"''')
    form = replace(form, '   <section id="monitor" hidden>', read('select_upscale.html')+'\n   <section id="monitor" hidden>')
    form = replace(form, '    <button id="fixWatch"', '    <button id="srWatch" hidden></button>\n    <button id="fixWatch"')
    form = replace(form, '</style>', read('select_upscale.css')+'\n</style>')
    form = replace(form, 'function layout(){', read('select_upscale.js')+'\nfunction layout(){')
    form = replace(form, "tab==='batch'?'batch':!loaded", "tab==='upscale'?'upscale':tab==='batch'?'batch':!loaded")
    form = replace(form, "'monitor','advanced'])$(id).hidden", "'monitor','advanced','upscale'])$(id).hidden")
    form = replace(form, "$('headline').hidden=tab==='advanced'", "$('headline').hidden=tab==='upscale'||tab==='advanced'")
    form = replace(form, "  if(tab==='advanced')return;", "  if(tab==='upscale')return upscale.start();\n  if(tab==='advanced')return;")
    form = replace(form, "  if(changed&&tab!=='monitor'&&from!==tab){",
                   """  if(changed&&tab!=='monitor'&&from!==tab){
    if(from==='upscale'||tab==='upscale')viewer.leaveOutput();""")
    form = replace(form, "    stop();groups=[];rows=[];", "    upscale.invalidate();stop();groups=[];rows=[];")
    form = replace(form, '    let group=groups.find(g=>g.id===c.id);', '    upscale.invalidate();\n    let group=groups.find(g=>g.id===c.id);')
    form = replace(form, '    stop();arrivals=[];', '    upscale.invalidate();stop();arrivals=[];')
    form = replace(form, '    if(covers.showPeek())return;', """    upscale.sync(file(),listing,loading,playingName,video.paused,sequence);
    if(tab==='upscale'){
      $('handoff').hidden=$('rvMode').hidden=true;
      if(state.operation==='upscale'&&state.busy){
        cut.disabled=take.disabled=$('rvPrev').disabled=$('rvNext').disabled=$('rvRefresh').disabled=true;
      }
    }
    if(covers.showPeek())return;""")
    return replace(form, '  return {covers,files,align,refresh,clear,pause,still,poster,sync,localize,enterFace,toFace,',
                   """  function leaveOutput(){
    if(!listing&&(sequence||loading||playingName.includes('/')))align(cut.value,take.value);
  }
  function playOutput(f){
    if(playingName===f.name&&url)f.token=loaded;
    else stop();
    void play(f);
  }
  return {leaveOutput,playOutput,covers,files,align,refresh,clear,pause,still,poster,sync,localize,enterFace,toFace,""")


def workspace(form):
    form = preview_cache(cut_controls(form))
    form = advanced_settings(form)
    form = replace(form, "version:'1.0.0-alpha.6'", f"version:'{VERSION[1:]}'")
    form = replace(form, 'MV Clip <small>09</small>', 'MV Clip <small>11</small>')
    form = replace(form, 'const t=pair=>', '''const session11=__SESSION_11__;
$('language').value=session11.english?'en':'ja';
const available=tag=>session11.engines.includes(tag);
const initialEngine=available('LTX23')?'LTX23':'LTX25';
const missingPortrait=()=>$('refEnabled').checked&&!refs.includes($('refFile').value);
const t=pair=>''')
    form = replace(form, "const issueLabel=code=>t(({portrait:", "const issueLabel=code=>t(({engine:'①で追加|Enable in ①',portrait:")
    form = replace(form, "    if(key==='engine')options($('fixEngine'),pairs,$('fixEngine').value||standard);",
                   """    if(key==='engine'){
      for(const selector of [choice,$('engineDefault')]){
        for(const o of selector.options)if(o.value!=='inherit'&&!available(o.value)){
          o.disabled=true;o.textContent+=' · '+issueLabel('engine');
        }
      }
      options($('fixEngine'),pairs.filter(([k])=>available(k)),$('fixEngine').value||standard);
    }""")
    form = replace(form,"  setChoices();portraits();drawCuts();drawSources(true);viewer.localize();layout();",
                   """  const faceTab=root.querySelector('[data-tab="face"]');
  faceTab.disabled=!session11.repair;
  if(!session11.repair){
    faceTab.title=t('①で顔補修を追加|Enable face repair in ①');
    faceTab.textContent+=t('（オフ）| (off)');
  }
  if(session11.engines.length===1)root.querySelector('.defaults span').textContent=t('今回の標準|Session');
  setChoices();portraits();drawCuts();drawSources(true);viewer.localize();layout();""")
    form = section(form, "  const msr=activeEngine()", "  for(const id of ['msr1'", """  const msr=activeEngine()==='LTX25',missing=!available(activeEngine());
  const hint=missing?issueLabel('engine'):missingPortrait()?t('画像を選択|Choose portrait'):'';
  $('refStatus').textContent=(msr?'MSR V2':'Best Face ID')+(hint?' · '+hint:'');
  $('refStatus').classList.toggle('warn',!!hint);
""")
    # Single and batch must see the live portrait selection even before autosave.
    form = replace(form, "function problem(c){return c.ready?c.issue:'missing';}", """function availabilityIssue(c){
  const loaded=hasScene()&&selected===c.id;
  const tag=loaded?activeEngine():resolve(c.engine_choice,defaultEngine);
  if(!available(tag))return 'engine';
  if(loaded&&missingPortrait())return 'portrait';
  return missingVoice(c)?'voice':'';
}
function problem(c){
  if(!c.ready)return 'missing';
  const livePortrait=c.issue==='portrait'&&hasScene()&&selected===c.id;
  if(c.issue&&!livePortrait)return c.issue;
  return availabilityIssue(c);
}""")
    form = replace(form,"  $('restart').disabled=", """  if(session11.engines.length===1)$('engineDefault').disabled=true;
  if(!available(activeEngine())){
    for(const el of all('#refEnabled,#refFile,#strengths input'))el.disabled=true;
  }
  $('restart').disabled=""")
    form = replace(form, "$('fixEngine').value=file?.model||defaultEngine;", "$('fixEngine').value=available(file?.model)?file.model:defaultEngine;")
    form = replace(form, "$('handoff').hidden=face||", """$('openRepair').hidden=!session11.repair;
    $('handoff').hidden=(!session11.repair&&!different&&tab!=='batch')||face||""")
    form = replace(form, '  function toFace(){','  function toFace(){\n    if(!session11.repair)return;')
    form = replace(form, "defaultEngine='LTX25',defaultMethod=", "defaultEngine=initialEngine,defaultMethod=")
    form = replace(form, "defaultEngine='LTX25';defaultMethod=", "defaultEngine=initialEngine;defaultMethod=")
    return cut_navigation(sequence_follow(upscale_form(take_controls(voice_form(form)))))


def attach_vocals(bundle):
    for name in ('select_vocals.py','vocal_worker.py'):
        bundle[name]=read(name)
    mv = replace(bundle['mv_runtime.py'], "('padding','reference','engine','prompt',",
                 "('voice','padding','reference','engine','prompt',")
    bundle['mv_runtime.py']=mv
    bundle['repair.py']=replace(bundle['repair.py'], "    row['engine_choice'] = prefs.get('engine', 'inherit')",
        """    row['voice_choice'] = prefs.get('voice','inherit') if row['audio_mode']=='file' else 'inherit'
    if row['voice_choice'] not in ('mix','vocals','inherit','unguided'):
        return 'draft'
    row['engine_choice'] = prefs.get('engine', 'inherit')""")
    core=replace(bundle['ltx25_core.py'], 'padding=None):','padding=None, vocal_path=None, guide_audio=True):')
    core=replace(core,'        prepare_audio(audio_path, directory, plan)',
                      """        plan['voice'] = ('vocals' if vocal_path else 'mix') if guide_audio else 'unguided'
        prepare_audio(audio_path, directory, plan, vocal_path)
    else:
        plan['voice'] = 'none'""")
    core=replace(core,'def prepare_audio(audio_path, directory, plan):',
                      'def prepare_audio(audio_path, directory, plan, vocal_path=None):')
    core=replace(core,"    if plan.get('pre_frames') or plan.get('post_frames'):",
                      """    if plan.get('voice') == 'unguided':
        return  # Keep scene.wav for audition and MP4 playback only.
    if vocal_path or plan.get('pre_frames') or plan.get('post_frames'):""")
    # Empty audio latents for both silent and song-timed unguided shots.
    # Only the silent case removes the original mix from the final video.
    core=replace(core,'    if audio_mode == "none":',
                      '''    if audio_mode == "none" or plan.get("voice") == "unguided":''')
    core=replace(core,'for node in ("927", "297", "218:240", "218:245", "218:246"):',
                      'for node in ("927", "218:240", "218:245", "218:246"):')
    core=replace(core,'        del graph["create_video"]["inputs"]["audio"]',
                      '''    if audio_mode == "none":
        del graph["297"]
        del graph["create_video"]["inputs"]["audio"]''')
    bundle['ltx25_core.py']=replace(core,'return conditioning(audio_path, directory, plan)',
                                   'return conditioning(vocal_path or audio_path, directory, plan)')


def voice_form(form):
    def change(old,new):
        nonlocal form
        form=replace(form,old,new)
    change('  </div>\n  <select id="language"', '''   <div class="pad voiceStandard" role="group" aria-labelledby="voiceLabel">
    <span id="voiceLabel" data-t="歌唱|Guide"></span>
    <button id="splitVocals" data-project disabled>ボーカル分離</button>
    <select id="voiceDefault" data-project hidden aria-label="歌唱ガイドの作品標準 / Project vocal guide"></select>
    <button id="restoreMix" data-project hidden data-t="原曲に戻す|Use mix"></button>
   </div>
  </div>
  <select id="language"''')
    change('    <small class="warn" id="padWarning">','''    <label class="pad" id="voiceSelect"><span data-t="歌唱ガイド|Vocal guide"></span><select data-field id="voiceChoice"></select></label>
    <small class="warn" id="padWarning">''')
    change('</style>','''#mv09 #voiceSelect{gap:8px}
#mv09 #voiceChoice{min-height:28px;padding:3px 5px}
#mv09 .voiceStandard :is(#splitVocals,#voiceDefault){width:92px;padding-inline:5px;white-space:nowrap}
#mv09:lang(en) .voiceStandard :is(#splitVocals,#voiceDefault){width:106px}
#mv09 #splitVocals:enabled{color:var(--accent);border-color:#42766f}
#mv09 #splitVocals[data-reason]{padding-block:1px;line-height:14px;color:var(--dim);opacity:.86}
#mv09 #splitVocals[data-reason]::after{content:attr(data-reason);display:block;font-size:11px;color:var(--warn)}
#mv09 #restoreMix{padding-inline:5px}
@container(max-width:1050px){#mv09 header{gap:6px}#mv09 #mvProject{flex-basis:100px}}
@container(max-width:650px){#mv09 #mvProject{flex-basis:100%}}
</style>''')
    change('const activeMethod=()=>',read('select_voice.js')+'\nconst activeMethod=()=>')
    form=form.replace("viewer.pause();$('audio').pause();", "viewer.pause();pauseAudition();")
    change('async function run(action){', 'async function run(action){\n  const audition=++auditionId;')
    form=section(form, "  if(action==='preview'){\n    const clip=state.result;", "  if(action==='repair'||action==='repair_retry'){",
                 "  if(action==='preview')return playAudition(state.result,audition);\n")
    change('function setChoices(){','function setChoices(){\n  voiceOptions();')
    change("  policy.sync();","  policy.sync();voiceControls();")
    change("engine:'①で追加|Enable in ①',","voice:'要ボーカル分離|Separate vocals',engine:'①で追加|Enable in ①',")
    change("  const v={...scene,engine_default:", "  const v={...scene,voice:$('voiceChoice').value,voice_default:voiceInfo.default,engine_default:")
    change('  setChoices();$(\'engineChoice\').value=v.engine;',"""  setChoices();$('voiceChoice').value=v.voice||'inherit';$('engineChoice').value=v.engine;""")
    form=form.replace('c.engine_choice=v.engine;', "c.voice_choice=v.voice;c.engine_choice=v.engine;")
    change("  cuts=info.cuts;", "  voiceInfo=info.voice_state;\n  cuts=info.cuts;")
    change("  if(changed){\n    diagnostics.clear();", "  voiceInfo={status:'no_audio',default:'mix'};\n  if(changed){\n    diagnostics.clear();")
    change("  if(['start','end','seconds'].includes(e.target.id))releaseAudio();",
           """  if(['start','end','seconds','voiceChoice'].includes(e.target.id))releaseAudio();
  if(['voiceChoice','engineChoice','refEnabled','refFile'].includes(e.target.id))controls();""")
    change("+(c.portrait&&!issue?", "+(guideFor(c)==='vocals'&&!issue?t(' · 歌| · Vox'):'')+(c.portrait&&!issue?")
    change("'audio_mode','method'", "'audio_mode','voice','voice_default','method'")
    return form


def attach_upscale(bundle):
    # Reuse the tested #12 video path without loading widgets or torch into the form server.
    src = build_upscale.runtime().split('def renders(')[0]
    src = section(src, 'import ipywidgets', '"""Inference adapters', '')
    src = section(src, 'def tr(ja, en):', '# Values are model scale', "def tr(ja, en):\n    return ja+' / '+en\n\n")
    src = replace(src, 'に置いて①を再実行してください。','に置いて再試行してください。')
    src = replace(src, 'and rerun ①.', 'and retry.')
    weights = next(n for n in ast.parse(src).body if isinstance(n, ast.Assign)
                   and getattr(n.targets[0], 'id', None)=='WEIGHTS')
    digest = ast.literal_eval(weights.value)['efrlfn4'][1]
    bundle['efrlfn.py'] = '"""'+build_upscale.LICENSE+'"""\n'+src
    for name in ('upscale_worker.py','upscale_profiles.py','liveaction.py'):
        bundle[name] = read(name)
    bundle['select_upscale.py'] = replace(read('select_upscale.py'), '__EF_4X_SHA256__', digest)


def attach_planned_references(bundle):
    """Use the placed filename, including Prep's collision suffix, before applying drafts."""
    bundle['mv_contract.py'] = replace(bundle['mv_contract.py'], 'PERSON_REFERENCES = False', 'PERSON_REFERENCES = True')
    mv = replace(bundle['mv_runtime.py'], "ids={c['start_image'],c['end_image'],",
                 "ids={c['start_image'],c['end_image'],c.get('reference_image'),")
    mv = replace(mv, "            progress = root/'progress'/(c['id']+'.json')",
                 """            ref = c.get('reference_image')
            if ref:
                required.append(ref)
            planned_reference = dict(enabled=bool(ref), name=Path(available.get(ref, '')).name)
            progress = root/'progress'/(c['id']+'.json')""")
    mv = replace(mv, "cuts.append({**c,'ready':ready,", "cuts.append({**c,'planned_reference':planned_reference,'ready':ready,")
    bundle['mv_runtime.py'] = replace(mv, "        draft=root/'progress'/(cut_id+'.draft.json')",
                 """        v['reference'] = c['planned_reference']
        draft=root/'progress'/(cut_id+'.draft.json')""")
    bundle['repair.py'] = replace(bundle['repair.py'], "                row['issue'] = check_cut(row, prefs,",
                 """                prefs = {'reference':row['planned_reference'], **prefs}
                row['issue'] = check_cut(row, prefs,""")


def standard_decode(bundle):
    """Keep #09 reproducible. Both #11 builds use the native VAEDecode in each template."""
    del bundle['ltx25_tiled_decode.py']
    core = replace(bundle['ltx25_core.py'], 'output_prefix, tiled=False):', 'output_prefix):')
    bundle['ltx25_core.py'] = replace(core,
        '    if tiled:\n        graph["936"]["class_type"] = "LTX25ColabTiledDecode"\n', '')

    # Keep the existing extension directory to avoid registering a second guide on upgrade.
    bundle['ltx25_guide.py'] += '''
NODE_CLASS_MAPPINGS = GUIDE_NODE_CLASS_MAPPINGS
NODE_DISPLAY_NAME_MAPPINGS = GUIDE_NODE_DISPLAY_NAME_MAPPINGS
'''
    rt = section(bundle['ltx25_runtime.py'], '    for name in ("tiled_decode", "guide"):',
                 'def system_ram_gib():', '''    (directory / "__init__.py").write_text(
        (HERE / "ltx25_guide.py").read_text("utf-8"), encoding="utf-8")


''')
    rt = replace(rt, ' for tiled in (False, True)', '')
    rt = replace(rt, '"test", 1, "test", tiled).values()', '"test", 1, "test").values()')
    rt = replace(rt, 'seed, name, bool(values.get("tiled", False)))', 'seed, name)')
    bundle['ltx25_runtime.py'] = replace(rt, ' "tiled_decode": bool(values.get("tiled", False)),', '')

    # Do not migrate existing projects. Ignore retired options on read and discard on save.
    mv = section(bundle['mv_runtime.py'], '            # A normal fresh cut inherits',
                 '        elif draft.is_file():',
                 "            atomic_json(draft, {'fingerprint':context['fingerprint'], 'values':{}})\n")
    mv = replace(mv, "'auto_name','long_mode','tiled'):", "'auto_name','long_mode'):")
    bundle['mv_runtime.py'] = replace(mv, "if k not in ('mv_context','method_default'",
                                     "if k not in ('tiled','tiled_decode','mv_context','method_default'")


def take_seeds(bundle):
    """Publish the actual inference seed, never the draft's -1 or the previous job."""
    mv = bundle['mv_runtime.py']
    # Reuse the per-cut progress reads already done by listing(). The index is
    # local to this project and consumed by the next preview catalogue.
    mv = replace(mv, '        available = {}', '        from select_takes import recorded_seeds\n        seed_index = {}\n        available = {}')
    mv = replace(mv, "            last = record.get('last_success') or {}",
                      """            seed_index[c['id']] = recorded_seeds(record)
            last = record.get('last_success') or {}""")
    mv = replace(mv, '        return root,p,available,cuts', """        self.render_reader.seed_index = (root,p['project_id'],seed_index)
        return root,p,available,cuts""")
    mv = replace(mv, '                    shutil.copyfileobj(reader, writer, length=512 * 1024)',
                      '''                    shutil.copyfileobj(reader, writer, length=512 * 1024)
                    if context is not None:
                        context['video_bytes'] = writer.tell()''')
    mv = replace(mv, "            self.record(ctx,'complete',context['mv_file'].relative_to(root).as_posix())",
                      """            completed = dict(ctx,seed=context['seed'],video_bytes=context.get('video_bytes'))
            self.record(completed,'complete',context['mv_file'].relative_to(root).as_posix())
            self.render_reader.seed_index = None""")
    bundle['mv_runtime.py'] = replace(mv, "            record['last_success']={'fingerprint':ctx['fingerprint'],'destination':destination,",
        """            record['last_success']={'fingerprint':ctx['fingerprint'],'destination':destination,
                                    'seed':ctx['seed'],'video_bytes':ctx['video_bytes'],""")
    bundle['workspace_media.py'] = replace(bundle['workspace_media.py'],
        "            self.update(result=dict(self.state['result'], preview_take=take))",
        """            if take:
                take['seed'] = context['seed']
            self.update(result=dict(self.state['result'], preview_take=take))""")
    bundle['repair.py'] = replace(bundle['repair.py'], "    target = task['target']\n",
        """    target = task['target']
    from select_takes import source_seed
    original_seed = source_seed(root, plan['project_id'], opt['cut'], opt['source'])
""")
    bundle['repair.py'] = replace(bundle['repair.py'], "anchors=task['count'], model=opt['engine'], seed=1,",
        "anchors=task['count'], model=opt['engine'], seed=1, source_seed=original_seed, video_bytes=task['clip'].stat().st_size,")

    form = replace(bundle['form.html'], '    <small id="lastSeed"></small>\n', '')
    form = replace(form, "  $('lastSeed').textContent=t('前回のSeed · |Previous seed · ')+(runInfo().last_seed??'—');\n", '')
    form = replace(form, '</style>', read('select_seed.css')+'\n</style>')
    form = replace(form, "    if(face&&!clip)$('rvFile').textContent='';", """    if(face&&!clip)$('rvFile').textContent='';
    const shown=playingName&&playingName!==clip?.name&&!playingName.includes('/')?
      groups.find(g=>g.takes.some(f=>f.token===loaded))?.takes.find(f=>f.token===loaded):clip;
    showTakeSeed(listing||manualStill?null:shown);""")
    bundle['form.html'] = form


def attach_images(bundle):
    bundle['select_images.py'] = read('select_images.py')
    mv = bundle['mv_runtime.py']
    mv = replace(mv, '        seed_index = {}', '''        import select_images
        overrides = select_images.choices(root,p)
        seed_index = {}''')
    mv = replace(mv, "        for c in p['cuts']:\n            required=", """        for original in p['cuts']:
            signature = fingerprint(p,original)
            c = select_images.bind_images(root,original,overrides,signature,available)
            required=""")
    mv = replace(mv, "same_plan=last.get('fingerprint') == fingerprint(p,c)", """same_plan=last.get('fingerprint') == signature
            images_changed=(last.get('image_overrides',{}) if same_plan else {})!=c['image_overrides']""")
    mv = replace(mv, 'done = ready and same_plan and previous==sizes', 'done = ready and same_plan and not images_changed and previous==sizes')
    mv = replace(mv, "'media_changed':ready and previous!=sizes,", """'media_changed':ready and (images_changed or previous!=sizes),
                         'image_signature':signature,'project_id':p['project_id'],""")
    mv = replace(mv, "'media_sizes':c['media_sizes'],'planned':original}", """'media_sizes':c['media_sizes'],'planned':original,
                 'image_overrides':c['image_overrides'],
                 'images':{role:Path(available[c[key]]).relative_to(root).as_posix()
                           for role,key in [('start','start_image'),('end','end_image')] if c.get(key)}}""")
    mv = replace(mv, "                if action=='mv_projects':", """                if action.startswith('mv_image_'):
                    import select_images
                    return select_images.dispatch(self,action,values)
                if action=='mv_projects':""")
    mv = replace(mv, "                method=self.resolve_method(values,scene['method_default'])", """                if scene['mv_context']['image_overrides']!=ctx.get('image_overrides',{}):
                    raise ValueError('画像が変更されました。作品を更新 / Refresh project after image changes')
                values=dict(values, image=scene['image'])
                if scene['end_image']: values['end_image']=scene['end_image']
                method=self.resolve_method(values,scene['method_default'])""")
    bundle['mv_runtime.py'] = replace(mv, "'seed':ctx['seed'],'video_bytes':ctx['video_bytes'],",
        """'seed':ctx['seed'],'video_bytes':ctx['video_bytes'],
                                    'images':ctx['images'],'image_overrides':ctx['image_overrides'],""")
    form = replace(bundle['form.html'],'<script>', '<script>\n'+read('../ltx25_colab/upload.js'))
    form = replace(form,'</style>',read('select_images.css')+'\n</style>')
    # Narrow layouts hide the video pane while editing. Its dialogs would be invisible.
    form = replace(form, ' <footer>', read('select_images.html')+'\n <footer>')
    form = replace(form, '    <button id="rvMode"></button>', '''    <button id="rvMode"></button>
    <button id="snapshot" data-t="スナップショット|Snapshot" disabled></button>''')
    form = replace(form, 'async function thumbnails(){', read('select_images.js')+'\nasync function thumbnails(){')
    form = replace(form, '    syncRetake();', '    syncRetake();\n    imageEditor.sync(playingName,manualStill||listing||!url);')
    form = replace(form, '  video.onloadeddata=sync;', '  video.onloadeddata=video.onseeking=video.onseeked=sync;')
    form = replace(form, "if(tab==='one'&&!$('images').childElementCount)void thumbnails();",
                   "if(tab==='one'&&$('images').childElementCount<(current()?.mode==='flf2v'?2:1))void thumbnails();")
    form = replace(form, "  if(!hasScene()||batch||session||finished)return;\n  if(tab!=='one'", """  if(batch||session||finished)return;
  if(!hasScene()){imageEditor.missing();return;}
  if(tab!=='one'""")
    form = replace(form, "  for(const [path,label] of [[scene.image,'開始画像|Start'],[scene.end_image,'終了画像|End']]){",
                   "  for(const [role,path,label] of [['start',scene.image,'開始画像|Start'],['end',scene.end_image,'終了画像|End']]){")
    form = replace(form, "b.disabled=true;$('images').append(b);", "imageEditor.bind(b,role);$('images').append(b);")
    form = replace(form, 'img.src=data.src;b.disabled=false;b.onclick=()=>viewer.still(data.src,label);', 'img.src=data.src;')
    form = replace(form, "if(path===scene.image)viewer.poster(data.src);","if(role==='start')viewer.poster(data.src);")
    form = replace(form, "$('inputMedia').hidden=tab!=='one'||!loaded||!!batch;", "$('inputMedia').hidden=tab!=='one'||(!loaded&&!current()?.image_signature)||!!batch;")
    bundle['form.html'] = form


def attach_review(bundle):
    # Take-specific details are requested only when the user opens the dialog.
    bundle['mv_runtime.py'] = replace(bundle['mv_runtime.py'],
        "            completed = dict(ctx,seed=context['seed']", """            from select_takes import save_settings
            save_settings(root,ctx,context)
            completed = dict(ctx,seed=context['seed']""")
    repair = replace(bundle['repair.py'], '        result = ColabApp.submit_and_wait(self, redraw(job, dims, opt))',
        """        graph = redraw(job, dims, opt)
        opt = dict(opt, effective_prompt=graph['11']['inputs']['prompt'],width=dims['width'],height=dims['height'])
        if opt.get('portrait'):
            from select_images import preview
            opt['thumbnail'] = preview(folder/'portrait.png', 256)
        result = ColabApp.submit_and_wait(self, graph)""")
    bundle['repair.py'] = repair
    form = bundle['form.html']
    start = form.index('   <div class="media" id="inputMedia">')
    media = form[start:form.index('  </section>', start)]
    form = replace(form, media, '')
    form = replace(form, '<div class="cutChoices">', '<div class="singleHeader"><div class="cutChoices">')
    form = replace(form, '    <small class="warn" id="padWarning">',
                   '    </div>\n'+media+'    <small class="warn" id="padWarning">')
    form = replace(form, '   <small id="rvFile"></small><small id="rvStatus" role="status"></small>',
                   read('select_review.html'))
    form = replace(form, '    <span id="emptyVideo"></span>',
                   '    <span id="emptyVideo"></span><small id="rvStatus" role="status"></small>')
    form = replace(form, '   <div class="row wrap" id="handoff"', '   <div class="row" id="handoff"')
    form = replace(form, "$('mediaCut').textContent=selected;", """$('mediaCut').textContent=selected;
  const anchor=loaded?$('padWarning'):$('one');
  if($('audio').nextElementSibling!==anchor)anchor.before($('inputMedia'),$('audio'));""")
    form = replace(form, '  const changed=tab!==tabName;', """  const changed=tab!==tabName;
  if(changed)root.querySelector('.desk').scrollTop=0;""")
    form = replace(form, '    list.append(button);', """    const badge=button.querySelector('em');
    badge.dataset.symbol=active?'●':badge.classList.contains('warn')?'!':c.completed?'✓':'○';
    button.setAttribute('aria-label',title);
    list.append(button);""")
    form = replace(form, '</style>', read('select_review.css')+'\n</style>')
    bundle['form.html'] = replace(form, 'function showTakeSeed(clip){',
        read('select_review.js')+'\nfunction renderTakeSeed(clip){')


def attach_stills(bundle):
    form = bundle['form.html']
    grid, preview = read('select_stills.html').split('<!-- preview -->')
    form = replace(form, '    <button data-tab="monitor"', '''    <button data-tab="stills" data-t="静止画|Stills"></button>
    <button data-tab="monitor"''')
    form = replace(form, '   <section id="monitor" hidden>', grid+'   <section id="monitor" hidden>')
    form = replace(form, '  <section id="viewer">', preview+'\n  <section id="viewer">')
    form = replace(form, '</style>', read('select_stills.css')+'\n</style>')
    form = replace(form, 'function layout(){', read('select_stills.js')+'\nfunction layout(){')
    form = replace(form, "const page=session?'session':", "const page=session?'session':tab==='stills'?'stills':")
    form = replace(form, "'advanced','upscale'])$(id).hidden", "'advanced','upscale','stills'])$(id).hidden")
    form = replace(form, "$('headline').hidden=tab==='upscale'", "$('headline').hidden=tab==='stills'||tab==='upscale'")
    form = replace(form, "root.classList.toggle('wide',$('viewer').hidden);", """root.classList.toggle('wide',$('viewer').hidden);
  if(page==='stills')$('viewer').hidden=true;
  stillBrowser.sync();""")
    form = replace(form, "run.hidden=tab==='advanced'", "run.hidden=tab==='stills'||tab==='advanced'")
    form = replace(form, "  if(tab==='advanced')return;", "  if(tab==='advanced'||tab==='stills')return;")
    # As with Monitor, keep the current media context until another workflow is selected.
    form = replace(form, 'function go(tabName){', "let beforeStills='one';\nfunction go(tabName){")
    form = replace(form, "  const from=tab==='monitor'?previous:tab;", """  const last=tab==='monitor'?previous:tab;
  const from=last==='stills'?beforeStills:last;
  if(tabName==='stills')beforeStills=from;""")
    form = replace(form, "if(changed&&tab!=='monitor'&&from!==tab){", "if(changed&&tab!=='monitor'&&tab!=='stills'&&from!==tab){")
    form = replace(form, "const faceMode=()=>!batch&&(tab==='face'||(tab==='monitor'&&previous==='face'));",
                   """const faceMode=()=>{
    const page=tab==='monitor'?previous:tab;
    return !batch&&(page==='stills'?beforeStills:page)==='face';
  };""")
    bundle['form.html'] = form


def add_probe(nb):
    # Keep the optional tool outside the setup bundle (also used on Windows).
    header = 'mv-precision-probe'
    title = ('## トラブルシューティング用・精密計測ツール / Troubleshooting · Memory trace\n\n'
             '任意。①の後で実行し「計測開始」→ ②で操作 → 最後の処理から約60秒待って「計測終了」。'
             'ランタイムを削除する前に結果を保存してください。\n\n'
             'Optional. After ①, run this cell and start recording. Use ②, wait about 60 seconds after the last operation, '
             'then stop and download before deleting the runtime.\n')
    code = ('#@title 精密計測パネルを開く / Open memory recorder {display-mode: "form"}\n'
            'def _mv_open_probe(app):\n' + textwrap.indent(read('select_probe.py'), '    ') +
            f'\n    panel(app, {read("select_probe.html")!r}, {VERSION!r})\n'
            '_mv_open_probe(globals().get("_LTX25"))\n')
    nb['metadata']['colab'].setdefault('collapsed_sections', []).append(header)
    nb['cells'].extend([
        dict(id=header, cell_type='markdown', metadata={'id':header}, source=title.splitlines(True)),
        dict(id='mv-probe-panel', cell_type='code', metadata={'cellView':'form'}, outputs=[],
             execution_count=None, source=code.splitlines(True))])


def notebook():
    nb = base.gpu_notebook()
    bundle = base.ref.dual.extract_bundle(nb)
    cells = {c['id']:c for c in nb['cells']}
    def get(key):
        return ''.join(cells[key]['source'])
    def put(key, value):
        cells[key]['source'] = value.splitlines(keepends=True)
    setup = get('ltx25-01')
    literal = next(n.value for n in ast.walk(ast.parse(setup)) if isinstance(n,ast.Assign)
                   and getattr(n.targets[0],'id','')=='_sources')
    original = ast.get_source_segment(setup, literal)
    bundle['drive_models.py'] = loader(bundle['drive_models.py'])
    guide = replace(bundle['ltx25_guide.py'], '        }}\n\n    RETURN_TYPES',
                    '        }, "optional": {"safe_reserve": ("BOOLEAN", {"default": True})}}\n\n    RETURN_TYPES')
    guide = replace(guide,'image, frame_idx, strength):','image, frame_idx, strength, safe_reserve=True):')
    bundle['ltx25_guide.py'] = replace(guide,'workspace = max(2 * 1024**3, int(estimate) + 1024**3)',
                   '''gib = 1024**3
            workspace = max(4*gib, int(estimate)+2*gib) if safe_reserve else max(2*gib, int(estimate)+gib)''')
    bundle['select_thumbnails.py'] = read('select_thumbnails.py')
    media = replace(bundle['workspace_media.py'], 'def first_frame(path, stopped):', 'def first_frame(path, stopped, timeout=25):')
    bundle['workspace_media.py'] = replace(media, 'deadline = time.monotonic() + 25', 'deadline = time.monotonic() + timeout')
    bundle['mv_preview.py'] = replace(bundle['mv_preview.py'], 'stamp = (entry.stat(follow_symlinks=False).st_mtime_ns, name)',
                       """stat = entry.stat(follow_symlinks=False)
                item['revision'] = f'{stat.st_size}:{stat.st_mtime_ns}'
                stamp = (stat.st_mtime_ns, name)""")
    mv = replace(bundle['mv_runtime.py'], 'from workspace_media import WorkspaceReader',
                 'from select_thumbnails import ThumbnailReader as WorkspaceReader')
    mv = replace(mv, '    take = 1 + max((int(m[1])', '    from select_takes import numbers\n    seen = max((int(m[1])')
    mv = replace(mv, '        filename = video.name.removeprefix', '''        take = numbers(directory.parent, {cut_id:seen}, reserve=cut_id)
        filename = video.name.removeprefix''')
    mv = replace(mv, '        take += 1\n', '')
    mv = replace(mv, "            record['last_success']={", """            from select_takes import keep_success
            keep_success(record)
            record['last_success']={""")
    mv = replace(mv, 'def save_flat_video(directory, video, cut_id, model):',
                 'def save_flat_video(directory, video, cut_id, model, *, context=None):')
    mv = replace(mv, "context['video'],ctx['cut_id'],self.generation_tag)",
                 "context['video'],ctx['cut_id'],self.generation_tag, context=context)")
    bundle['mv_runtime.py'] = replace(mv, '            partial.replace(target)\n            return target',
                        '''            partial.replace(target)
            from select_thumbnails import cache_saved
            cover = cache_saved(video, target)
            if context is not None:
                context['preview_cover'] = cover
            return target''')
    attach_planned_references(bundle)
    attach_vocals(bundle)
    attach_upscale(bundle)
    bundle['ltx25_runtime.py'] = runtime(bundle['ltx25_runtime.py'])
    bundle['form.html'] = workspace(bundle['form.html'])
    standard_decode(bundle)
    take_seeds(bundle)
    attach_images(bundle)
    attach_review(bundle)
    attach_stills(bundle)
    attach_msr_padding(bundle)
    bundle['repair.py'] = replace(bundle['repair.py'], "cut=ctx['cut_id'],\n",
                                  "cut=ctx['cut_id'], mode=values.get('mode','i2v'),\n")
    bundle['reference_files.py'] = replace(replace(bundle['reference_files.py'],
        'def verified_node_files(models):','def verified_node_files(models, directories):'),
        '    for spec in NODES:', '''    for spec in NODES:
        if Path(spec['folder']).relative_to(NODE_DIR).parts[0] not in directories:
            continue''')
    ref = replace(bundle['reference_gpu.py'],'verified_node_files(app.models)', 'verified_node_files(app.models, app.model_loader.ref_dirs)')
    bundle['reference_gpu.py'] = ref[:ref.index("    print('人物参照ノード")].rstrip()+'\n'
    # Redirect only #11's recovery instructions. Keep the earlier CPU/GPU pairs intact.
    for name in ('reference_files.py','repair_files.py'):
        bundle[name] = bundle[name].replace('06を再実行','10を再実行').replace('rerun 06','rerun 10')\
            .replace('08を再実行','10を再実行').replace('Rerun 08','Rerun 10').replace('08のファイル','10のファイル')
    bundle['ltx25_runtime.py'] = replace(bundle['ltx25_runtime.py'], 'install_reference_nodes, check_reference_nodes,', 'install_reference_nodes,')
    for filename in ('select_session.py','select_progress.py','select_panel.html','select_policy.py','select_monitor.py','select_takes.py'):
        bundle[filename] = read(filename)
    build_cuts.attach(bundle, read, replace, section)
    setup = replace(setup, original, repr(bundle))
    setup = PARAMS+setup[setup.index('DRIVE_ROOT = "'):]
    setup = replace(setup,'/app_mv_repair_trial6_v','/app_mv_generator_100_v')
    setup = replace(setup, 'from colab_app import DualColabApp as ColabApp','from select_session import SelectApp as ColabApp')
    setup = setup.split('\nfrom drive_models import ModelLoader\n')[0]+'''
_engines = tuple(k for k, use in [('LTX25', LTX_2_5), ('LTX23', LTX_2_3)] if use)
try:
    _LTX25.configure(_engines, FACE_REPAIR, FAST_MODEL_LOADING)
except Exception as _problem:
    raise RuntimeError((str(_problem).splitlines() or [type(_problem).__name__])[0][:280]) from None
'''
    show = replace(get('ltx25-03'), 'or not _LTX25.ready:', 'or not _LTX25.ready or not _LTX25.setup_complete:')
    for key, code in [('ltx25-01',setup), ('ltx25-03',show)]:
        put(key,replace(code, '!= "DUAL_REPAIR09_TABS6"', '!= "MV_GENERATOR_1_0_0"'))
    put('mv-intro', f'# MV Clip Workflow 11　選択ロード / Selective GPU setup · {VERSION}\n')
    guide = get('mv-startup-text')
    guide = replace(guide,'「詳細」で強度','「カット詳細」で強度')
    guide = replace(guide,'補修の「詳細」','「補修詳細」')
    guide = replace(guide, '実行順の「▶ 保存済み」の行をクリックするとそのテイクを再生します。',
                    '実行順の「✓ 保存済み」の行をクリックすると、そのテイクの先頭フレームを表示して待機します。「再生」を押すと動画を読み込んで再生します。')
    guide = replace(guide, 'Click a ▶ Saved row to play the new take without changing the running cut or queue.',
                    'Click a ✓ Saved row to show its first frame without changing the running cut or queue. Press Play to load and play the video.')
    guide = replace(guide,'Details includes strengths','Cut details includes strengths')
    guide = replace(guide,'「1カット → 詳細」で各側を標準または0〜24Fに設定します。',
                    '「1カット」の生成方式の右で、前フレーム・後フレームをそれぞれ標準または0〜24Fに設定します。')
    guide = replace(guide,'In Single → Details, choose Default or 0–24 frames independently.',
                    'In Single, use Pre-frames and Post-frames next to Method. Choose Default or 0–24 frames independently.')
    guide = replace(guide,'前・後とも初期値は0Fです。','通常は前・後とも初期値は0Fです。')
    guide = replace(guide,'冒頭が乱れる場合は前を3〜8F、',
                    'LTX 2.5で人物参照を使うときだけ、通常の前フレームは「MSR 前フレーム」に切り替わります。冒頭の乱れを避けるため初期値は12Fです。「詳細設定」で標準値を、「カット詳細」でそのカットの値を変更できます。')
    guide = replace(guide,'Pre and Post default to 0F.', 'Normal pre-frames and post-frames default to 0F.')
    guide = replace(guide,'Try 3–8 frames before a distorted opening or a few after an abrupt vocal ending.',
                    'With an LTX 2.5 person reference, MSR overrides normal pre-frames to trim opening artifacts. Change the 12F default in Advanced settings or override it in Cut details. Try a few post-frames for an abrupt vocal ending.')
    guide = replace(guide,'**テイク確認**', '''**サムネイル**　完成動画の先頭画像を作品の `thumbnails/` にJPEGで保存します。作品を開くと最新テイクの先頭画像や未生成カットの開始画像を順に先読みします。既存の動画にJPEGがない場合は、初回に動画から作成するため時間がかかります。過去テイクは選択時に読み込みます。Driveで動画を差し替えたら「動画一覧を更新」を押してください。

**全編プレビューから修正**　左のカット一覧では緑の背景が編集中のカット、水色の枠が映像の再生位置です。枠は再生中（▶）も一時停止中（⏸）も表示されます。気になる場面で水色の行をクリックすると、その映像を止めたまま「1カット」で設定を開けます。再生成後は「全編プレビュー」でそのカットの最新テイクから確認できます。バッチ生成中は再生位置だけが追従し、編集は生成終了後に行えます。

**カットの選択**　左のカット一覧や前後の矢印でカットを選ぶと、「1カット」で設定を開きます。「顔補修」ではそのまま最新テイクに切り替わります。「アップスケール」では解像度を保って「個別テイク」に切り替え、最新テイクを選び、上書きのチェックを外します。テイクがなければ補修・アップスケールは実行できません。「次の未生成」は対象があれば常に「1カット」を開きます。

**別撮りと追加カット**　「1カット」の番号の横でI2VとFLF2Vを切り替え、FLF2Vでは終了画像を選びます。同じカットを曲に合わせたまま別テイクにするには、「歌唱ガイド」で「音源参照なし」を選びます。開始・終了秒と原曲の試聴を保ち、映像生成には音源を渡しません。保存MP4には原曲が入ります。「音源なし」は長さを秒数で指定し、無音で保存します。「＋ カット追加」では白紙、既存カット、生成テイク、プレビュー中のフレームを選べます。追加カットはバッチに含み、全編プレビューからは除きます。削除しても画像や動画は残ります。作品の移動時は追加カットの定義を含む `progress/` ごと移してください。

新しいバッチは左で選んだカットから始まります。開始位置を保って設定だけを直すには、中央の実行順リストでカット番号を押し、編集後に「バッチ」に戻ります。中断したバッチの残りは保持されます。

**テイクごとのSeed**　右の「生成時の設定」でテイクのSeed、生成方式、前後フレームやプロンプトを確認できます。中央の「1カット」の画像や試聴は次回の生成用です。新規テイクには使用画像の縮小版も記録します。ランダム（`-1`）でも実際に使った値を `progress/` に保存します。再利用するには「コピー」を押し、「1カット」→「カット詳細」のSeed欄に貼り付けます。テイクを選ぶだけでは設定は変わりません。顔補修では補修Seedと、分かる場合は元動画のSeedを別々に表示します。履歴にSeedがない過去の動画は「記録なし」と表示します。

**本編を見ながら再生成**　本編プレビュー中にテイク欄を開くと、その場で一時停止して単体表示に戻ります。別のテイクを選ぶと先頭画像が表示されます。「1カット」の右下の再生成ボタンは、本編プレビューで映っているカットを対象にします。次の動画を待っている間は、画面に残っているカットが対象です。単体に戻って同じカットのテイクを比較している間も対象は変わりません。押すと編集中の下書きを保存し、対象カットの現在の設定で新しいテイクを作ります。過去のテイクを選んでも当時の設定には戻りません。毎回シードを変えるには、対象カットのSeedを `-1` にします。

**開始画像・終了画像の差し替え**　中央の「1カット」で画像の横にあるカット番号を確認し、サムネイルを押します。PCの画像（PNG、JPEG、WebP、BMP、20 MB以内）または作品内の4フォルダから画像を選び、「この画像を使う」を押します。以前PCから取り込んだ画像は「差し替え画像 · replacements」から選び直せます。作品内の画像は選んだ場所を直接参照するので、使用中のファイルは移動・削除しないでください。I2Vは開始画像、FLF2Vは開始・終了画像を個別に変更できます。変更済みの画像には緑の枠が付きます。戻すときは同じサムネイルから「元画像に戻す」を押します。

人物参照と顔補修の「本人参照（任意）」では「作品内の画像から選択…」を開き、フォルダを切り替えて画像を選び、「この画像を使う」を押します。どちらもスナップショットなどを使えます。選んだ画像は references にコピーし、ファイル名が違っても内容が同じなら既存ファイルを使います。BMPはPNGに変換します。

**静止画を見る**　「静止画」タブで、作品内の開始・終了画像（images）、人物参照画像（references）、差し替え画像（replacements）、スナップショット（snapshots）を閲覧できます。フォルダを選ぶと12枚ずつ表示します。後者2つは更新が新しい順、ほかはファイル名順です。外部で画像を追加したら「更新」を押します。

中央の画像を選ぶと右にプレビューとファイル名、元の寸法、容量が出ます。プレビューを押すと拡大し、左右キーでページをまたいで移動できます。Escで閉じます。閲覧中もカットの設定は変わりません。画像を差し替えるときは「1カット」を開きます。

**スナップショット**　動画の下の「スナップショット」を押すと、その瞬間の映像を動画と同じ解像度でPNGに保存します。一時停止中も使えます。開始画像や読み込み中の縮小画像、生成・保存などの処理中は使えません。通し再生では画面に映っているテイクを記録します。後で同じ作品のどのカットにも使えます。

差し替えは次の生成から有効です。前回の生成時と画像が異なるカットは「素材変更」となり、未生成バッチの対象に入ります。元の企画、他のカット、生成済みのテイクは残ります。作品を移すときは `snapshots/`、`replacements/`、画像の割り当てを記録した `progress/input-images.v1.json` も一緒に移してください。

**テイク確認**''')
    guide = replace(guide,'**Preview**', '''**Thumbnails**　The first frame of each finished MP4 is saved as a JPEG in the project's `thumbnails/` folder. Opening a project preloads the latest takes and starting images for pending cuts. Older takes load on selection. The first visit can take longer when missing thumbnails must be created. After replacing videos in Drive, use Refresh videos.

**Edit during sequence review**　The green row is the cut in the editor. A blue outline follows the displayed video during playback (▶) and pause (⏸). Click that row to open Single and keep the current frame paused. After regenerating, click Sequence to review the new take from that cut. During a batch the outline still follows playback. Wait until the batch finishes to edit.

**Selecting a cut**　Use the cut list or the previous and next arrows to open a cut in Single. Face repair stays open and selects the latest take. Upscale keeps the resolution, switches to One take, selects the latest take and clears the replacement checkbox. Both tools disable processing for cuts without a take. Next pending opens Single when a pending cut is available.

**Alternate shots**　Switch I2V and FLF2V next to the cut ID in Single. Supply an end image for FLF2V. For another take with the same timing, choose No audio guide under Vocal guide. The start and end times stay in place. You can audition the original mix and hear it in the saved MP4. The model receives no audio. Choose No audio for a silent clip with a duration in seconds. Use + Add cut to start blank, copy a cut or recorded take, or capture the current video frame. Extras participate in batches and stay out of Sequence. Removing an extra preserves the media. Keep the project's `progress/` folder when moving it.

A new batch starts at the cut selected on the left. To edit a cut without changing the start, click its ID in the batch queue, then return to Batch. An interrupted queue keeps its remaining cuts.

**Seeds per take**　The right pane shows the displayed take’s seed in Take settings. You can also review the method, frame padding, prompt and saved input thumbnails for new takes. The images and audio preview in Single are for the next render. Even with random seed (`-1`), the actual value is saved in `progress/`. To reuse it, click Copy and paste into Single → Cut details → Seed. Selecting a take leaves the editor unchanged. Repaired takes show the repair seed and, when available, the source video seed separately. Older videos without a saved seed show “Not recorded”.

**Retakes during sequence review**　Open the take dropdown during Sequence to pause in place and switch to Single playback. Choosing another take shows its first frame. In the Single tab, Retake targets the cut on screen, including the frame held while the next cut loads. Comparing other takes of that cut keeps the same target. Retake saves your edits and uses the target cut’s current settings. Choosing an older take does not restore its settings. Set Seed to `-1` on that cut for a fresh random seed each time.

**Replace an input image**　In Single, check the cut ID beside the thumbnails, then click a thumbnail. Choose a file from your computer (PNG, JPEG, WebP or BMP up to 20 MB) or an image from any of the four project folders and click Use this image. To reuse a previous import, choose Replacements. Keep the selected project files in place because the cut links to them directly. I2V has a start image. FLF2V lets you change the start and end independently. A green outline marks a replacement. Click the thumbnail and Restore original to undo it.

In Person reference or Face repair’s Identity menu, choose “Choose from project…”. Select a folder and an image, then click “Use this image”. Generator copies the image to references, reusing a byte-identical file even if its name differs. BMP files are converted to PNG.

**Browse stills**　In Stills, choose a project folder to view up to 12 images per page. Start and end images (images) and person references (references) are sorted by name. Replacements (replacements) and snapshots (snapshots) appear newest first. Click Refresh after adding files outside Generator.

Select a thumbnail to see a preview, filename, original dimensions and file size. Click the preview to enlarge it. Use the left and right arrow keys to move across pages and Esc to close. Browsing leaves your cut settings intact. To replace an image, go to Single.

**Snapshots**　Click Snapshot below a playing or paused video to save the displayed frame as a PNG at the video's native resolution. This works during Sequence and captures the visible take. Wait for the video to load and for any running jobs or saves to finish. Pick the saved frame from either thumbnail on any cut of this project.

The new input applies to future renders of this cut. A change since the last successful render marks the cut as Changed for pending batches. The plan, other cuts and earlier takes stay intact. When moving a project, include `snapshots/`, `replacements/` and `progress/input-images.v1.json`.

**Preview**''')
    guide = replace(guide,'自動再生はしません。', 'カットやテイクを選んだだけでは再生しません。「区間を試聴」「ボーカル試聴」は音声の準備ができ次第、再生します。「全編プレビュー」は選択中の本編カットの最新テイクから再生し、対象外なら再生できる最初の本編カットから始めます。「単体に戻る」では再生を止めます。')
    guide = replace(guide,'Playback starts only on request.', 'Selecting a cut or take leaves playback paused. Audio and Hear vocals start playing as soon as the audio is ready. Sequence starts with the latest take of the selected main cut, or the first available main cut if the selection is ineligible. Single stops playback.')
    put('mv-startup-text', read('select_guide.md')+'\n'+guide[guide.index('②で作品'):guide.index('**Setup**')]+guide[guide.index('In ② choose'):])
    put('ltx25-02','## ② MV制作 / MV workspace\n\n①の設定を変更したらこのセルも再実行してください。 / Rerun this cell after changing ①.\n')
    nb['metadata']['colab']['name'] = GPU
    add_probe(nb)
    return nb


def build(path=OUTPUT):
    nb = notebook()
    for c in nb['cells']:
        if c['cell_type']=='code':
            compile(''.join(c['source']), c['id'], 'exec')
    for key, src in base.ref.dual.extract_bundle(nb).items():
        if key.endswith('.py'):
            compile(src, key, 'exec')
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(nb,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    return path


if __name__=='__main__':
    print(build())
