// Xbox cloud workflow by LotteWS. GNU GPL v3; see LICENSE.
(function (window, document) {
  'use strict';
  const steps = [['connect','Connect'],['signin','Sign in'],['download','Download'],['operations','Operations'],['edit','Edit'],['send','Send back']];
  const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const UPLOAD_WARNING = "Uploading to Xbox will force Microsoft to close the game currently running on your console and update its save data. Save and close the game first. Otherwise, your current unsaved progress and autosave will be permanently lost.";
  const uploadNotice = () => `<div class="callout danger sgxb-upload-warning">${esc(UPLOAD_WARNING)}</div>`;
  const active = () => window.SGPlatformChoice?.getPlatform() === 'xbox';
  const T = s => window.SGI18N?.tr(s) ?? s;
  let step = 'connect', bridge, state = {}, revision = '', lastKey = '', message = '';
  let requestPending = false, expectedJob = null, cinematic = '', settled = '', leaving = false;
  const cloud = () => state.xboxCloud || {};
  const busy = () => requestPending || state.job?.status === 'running';
  function button(action, text, disabled=false) {
    return `<button type="button" class="btn${['signin','confirm','download','editor','upload'].includes(action)?' primary':''}" data-xbox-action="${action}" ${disabled?'disabled':''}>${text}</button>`;
  }
  function navMarkup() {
    const i=steps.findIndex(s=>s[0]===step);
    return `<nav class="sgxb-nav" aria-label="Xbox navigation"><button class="btn quiet" data-xbox-go="${i?steps[i-1][0]:'platform'}">← Previous</button><button class="btn quiet" data-xbox-go="platform">Choose platform</button><button class="btn quiet" data-xbox-go="${steps[Math.min(i+1,5)][0]}">Next →</button></nav>`;
  }
  function go(next) {
    if(next==='platform') {window.SGXboxSendMotion?.onLeave(); window.SGPlatformChoice.selectPlatform(null);return;}
    if(!steps.some(s=>s[0]===next)) return;
    if(step==='send'&&next!=='send') window.SGXboxSendMotion?.onLeave();
    step=next; lastKey=''; message=''; bridge?.refresh();
    if(next==='edit'&&cloud().batch&&cloud().keys&&!cloud().editorActive&&!busy()) perform('editor');
  }
  function renderStatus(el) {
    const c=cloud();
    const text=c.connected?'Xbox cloud connected':c.identity?'Confirm your Xbox account':'Xbox cloud storage';
    const html=`<span class="pill"><span class="dot ${c.connected?'ok':'wait'}"></span>${text}</span>${c.identity?`<span class="pill" data-no-i18n>${esc(c.identity.gamertag)}</span>`:''}`;
    if(el.dataset.html!==html){el.innerHTML=html;el.dataset.html=html;}
  }
  function renderRoute(el) {
    const html=steps.map(([id,name],i)=>`<li><button class="step ${step===id?'current':''}" data-xbox-go="${id}" aria-current="${step===id?'step':'false'}"><span class="n">${i+1}</span>${name}</button></li>`).join('');
    const ol=el.querySelector('ol');
    if(ol.dataset.html!==html){ol.innerHTML=html;ol.dataset.html=html;ol.style.setProperty('--count',6);}
  }
  function saveList() {
    return `<div class="sgxb-saves">${(cloud().saves||[]).map(s=>`<div class="save"><span class="t" data-no-i18n>${esc(s.title||s.slot)}</span><strong data-no-i18n>${s.percent==null?'—':esc(s.percent)+'%'}</strong><small data-no-i18n>${esc(s.slot)} · ${esc(s.savedAt)}</small></div>`).join('')}</div>`;
  }
  function localPanel() {
    return `<div class="callout info">Edits stay on this computer until you choose Send to Xbox.</div>`;
  }
  function editorSend() {
    return `${uploadNotice()}<div class="sgxb-editor-send">${button('send-edits','Send to Xbox',busy())}</div>`;
  }
  function preparedPicker() {
    const c=cloud();
    return `<div class="panel"><label for="xbox-prepared-slot">Choose a save</label><select id="xbox-prepared-slot">${(c.saves||[]).map(s=>`<option value="${esc(s.container)}">${esc(s.title||s.slot)} · ${esc(s.slot)} · ${s.percent==null?'—':esc(s.percent)+'%'}</option>`).join('')}</select><div class="row">${!c.keys?button('keys','Download the key file',busy()):''}${button('prepared-pick','Import prepared save',busy()||!c.keys||!c.saves?.length)}</div><input type="file" id="xbox-prepared-file" hidden></div>`;
  }
  function pageBody() {
    const c=cloud(), disabled=busy();
    if(step==='connect')return `<section class="title-card"><span class="chip">Step 1</span><h1>Xbox cloud storage</h1><p>Sign in to the Xbox app on this Windows PC. Your console does not need to be connected to this computer.</p><p>Close the game on Xbox and wait for cloud synchronisation before downloading or sending saves.</p><div class="row">${button('app','Open Xbox app')}${button('next','Continue')}</div></section>`;
    if(step==='signin')return `<section class="title-card"><span class="chip">Step 2</span><h1>Sign in to Xbox</h1><p>Open the Xbox app to choose or change your account, then check the account here.</p><div class="row">${button('app','Open Xbox app')}${button('signin','Check Xbox account',disabled)}</div>${c.identity?`<div class="panel"><h2>Confirm your Xbox account</h2><p data-no-i18n>${esc(c.identity.gamertag)} · ${esc(c.identity.xuid)}</p><label for="xbox-title">Game</label><select id="xbox-title">${c.games.map(g=>`<option value="${esc(g.id)}">${esc(g.name)}</option>`).join('')}</select><div class="row">${button('confirm','Use this account',disabled||!c.games.length)}</div>${!c.games.length?'<p>No GTA VI cloud storage metadata was found for this account.</p>':''}</div>`:''}</section>`;
    if(step==='download')return `<section class="title-card"><span class="chip">Step 3</span><h1>Download Xbox saves</h1><p>Download a complete backup of this account’s GTA VI cloud saves.</p><div class="row">${button('download','Download saves',disabled||!c.connected)}</div></section><div class="sgxb-download-content"><button class="sgxb-folder-button" data-xbox-action="folder" ${c.batch?'':'disabled'} aria-label="Open download directory"><img class="sgxb-folder" src="art/sgxb-folder.svg" alt=""></button><div class="sgxb-timestamp" data-no-i18n>${esc(c.batch||'—')}</div><p>${c.batch?'Download complete':'No download yet'}</p></div>${saveList()}`;
    if(step==='operations')return `<section class="title-card"><span class="chip">Step 4</span><h1>Operations</h1><p>The original download is kept intact. Prepared files belong in its editable folder.</p><div class="row">${button('backup','Save timestamped backup',disabled||!c.batch)}${button('folder','Open download directory',!c.batch)}${button('backup-folder','Open backup directory',!c.backupFolder)}</div><p class="sgxb-path" data-no-i18n>${esc(c.backupFolder||c.folder||'')}</p>${uploadNotice()}<div class="row">${button('editor',c.keys?'Open editor':'Download format keys and open editor',disabled||!c.saves?.length)}${button('upload','Send prepared files to Xbox',disabled||!c.batch)}</div></section>${saveList()}`;
    if(step==='edit')return `<section class="title-card"><span class="chip">Step 5</span><h1>Edit</h1><p>${c.batch?'Open the downloaded story saves in the editor.':'Download Xbox saves first.'}</p>${uploadNotice()}<div class="row">${button('editor',c.keys?'Open editor':'Download format keys and open editor',disabled||!c.saves?.length)}</div></section>`;
    return window.SGXboxSendMotion.renderPage()+`<div class="row sgxb-send-controls">${uploadNotice()}${button('upload','Send prepared files to Xbox',disabled||!c.batch)}</div>`;
  }
  function update(st) {
    state=st;
    const c=cloud();
    revision=JSON.stringify([c,st.job?.id,st.job?.status,st.job?.stage,requestPending,message]);
    if(!active()&&st.xboxCloudSession&&st.job?.status!=='running'&&!leaving){
      leaving=true;
      bridge?.request('/api/xbox-cloud/leave',{}).finally(()=>{leaving=false;});
    }
  }
  function errorText() {
    if(message)return message;
    const j=state.job;
    if(j?.kind?.startsWith('xbox-')&&j.status==='error')return errors[j.error?.code]||'Xbox cloud operation failed. Check the Xbox app account and try again.';
    return '';
  }
  function renderInto(main) {
    const key=step==='send'?'send':step+'|'+revision;
    if(main.dataset.xboxKey!==key || !main.querySelector('[data-sgxb-screen]')) {
      main.dataset.xboxKey=key;
      main.innerHTML=`<div class="sgxb-page" data-sgxb-screen="${step}">${navMarkup()}${pageBody()}${step==='operations'?preparedPicker():''}${step==='send'?'':`<p class="sgxb-message" role="status">${esc(errorText()|| (busy()?'Working…':''))}</p>`}</div>`;
    }
    if(step==='send')syncSend();
  }
  function syncSend() {
    const motion=window.SGXboxSendMotion,c=cloud(),t=c.transfer;
    motion.enter();
    motion.setRestoreHandler(c.canRestore&&!busy()?()=>send(true):null);
    motion.setHomeHandler(()=>go('platform'));
    const controls=document.querySelector('.sgxb-send-controls');
    if(controls) {controls.hidden=busy()||!!t&&t.status==='verified';controls.querySelector('button').disabled=busy()||!c.batch;}
    if(expectedJob==='preparing')return;
    if(t?.status==='running'&&(cinematic!==t.id||!motion.getUploading())) {cinematic=t.id;motion.startUpload();}
    if(t?.status==='verified'&&state.job?.status!=='running') {
      if(settled===t.id){if(motion.getPhase()==='ready')motion.showVerified();return;}
      if(cinematic!==t.id||!motion.getUploading()) {cinematic=t.id;motion.startUpload();}
      if(!['pending','compress','shake-light','shake-hard','flash','trophy','trophy-fade','toast-ball','toast-expand','toast-hold','toast-collapse','done'].includes(motion.getPhase()))
        motion.completeUpload().then(()=>{if(motion.getPhase()==='done')settled=t.id;});
    }
    if(t?.status==='error'||message||state.job?.kind?.startsWith('xbox-')&&state.job.status==='error')motion.failUpload(T(errorText()));
  }
  async function perform(action) {
    if(requestPending)return;
    if(action==='prepared-pick'){document.querySelector('#xbox-prepared-file')?.click();return;}
    if(action==='next'){go('signin');return;}
    if(['upload','send-edits'].includes(action)){await send(false);return;}
    requestPending=true;message='';bridge.refresh();
    try {
      if(action==='keys'){await bridge.request('/api/xbox/keys',{fetch:true});return;}
      let body={};
      if(action==='confirm')body.titleId=document.querySelector('#xbox-title')?.value||cloud().games?.[0]?.id;
      if(action==='editor')body.fetchKeys=true; // explicit button identifies the published format-key download
      if(action==='backup-folder'){action='folder';body.which='backup';}
      const out=await bridge.request('/api/xbox-cloud/'+action,body);
      if(out.job) {
        const origin=step;
        await waitJob(out.job);
        if(action==='confirm'&&step===origin)go('download');
        if(action==='editor'&&step===origin)go('edit');
      }
    } catch(e){message=errors[e.code]||e.message||'Xbox cloud operation failed. Check the Xbox app account and try again.';}
    finally{requestPending=false;bridge.refresh();}
  }
  async function importPrepared(file) {
    if(!file||busy())return;
    const container=document.querySelector('#xbox-prepared-slot')?.value;
    requestPending=true;message='';bridge.refresh();
    try {
      const response=await fetch('/api/xbox-cloud/prepared?container='+encodeURIComponent(container),{
        method:'POST',headers:{'Content-Type':'application/octet-stream'},body:file});
      const result=await response.json();
      if(!response.ok)throw new Error(errors[result.error]||'Xbox cloud operation failed. Check the Xbox app account and try again.');
      await waitJob(result.job);message='Prepared save imported.';
    }catch(e){message=e.message;}
    finally{requestPending=false;bridge.refresh();}
  }
  async function waitJob(id) {
    while(true) {
      await new Promise(r=>setTimeout(r,300));
      const st=await bridge.request('/api/state');update(st);
      if(st.job.id!==id)throw new Error('The operation changed. Check its result before retrying.');
      if(st.job.status==='running')continue;
      if(st.job.status!=='done'){const e=new Error(errors[st.job.error?.code]||'Xbox cloud operation failed. Check the Xbox app account and try again.');e.code=st.job.error?.code;throw e;}
      return;
    }
  }
  async function send(restore) {
    if(busy())return;
    if(!window.confirm(T(UPLOAD_WARNING)))return;
    expectedJob='preparing';message='';settled='';cinematic='';go('send');
    requestPending=true;window.SGXboxSendMotion.startUpload();bridge.refresh();
    try {
      if(!restore&&cloud().editorActive)await bridge.save();
      const out=await bridge.request('/api/xbox-cloud/'+(restore?'restore':'upload'),{});
      expectedJob=out.job;
      await waitJob(out.job);
    } catch(e){message=errors[e.code]||e.message;window.SGXboxSendMotion.failUpload(T(message));}
    finally{requestPending=false;expectedJob=null;bridge.refresh();}
  }
  const errors={
    xbox_windows_required:'Xbox cloud storage requires Windows and the Xbox app.',
    xbox_game_missing:'No GTA VI cloud storage metadata was found for this account.',
    xbox_not_connected:'Confirm your Xbox account first.',
    xbox_no_download:'Download Xbox saves first.',
    xbox_no_story_saves:'No editable GTA VI story saves were found in this download.',
    xbox_keys_missing:'Download the format keys before opening or sending a story save.',
    xbox_only_story_saves:'Only recognised GTA VI story saves can be sent from this editor.',
    xbox_slot_mismatch:'The prepared save belongs to a different slot or platform.',
    xbox_no_restore:'There is no verified pre-upload backup to restore.',
    xbox_readback_failed:'Cloud readback verification failed.',
    xbox_no_changes:'No local changes to upload.',
    xbox_cloud_failed:'Xbox cloud operation failed. Check the Xbox app account and try again.',
    xbox_folder_failed:'The backup directory could not be selected.'
  };
  document.addEventListener('click', e=>{
    if(!active())return;
    const nav=e.target.closest('[data-xbox-go], [data-act="go"]');
    const target=nav&&(nav.dataset.xboxGo||nav.dataset.view);
    if(nav&&!nav.disabled&&(target==='platform'||steps.some(s=>s[0]===target))){e.preventDefault();e.stopImmediatePropagation();go(target);return;}
    const b=e.target.closest('[data-xbox-action]');
    if(b&&!b.disabled){e.preventDefault();e.stopImmediatePropagation();perform(b.dataset.xboxAction);}
  },true);
  document.addEventListener('change',e=>{
    if(active()&&e.target.id==='xbox-prepared-file')importPrepared(e.target.files?.[0]);
  });
  window.SGXboxFlow=Object.freeze({steps,errors,bind:b=>{bridge=b;},update,go,getStep:()=>step,renderInto,
    renderStatus,renderRoute,uploadNotice,uploadWarning:UPLOAD_WARNING,editorNav:navMarkup,editorSend,localPanel,renderFirstStep:pageBody});
})(window,document);
