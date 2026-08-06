// sarjy-avatar.js — drop-in, zero-dependency avatar for Sarjy.
// Serve as a static file from FastAPI and use in any HTML page:
//
//   <script src="/static/sarjy-avatar.js"></script>
//   <sarjy-avatar id="clip" state="idle"></sarjy-avatar>
//
//   const clip = document.getElementById('clip');
//   clip.setState('listening');       // 'idle' | 'listening' | 'thinking' | 'speaking'
//   clip.setMicLevel(0.7);            // 0..1, call each frame while listening (real analyser)
//   utterance.onboundary = () => clip.onWordBoundary();   // real TTS word events
//
// Theme: reads CSS custom properties from the element (with sensible defaults tuned
//   for a dark / black background):
//   --body-top, --body-bot (capsule gradient), --color-accent (halo), --halo,
//   --eye-white, --eye-pupil. Set them per light/dark as you like.

class SarjyAvatar extends HTMLElement {
  static get observedAttributes() { return ['state', 'motion']; }

  connectedCallback() {
    const uid = 'sg' + Math.random().toString(36).slice(2, 8);
    this.innerHTML = `
      <svg viewBox="0 0 200 260" width="100%" height="100%" aria-hidden="true" style="display:block;overflow:visible;filter:drop-shadow(0 8px 34px var(--halo-glow))">
        <defs>
          <linearGradient id="${uid}" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0" class="bodyTop"></stop>
            <stop offset="1" class="bodyBot"></stop>
          </linearGradient>
        </defs>
        <circle class="halo" cx="100" cy="135" r="78" opacity="0"></circle>
        <g class="clip-root">
          <rect class="body" x="50" y="70" width="100" height="132" rx="50" fill="url(#${uid})"></rect>
          <g class="eyeL">
            <circle class="sc scL" cx="83" cy="126" r="9.5"></circle>
            <circle class="pupL" cx="83" cy="126" r="3.6"></circle>
            <circle class="glL" cx="81" cy="124" r="1.3"></circle>
          </g>
          <g class="eyeR">
            <circle class="sc scR" cx="117" cy="126" r="9.5"></circle>
            <circle class="pupR" cx="117" cy="126" r="3.6"></circle>
            <circle class="glR" cx="115" cy="124" r="1.3"></circle>
          </g>
        </g>
      </svg>`;

    const $ = s => this.querySelector(s);
    const cs = getComputedStyle(this);
    const v = (name, fb) => (cs.getPropertyValue(name).trim() || fb);
    const accent  = v('--color-accent', '#7fb2e8');
    const white   = v('--eye-white', '#fbfcff');
    const pupil   = v('--eye-pupil', '#12131a');
    const bodyTop = v('--body-top', '#a3ccf5');
    const bodyBot = v('--body-bot', '#5688c4');
    $('.halo').setAttribute('fill', v('--halo', accent));
    $('.bodyTop').setAttribute('stop-color', bodyTop);
    $('.bodyBot').setAttribute('stop-color', bodyBot);
    this.style.setProperty('--halo-glow', 'color-mix(in srgb, ' + accent + ' 42%, transparent)');
    this.querySelectorAll('.sc').forEach(e => e.setAttribute('fill', white));
    this.querySelectorAll('.pupL,.pupR').forEach(e => e.setAttribute('fill', pupil));
    this.querySelectorAll('.glL,.glR').forEach(e => e.setAttribute('fill', white));

    this.E = {
      halo: $('.halo'), root: $('.clip-root'), body: $('.body'),
      eyeL: $('.eyeL'), eyeR: $('.eyeR'),
      scL: $('.scL'), scR: $('.scR'), pupL: $('.pupL'), pupR: $('.pupR'), glL: $('.glL'), glR: $('.glR'),
    };

    this.t0 = performance.now();
    this.mic = 0.12; this.micTarget = 0.12; this.micNextAt = 0;
    this.speakEnv = 0; this.speakTarget = 0; this.wordNextAt = 0;
    this.blinkActive = false; this.blinkStart = 0; this.blinkNextAt = 0; this.eyeSy = 1;
    this.state = this.getAttribute('state') || 'idle';
    this.motion = parseFloat(this.getAttribute('motion')) || 1;
    this._simMic = true;   // set false once you feed setMicLevel() from a real analyser
    const loop = () => { this.frame(); this.raf = requestAnimationFrame(loop); };
    this.raf = requestAnimationFrame(loop);
  }
  disconnectedCallback() { cancelAnimationFrame(this.raf); }
  attributeChangedCallback(n, _o, val) {
    if (n === 'state') this.state = val || 'idle';
    if (n === 'motion') this.motion = parseFloat(val) || 1;
  }

  // ── Public API ──
  setState(s) { this.state = s; this.setAttribute('state', s); }
  setMicLevel(x) { this._simMic = false; this.micTarget = Math.max(0, Math.min(1, x)); }
  onWordBoundary() { this.speakTarget = 0.6 + Math.random() * 0.4; }

  frame() {
    const now = performance.now();
    const tt = (now - this.t0) / 1000;
    const st = this.state;
    const M = this.motion;

    if (st === 'listening') {
      if (this._simMic && now >= this.micNextAt) { this.micTarget = 0.3 + Math.random() * 0.7; this.micNextAt = now + 90 + Math.random() * 120; }
    } else if (this._simMic) { this.micTarget = 0.12; }
    this.mic += (this.micTarget - this.mic) * 0.18;
    const mic = this.mic;

    if (st === 'speaking') { if (now >= this.wordNextAt) { this.onWordBoundary(); this.wordNextAt = now + 190 + Math.random() * 250; } this.speakTarget *= 0.93; }
    else this.speakTarget = 0;
    this.speakEnv += (this.speakTarget - this.speakEnv) * 0.35;
    const spk = Math.max(0, this.speakEnv);

    if (now >= this.blinkNextAt && !this.blinkActive) { this.blinkActive = true; this.blinkStart = now; this.blinkNextAt = now + 2600 + Math.random() * 3200; }
    if (this.blinkActive) { const bp = (now - this.blinkStart) / 130; if (bp >= 1) { this.blinkActive = false; this.eyeSy = 1; } else this.eyeSy = 1 - Math.sin(Math.min(bp, 1) * Math.PI) * 0.9; }

    let a = 0, dy = 0, sx = 1, sy = 1, pdx = 0, pdy = 0, sclR = 9.5, halo = 0, haloR = 78;
    if (st === 'idle') {
      dy = 3 * M * Math.sin(tt * 1.4); a = 2.2 * M * Math.sin(tt * 0.9);
      pdx = 1.2 * Math.sin(tt * 0.6); pdy = 0.8 * Math.sin(tt * 0.8);
    } else if (st === 'listening') {
      a = -7 - 2 * mic; dy = -3 * M * mic; sx = 1 + 0.02 * mic; sy = 1 + 0.03 * mic;
      sclR = 12; pdy = 2; halo = 0.06 + 0.07 * mic; haloR = 78 + 14 * mic;
    } else if (st === 'thinking') {
      a = 4 + 4 * Math.sin(tt * 0.8); dy = 2 * Math.sin(tt * 1.6);
      pdx = 3.6 * Math.sin(tt * 1.1); pdy = -3.4;
    } else {
      dy = -10 * M * spk; sy = 1 + 0.10 * spk; sx = 1 - 0.05 * spk;
      a = 3 * Math.sin(tt * 6) * spk; pdy = 0.5; halo = 0.06 + 0.08 * spk; haloR = 78 + 16 * spk;
    }

    const E = this.E, px = 100, py = 200;
    E.root.setAttribute('transform', `translate(0,${dy}) translate(${px},${py}) rotate(${a}) scale(${sx},${sy}) translate(${-px},${-py})`);
    E.halo.setAttribute('opacity', halo); E.halo.setAttribute('r', haloR);
    E.scL.setAttribute('r', sclR); E.scR.setAttribute('r', sclR);
    const lx = 83 + pdx, rx = 117 + pdx, ey = 126 + pdy;
    E.pupL.setAttribute('cx', lx); E.pupL.setAttribute('cy', ey);
    E.pupR.setAttribute('cx', rx); E.pupR.setAttribute('cy', ey);
    E.glL.setAttribute('cx', lx - 2); E.glL.setAttribute('cy', ey - 2);
    E.glR.setAttribute('cx', rx - 2); E.glR.setAttribute('cy', ey - 2);
    const bt = `translate(0,${126 * (1 - this.eyeSy)}) scale(1,${this.eyeSy})`;
    E.eyeL.setAttribute('transform', bt); E.eyeR.setAttribute('transform', bt);
  }
}
customElements.define('sarjy-avatar', SarjyAvatar);
