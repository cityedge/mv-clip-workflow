  // The preview may be on a different cut from the middle editor.
  function mayDelete(){
    return !!(folder&&cut.value&&file()?.take&&file().revision&&files(cut.value).length>1&&
      !faceMode()&&!sequence&&!listing&&!loading&&!batch&&!occupied()&&!submitting&&!session&&
      (!playingName||playingName===file().name));
  }
  function deleteControls(){
    $('rvDelete').disabled=!mayDelete();
    $('rvDelete').title=files(cut.value).length<2?t('最後の1テイクは削除できません|Keep at least one take'):
      t('選択中のテイクを削除|Delete selected take');
  }
  function confirmRemoval(info){
    const dialog=$('takeDialog'),key=info.cut+' '+takeId(info);
    $('takeQuestion').textContent=t('削除しますか？　|Delete take?  ')+key;
    $('deleteFilename').textContent=info.name;
    const labels={renders:t('元動画|Original MP4'),settings:t('生成時の設定|Take settings'),FHD:'EfRLFN FHD',WQHD:'EfRLFN WQHD',FHD2:'LiveActionSR FHD','720P':'LiveActionSR 720p',thumbnail:t('サムネイル|Thumbnail'),
      FHD_legacy:t('FHD（旧名）|FHD (legacy)'),WQHD_legacy:t('WQHD（旧名）|WQHD (legacy)')};
    $('deleteFiles').textContent=t('削除対象　|Remove  ')+info.files.map(f=>labels[f]).join(' · ');
    $('afterDelete').textContent=t('削除後の最新テイク　|Latest after deletion  ')+takeId({take:info.latest});
    return new Promise(resolve=>{
      dialog.returnValue='';
      dialog.onclose=()=>resolve(dialog.returnValue==='delete');
      $('keepTake').onclick=()=>dialog.close();
      $('deleteTake').onclick=()=>dialog.close('delete');
      dialog.showModal();
      $('keepTake').focus();
    });
  }
  $('rvDelete').onclick=()=>{
    if(!mayDelete())return;
    const clip=file(),id=cut.value,request={folder,cut:id,token:clip.token,revision:clip.revision};
    void exclusive(async()=>{
      stop(true);
      await saveDraft();
      const info=await call('mv_take_check',request);
      if(info.name!==clip.name||info.cut!==id||info.take!==clip.take||
          folder!==request.folder||file()?.token!==clip.token)return;
      if(!await confirmRemoval(info))return;
      if(!root.isConnected||folder!==request.folder||file()?.token!==clip.token)return;
      stop();
      let reply;
      try{
        reply=await call('mv_take_delete',{ticket:info.ticket});
      }finally{
        // Always refresh, including a stale confirmation or a lost acknowledgement.
        if(result?.name===clip.name||result?.source===clip.name)result=null;
        await refresh(false,reply?.latest||'',id);
        await listCuts();
        drawSources(true,selected===id?reply?.latest:'');
      }
      if(reply.cleanup_failed.length){
        notice(t('一時ファイルが残りました。フォルダを確認してください。|Check the folder for leftover temporary files. ')+reply.cleanup_failed.join(', '),true);
      }else{
        notice(id+' '+takeId(clip)+t(' を削除しました| deleted'));
      }
    });
  };
