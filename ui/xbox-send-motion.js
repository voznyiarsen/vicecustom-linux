/* Xbox transfer completion motion. Activated by verified cloud readback, never by a timer alone. */
(function (window, document) {
  'use strict';
  const SOURCE = document.currentScript?.src || document.baseURI;
  const XBOX = new URL('art/sgxs-xbox.svg', SOURCE).href;
  const TROPHY = new URL('art/sgxs-trophy-fixed.webp', SOURCE).href;
  const PILL_TROPHY = new URL('art/sgxs-pill-trophy.svg', SOURCE).href;
  const ANNOUNCEMENT = 'World Interference Succeeded';
  const p = () => window.SGPlatformChoice?.getPlatform() === 'xbox' && window.SGXboxFlow?.getStep() === 'send';
  const reduce = () => window.matchMedia?.('(prefers-reduced-motion: reduce)').matches;
  let stage = 'ready';
  let uploading = false;
  let epoch = 0;
  let root = null;
  let restore = null;
  let home = null;
  let errorText = '';
  const DURATION = Object.freeze({compress:1120,trophy:550,dissolve:760,ball:160,expand:440,hold:2350,collapse:500});
  const sleep = ms => new Promise(resolve => window.setTimeout(resolve, ms));
  const isCurrent = id => epoch === id && p() && root?.isConnected;
  const image = x => String(x).replace(/[&<>"']/g,c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  function renderPage() {
    return `<section class="sgxb-page sgxs-page">
      <div class="sgxs-cinema">
        <div class="sgxs-stage" data-phase="ready" aria-label="Xbox upload animation">
          <div class="sgxs-hero" aria-hidden="true">
            <span class="sgxs-xbox-holder"><span class="sgxs-xbox-drift"><span class="sgxs-xbox-shake"><img class="sgxs-xbox-image" src="${XBOX}" alt="" draggable="false"></span></span></span>
            <span class="sgxs-trophy"><img src="${TROPHY}" alt="" draggable="false"></span>
          </div>
          <div class="sgxs-notification-space" aria-hidden="true">
            <div class="sgxs-pill"><div class="sgxs-pill-content">
              <span class="sgxs-pill-icon"><img src="${PILL_TROPHY}" alt="" draggable="false"></span>
              <span class="sgxs-pill-g">G</span>
              <span class="sgxs-pill-text" data-no-i18n>${image(ANNOUNCEMENT)}</span>
            </div></div>
          </div>
        </div>
        <p class="sgxs-error" hidden role="alert"></p>
        <div class="sgxs-actions" hidden>${window.SGXboxFlow.uploadNotice()}
          <button type="button" class="btn sgxs-btn" data-sgxs-action="restore" disabled>Restore backup</button>
          <button type="button" class="btn primary sgxs-btn" data-sgxs-action="home">Back to home</button>
        </div>
      </div>
    </section>`;
  }
  function sync() {
    const found = document.querySelector('[data-sgxb-screen="send"] .sgxs-stage');
    if (!found) {root=null;return;}
    if (root !== found) {root = found; if (stage !== 'done' && stage !== 'error') stage=uploading?'loading':'ready';}
    root.dataset.phase = stage;
    const actions = root.closest('.sgxs-cinema').querySelector('.sgxs-actions');
    actions.hidden = stage !== 'done' && stage !== 'error';
    const restoreBtn = actions.querySelector('[data-sgxs-action="restore"]');
    restoreBtn.disabled = typeof restore !== 'function';
    const err = root.closest('.sgxs-cinema').querySelector('.sgxs-error');
    err.hidden=stage!=='error';
    err.textContent=stage==='error'?errorText:'';
  }
  function enter() {
    if (!p()) return;
    sync();
  }
  function startUpload() {
    ++epoch; uploading=true;errorText='';stage='loading';sync();
  }
  async function waitForTopOfBreath(id) {
    const drift = root?.querySelector('.sgxs-xbox-drift');
    if (!drift || reduce()) return;
    // The CSS animation is 100% at iteration boundary. Ensure a full last cycle naturally finishes.
    await new Promise(resolve => {
      const finish=()=>{drift.removeEventListener('animationiteration',finish);window.clearTimeout(timeout);resolve();};
      const timeout=window.setTimeout(finish, 3650);
      drift.addEventListener('animationiteration',finish,{once:true});
    });
  }
  async function runSuccess(id) {
    await waitForTopOfBreath(id);
    if(!isCurrent(id))return;
    const advance=async (name,delay) => { if(!isCurrent(id))return false;stage=name;sync();await sleep(reduce()?1:delay);return isCurrent(id);};
    if(!await advance('compress',360))return; // approaching 50%
    if(!await advance('shake-light',270))return; // 50%: subtle shake
    if(!await advance('shake-hard',490))return; // 25%: stronger shake, ease toward 20%
    if(!await advance('flash',110))return; // 20%: sudden white
    if(!await advance('trophy',DURATION.trophy))return; // 20% -> 120% in 300ms, settles to 100%
    if(!await advance('trophy-fade',DURATION.dissolve))return;
    if(!await advance('toast-ball',DURATION.ball))return;
    if(!await advance('toast-expand',DURATION.expand))return;
    if(!await advance('toast-hold',DURATION.hold))return;
    if(!await advance('toast-collapse',DURATION.collapse))return;
    stage='done';uploading=false;sync();
  }
  function completeUpload() {
    if (!uploading) throw new Error('Cannot show Xbox success animation without an upload in progress. Call startUpload() first.');
    if (!p()) throw new Error('Navigate to Xbox Send back first.');
    const id=++epoch;stage='pending';sync();
    return runSuccess(id);
  }
  function failUpload(message) {
    ++epoch;uploading=false;stage='error';errorText=String(message || 'Upload failed.');sync();
  }
  function reset() {++epoch;uploading=false;stage='ready';errorText='';sync();}
  function showVerified() {++epoch;uploading=false;stage='done';errorText='';sync();}
  function onLeave() {++epoch;uploading=false;stage='ready';root=null;}
  document.addEventListener('click',e=>{
    const btn=e.target.closest?.('[data-sgxs-action]');
    if (!btn || !p()) return;
    e.preventDefault();e.stopImmediatePropagation();
    if (btn.disabled || !['done','error'].includes(stage))return;
    if (btn.dataset.sgxsAction==='restore' && typeof restore==='function') {
      Promise.resolve().then(restore).catch(err=>failUpload(err?.message||String(err)));
    } else if (btn.dataset.sgxsAction==='home') {
      if (typeof home==='function')home();
      else window.SGPlatformChoice?.selectPlatform(null);
    }
  },true);
  window.SGXboxSendMotion = Object.freeze({
    renderPage,sync,enter,startUpload,completeUpload,failUpload,reset,onLeave,showVerified,
    getPhase:()=>stage,getUploading:()=>uploading,
    setRestoreHandler(fn){if(fn!==null&&typeof fn!=='function')throw new TypeError('restore handler must be a function');restore=fn;sync();},
    setHomeHandler(fn){if(fn!==null&&typeof fn!=='function')throw new TypeError('home handler must be a function');home=fn;},
    assets:{xbox:XBOX,trophy:TROPHY},announcement:ANNOUNCEMENT
  });
})(window,document);
