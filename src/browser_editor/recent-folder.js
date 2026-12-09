(function(root){
  'use strict';
  // The browser owns this reference; never put absolute paths in a project JSON.
  class RecentFolder {
    constructor({databaseName='mv-clip-studio-preferences',pickerId='mv-clip-project'}={}){
      this.databaseName=databaseName;this.pickerId=pickerId;
      this.handle=null;this.generation=0;this.ready=this.read();
    }
    async database(){
      return new Promise((resolve,reject)=>{
        const request=indexedDB.open(this.databaseName,1);let settled=false;
        const fail=error=>{settled=true;clearTimeout(timer);reject(error);};
        const timer=setTimeout(()=>fail(Error('Storage unavailable')),1500);
        request.onupgradeneeded=()=>request.result.createObjectStore('preferences');
        request.onsuccess=()=>{clearTimeout(timer);if(settled){request.result.close();return;}settled=true;resolve(request.result);};
        request.onerror=()=>fail(request.error);
        request.onblocked=()=>fail(Error('Storage blocked'));
      });
    }
    async read(){
      const generation=this.generation;let db;
      try{
        db=await this.database();const value=await new Promise((resolve,reject)=>{const request=db.transaction('preferences').objectStore('preferences').get('lastProject');request.onsuccess=()=>resolve(request.result);request.onerror=()=>reject(request.error);});
        if(generation===this.generation&&value?.kind==='directory'&&typeof value.getDirectoryHandle==='function')this.handle=value;
      }catch{}finally{db?.close();}
    }
    async remember(handle){
      this.handle=handle;this.generation++;let db;
      try{
        db=await this.database();await new Promise((resolve,reject)=>{const tx=db.transaction('preferences','readwrite');tx.oncomplete=resolve;tx.onerror=()=>reject(tx.error);tx.onabort=()=>reject(tx.error);tx.objectStore('preferences').put(handle,'lastProject');});return true;
      }catch{return false;}finally{db?.close();}
    }
    async pick(){
      // Read on startup, not during the click: the native picker needs user activation.
      const options={id:this.pickerId,mode:'readwrite'};if(this.handle)options.startIn=this.handle;
      try{return await window.showDirectoryPicker(options);}
      catch(e){if(options.startIn&&['TypeError','NotFoundError'].includes(e.name)){this.handle=null;return window.showDirectoryPicker({id:options.id,mode:options.mode});}throw e;}
    }
  }
  root.MVRecentFolder=RecentFolder;
})(globalThis);
