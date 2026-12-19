"""Attach editable shot inputs to Generator. Leave older notebook builders intact."""


def attach(bundle, read, replace, section):
    bundle['select_cuts.py'] = read('select_cuts.py')
    mv = replace(bundle['mv_runtime.py'], 'import ltx25_runtime\n', 'import ltx25_runtime\nimport select_cuts\n')
    mv = replace(mv, "return root, validate(load_json(root / 'project.json'),True)",
                 "return root, select_cuts.extend(root, validate(load_json(root / 'project.json'),True))")
    mv = replace(mv, 'def listing(self, folder):', 'def listing(self, folder, target=None, reset=False):')
    mv = replace(mv, '            c = select_images.bind_images(root,original,overrides,signature,available)',
                 """            prefs = select_cuts.preferences(root, original, signature, reset) if target in (None,original['id']) else {}
            inputs = select_cuts.effective(original,prefs)
            c = select_images.bind_images(root,inputs,overrides,signature,available)
            if c['mode']=='i2v':
                c['end_image']=None
            elif not c['end_image']:
                c['end_image']=':missing'""")
    mv = replace(mv, "            ready=all(key in available for key in required)",
                 """            ready=all(key in available for key in required)
            editable = (not ref or ref in available) and (c['kind']=='extra' or c['start_image'] in available)""")
    mv = replace(mv, "            previous=last.get('media_sizes',{})",
                 """            if same_plan and (last.get('mode',original['mode'])!=c['mode'] or last.get('audio_mode',original['audio_mode'])!=c['audio_mode']):
                images_changed=True
            previous=last.get('media_sizes',{})""")
    mv = replace(mv, "cuts.append({**c,'planned_reference'", "cuts.append({**c,'editable':editable,'_prefs':prefs,'planned_reference'")
    mv = replace(mv, "root,p,available,cuts=self.listing(folder)", "root,p,available,cuts=self.listing(folder,cut_id,reset_draft)")
    mv = replace(mv,"if c is None or not c['ready']:", "if c is None or not c['editable']:")
    mv = replace(mv, "if c.get(key)}}", "if c.get(key) in available},\n                 'mode':c['mode'],'audio_mode':c['audio_mode']}")
    mv = replace(mv, "'image':available[c['start_image']]", "'image':available.get(c['start_image'],'')")
    mv = section(mv, '        elif draft.is_file():', '    def dispatch(self, action, values=None):',
                 """        edits=c['_prefs']
        legacy='full8' if edits.get('method')=='full8' else 'inherit'
        v['method']=self.check_method(edits.get('method_choice',legacy),allow_inherit=True)
        for k in ('voice','padding','reference','engine','prompt','seed','start','end','seconds','shape','fit','title','long_mode'):
            if k in edits: v[k]=edits[k]
        return select_cuts.apply_scene(v, edits, c)

""")
    mv = replace(mv,"                if action.startswith('mv_image_'):",
                 """                if action in ('mv_extra_create','mv_extra_remove'):
                    return select_cuts.dispatch(self,action,values)
                if action.startswith('mv_image_'):""")
    mv = replace(mv,"                values=dict(values, image=scene['image'])\n                if scene['end_image']: values['end_image']=scene['end_image']",
                 "                values=select_cuts.check_submission(scene,values)")
    mv = replace(mv, "            record['last_success']={'fingerprint':ctx['fingerprint']",
                 "            record['last_success']={'mode':ctx['mode'],'audio_mode':ctx['audio_mode'],'fingerprint':ctx['fingerprint']")
    mv = replace(mv, "                    choice=self.check_method(values.get('method','inherit'),allow_inherit=True)",
                 """                    if draft.get('input_version')==1:
                        select_cuts.validate_inputs(draft)
                    choice=self.check_method(values.get('method','inherit'),allow_inherit=True)""")
    bundle['mv_runtime.py'] = mv
    # Reuse the exact draft snapshot used by the media check, without reading Drive twice.
    repair = section(bundle['repair.py'], "        drafts = inside(root, 'progress')", "                row['issue'] = check_cut(",
                     """        for row in info['cuts']:
            prefs = row.pop('_prefs')
            row.pop('initial',None)
            try:
                if prefs.get('_unreadable'):
                    raise ValueError('draft')
                prefs = {'reference':row['planned_reference'], **prefs}
""")
    bundle['repair.py'] = repair
    bundle['form.html'] = form(bundle['form.html'], read, replace)


def form(src, read, replace):
    def change(old,new):
        nonlocal src
        src = replace(src, old, new)

    change('<dialog id="imageDialog"', read('select_cuts.html')+'\n<dialog id="imageDialog"')
    change('</style>',read('select_cuts.css')+'\n</style>')
    change('  </aside>', '   <button id="addCut" data-project data-t="＋ カット追加|＋ Add cut"></button>\n  </aside>')
    change('<span id="section"></span>', """<select id="cutMode" data-field aria-label="生成モード / Mode"><option value="i2v">I2V</option><option value="flf2v">FLF2V</option></select><span id="section"></span><button id="removeCut" hidden data-project data-t="削除|Remove"></button>""")
    change("  $('headline').hidden=", """  $('removeCut').hidden=tab!=='one'||current()?.kind!=='extra';
  $('cutMode').hidden=tab!=='one'||!loaded;
  $('headline').hidden=""")
    change("[c.mode.toUpperCase(),c.section].filter", "[tab==='one'&&hasScene()?'':c.mode.toUpperCase(),c.section].filter")
    change("    list.append(button);$('mvCut')", """    if(c.kind==='extra'&&!list.querySelector('.extras'))list.append(text('small',t('追加カット|Extra cuts'),'extras'));
    list.append(button);$('mvCut')""")
    change("!!scene&&!!current()?.ready&&", "!!scene&&!!current()?.editable&&")
    change("const v=c.ready&&(reset||", "const v=c.editable&&(reset||")
    change("current()?.issue!=='draft'||!current()?.ready", "current()?.issue!=='draft'||!current()?.editable")
    change("  if(reset){current().issue=framePlan(c.seconds,c.padding).total>720?'padding':'';current().run_seconds=current().seconds;drawCuts();}",
           "  if(reset)await listCuts();")
    change("const issue=!c?'':target===selected?availabilityIssue(c):problem(c);",
           """const issue=!c?'':!c.ready?'missing':target!==selected?problem(c):
    c.kind==='extra'&&!$('prompt').value.trim()?'prompt':availabilityIssue(c);""")
    change("  if(['voiceChoice','engineChoice','refEnabled','refFile'].includes(e.target.id))controls();",
           "  if(['voiceChoice','engineChoice','refEnabled','refFile'].includes(e.target.id)||e.target.id==='prompt'&&current()?.kind==='extra')controls();")
    change("function validateGeneration(v){", """function validateGeneration(v){
  if(!current()?.ready)throw Error(issueLabel('missing'));""")
    change("    if(!path||id!==thumbnailEpoch||state.busy||batch)continue;",
           """    if(id!==thumbnailEpoch||state.busy||batch)continue;
    if(!path){
      if(role==='start'||scene.mode==='flf2v'){
        const add=text('button','','empty'),caption=text('span',t(label));caption.dataset.t=label;
        add.append('+ ',caption);imageEditor.bind(add,role);$('images').append(add);
      }
      continue;
    }""")
    change("  const v={...scene,voice:$('voiceChoice').value,", "  const v={...scene,voice:scene.audio_mode==='none'?'inherit':$('voiceChoice').value,")
    change("  if(v.audio_mode==='file'){v.start=$('start').value;v.end=$('end').value;}",
           """  v.song_range=[+$('start').value,+$('end').value];
  if(v.audio_mode==='file'){v.start=$('start').value;v.end=$('end').value;v.seconds=+v.end-+v.start;}""")
    change("  setChoices();$('voiceChoice').value=v.voice||'inherit';",
           "  setChoices();$('cutMode').value=v.mode;$('voiceChoice').value=v.audio_mode==='none'?'none':v.voice||'inherit';")
    change("$('fixTake').onchange=()=>", read('select_cuts.js')+"\n$('fixTake').onchange=()=>")
    return src
