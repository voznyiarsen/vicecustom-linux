(function (window, document) {
  'use strict';
  const SOURCE = document.currentScript?.src || document.baseURI;
  const ASSETS = Object.freeze({
    xbox: new URL('art/sgpm-xbox.svg', SOURCE).href,
    playstation: new URL('art/sgpm-playstation.svg', SOURCE).href,
  });
  let platform = null;
  let refresh = () => {};
  let selecting = false;

  function platformChoiceHTML() {
    return `<div class="sgpm sgpm-first" data-sgpm-screen="platform">
      <section class="title-card sgpm-first-heading">
        <span class="chip">Step 1</span>
        <h1>Choose your platform</h1>
      </section>
      <div class="sgpm-platforms" role="group" aria-label="Choose your platform">
        <button class="sgpm-choice sgpm-choice--xbox" type="button"
          data-sgpm-choice="xbox" aria-label="Xbox" title="Xbox">
          <span class="sgpm-art-float"><img class="sgpm-art sgpm-art--xbox" src="${ASSETS.xbox}" alt="" draggable="false"></span>
        </button>
        <button class="sgpm-choice sgpm-choice--playstation" type="button"
          data-sgpm-choice="playstation" aria-label="PlayStation" title="PlayStation">
          <span class="sgpm-art-float"><img class="sgpm-art sgpm-art--playstation" src="${ASSETS.playstation}" alt="" draggable="false"></span>
        </button>
      </div>
    </div>`;
  }

  // The original PS5 view is rendered by Save Garage's unchanged viewConnect() body.
  // The Xbox branch exposes a real integration hook, not a pretend cloud connection.
  function xboxViewHTML() {
    const integrated = window.SGXboxFlow;
    if (integrated && typeof integrated.renderFirstStep === 'function') {
      return integrated.renderFirstStep();
    }
    return '';
  }

  function selectPlatform(value) {
    if (![null,'xbox','playstation'].includes(value)) throw new TypeError('Unknown platform');
    if (value === platform) return;
    if (platform === 'xbox' && value !== 'xbox') window.SGXboxSendMotion?.onLeave();
    platform = value;
    document.dispatchEvent(new CustomEvent('sgpm:platform-selected', {detail:{platform:value}}));
    refresh();
  }
  function onChoiceClick(event) {
    const button = event.target.closest?.('[data-sgpm-choice]');
    if (!button || button.disabled) return;
    event.preventDefault();
    if (selecting) return;
    const value = button.dataset.sgpmChoice === 'reset' ? null : button.dataset.sgpmChoice;
    // A visible press response before switching view (do not cut the frame instantly).
    if (value !== null) {
      selecting = true;
      button.classList.add('sgpm-is-pressed');
      window.setTimeout(() => {
        selecting = false;
        if (button.isConnected) button.classList.remove('sgpm-is-pressed');
        selectPlatform(value);
      }, 165);
    } else selectPlatform(null);
  }
  document.addEventListener('click', onChoiceClick);
  window.SGPlatformChoice = Object.freeze({
    getPlatform: () => platform,
    setRefresh: fn => { if (typeof fn !== 'function') throw new TypeError('refresh must be a function'); refresh = fn; },
    selectPlatform,
    platformChoiceHTML,
    xboxViewHTML,
    assets: ASSETS,
  });
})(window, document);
