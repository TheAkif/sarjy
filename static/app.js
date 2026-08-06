// Theme toggle: dark is the default (see styles.css), persisted per browser
// in localStorage - not OS-driven, so the intended look is what a fresh
// visitor sees, but a manual choice sticks across visits.
const THEME_KEY = "sarjy_theme";
const themeToggleBtn = document.getElementById("theme-toggle");
const SUN_ICON =
  '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round">' +
  '<circle cx="12" cy="12" r="4"></circle><line x1="12" y1="2" x2="12" y2="4"></line><line x1="12" y1="20" x2="12" y2="22"></line>' +
  '<line x1="4.2" y1="4.2" x2="5.6" y2="5.6"></line><line x1="18.4" y1="18.4" x2="19.8" y2="19.8"></line>' +
  '<line x1="2" y1="12" x2="4" y2="12"></line><line x1="20" y1="12" x2="22" y2="12"></line>' +
  '<line x1="4.2" y1="19.8" x2="5.6" y2="18.4"></line><line x1="18.4" y1="5.6" x2="19.8" y2="4.2"></line></svg>';
const MOON_ICON =
  '<svg width="16" height="16" viewBox="0 0 24 24" fill="currentColor" stroke="none">' +
  '<path d="M20 14.5A8.5 8.5 0 0 1 9.5 4 8.5 8.5 0 1 0 20 14.5z"></path></svg>';

// Icon shown is the theme a click switches TO, not the current one.
function applyTheme(theme) {
  document.documentElement.setAttribute("data-theme", theme);
  if (theme === "light") {
    themeToggleBtn.innerHTML = MOON_ICON;
    themeToggleBtn.setAttribute("aria-label", "Switch to dark theme");
  } else {
    themeToggleBtn.innerHTML = SUN_ICON;
    themeToggleBtn.setAttribute("aria-label", "Switch to light theme");
  }
}

applyTheme(localStorage.getItem(THEME_KEY) || "dark");

themeToggleBtn.addEventListener("click", () => {
  const next = document.documentElement.getAttribute("data-theme") === "light" ? "dark" : "light";
  localStorage.setItem(THEME_KEY, next);
  applyTheme(next);
});

const logEl = document.getElementById("log");
const captionEl = document.getElementById("caption");
const sublineEl = document.getElementById("subline");
const youSaidEl = document.getElementById("you-said");
const stateLabelEl = document.getElementById("state-label");
const micBtn = document.getElementById("mic-btn");
const textForm = document.getElementById("text-form");
const textInput = document.getElementById("text-input");
const chipsEl = document.getElementById("chips");
const clip = document.getElementById("clip");

const IDLE_SUBLINE = "Tap the mic and talk, or pick a starting point below.";

// Avatar states: idle, listening, thinking, speaking - the <sarjy-avatar>
// Web Component (static/sarjy-avatar.js) does its own rendering/animation;
// this forwards the state and keeps the small text label (for anyone not
// picking the state up from the avatar's motion alone) in sync with it.
const STATE_LABELS = { idle: "Ready", listening: "Listening", thinking: "Thinking", speaking: "Speaking" };
function setAvatarState(state) {
  clip.setState(state);
  stateLabelEl.textContent = STATE_LABELS[state] || "Ready";
}

// Real mic level for the avatar's listening animation, via a Web Audio
// AnalyserNode on a getUserMedia stream - separate from SpeechRecognition's
// own (opaque) mic capture, per the handoff README's integration hook
// (clip.setMicLevel(v), v in 0..1, called every frame while listening).
// Acquired fresh per listen session and torn down on end, so the mic-in-use
// indicator doesn't stay lit while idle.
let micAudioCtx = null;
let micAnalyser = null;
let micStream = null;
let micDataArray = null;
let micPumpActive = false;

async function startMicLevelPump() {
  try {
    micStream = await navigator.mediaDevices.getUserMedia({ audio: true });
    micAudioCtx = new (window.AudioContext || window.webkitAudioContext)();
    const source = micAudioCtx.createMediaStreamSource(micStream);
    micAnalyser = micAudioCtx.createAnalyser();
    micAnalyser.fftSize = 512;
    micDataArray = new Uint8Array(micAnalyser.fftSize);
    source.connect(micAnalyser);
  } catch (err) {
    // No mic-level analyser (denied, unsupported, etc.) - the avatar falls
    // back to its own built-in simulated motion since setMicLevel is never
    // called, so this isn't fatal to the demo.
    console.warn("Mic level analyser unavailable, avatar will simulate:", err);
    return;
  }

  micPumpActive = true;
  const pump = () => {
    if (!micPumpActive || !micAnalyser) return;
    micAnalyser.getByteTimeDomainData(micDataArray);
    let sumSquares = 0;
    for (let i = 0; i < micDataArray.length; i++) {
      const normalized = (micDataArray[i] - 128) / 128;
      sumSquares += normalized * normalized;
    }
    const rms = Math.sqrt(sumSquares / micDataArray.length);
    clip.setMicLevel(Math.min(1, rms * 4)); // raw mic RMS reads low; boost for visible motion
    requestAnimationFrame(pump);
  };
  pump();
}

function stopMicLevelPump() {
  micPumpActive = false;
  if (micStream) {
    micStream.getTracks().forEach((track) => track.stop());
    micStream = null;
  }
  if (micAudioCtx) {
    micAudioCtx.close();
    micAudioCtx = null;
  }
  micAnalyser = null;
}

// Cross-session memory needs a stable per-browser identity with no login:
// a UUID generated once and kept in localStorage. Sent with every /chat
// call so the server can key history/flow-state by user.
const USER_ID_KEY = "sarjy_user_id";
function getUserId() {
  let id = localStorage.getItem(USER_ID_KEY);
  if (!id) {
    id = crypto.randomUUID();
    localStorage.setItem(USER_ID_KEY, id);
  }
  return id;
}
const userId = getUserId();

const SpeechRecognitionImpl = window.SpeechRecognition || window.webkitSpeechRecognition;
let recognition = null;
let listening = false;

// Debug trace: logs each SpeechRecognition lifecycle event to the console
// with a timestamp relative to recognition.start(), so it's visible which
// stage - capture starting, sound detected, speech detected, result, error
// - is actually being reached. Console-only; the status line shown to the
// user stays plain (see below) so this doesn't leak into the demo UI.
let listenStartedAt = 0;
let lastErrorMessage = "";
function traceEvent(label, detail) {
  const elapsedMs = listenStartedAt ? Math.round(performance.now() - listenStartedAt) : 0;
  console.log(detail ? `[speech +${elapsedMs}ms] ${label}: ${detail}` : `[speech +${elapsedMs}ms] ${label}`);
}

if (SpeechRecognitionImpl) {
  recognition = new SpeechRecognitionImpl();
  recognition.lang = "en-US";
  recognition.interimResults = false;
  recognition.maxAlternatives = 1;

  recognition.onstart = () => {
    listening = true;
    listenStartedAt = performance.now();
    lastErrorMessage = "";
    micBtn.classList.add("is-listening");
    micBtn.setAttribute("aria-label", "Stop listening");
    youSaidEl.style.display = "none";
    sublineEl.textContent = "Speak now - I'm picking up your voice.";
    setAvatarState("listening");
    startMicLevelPump();
    traceEvent("onstart", "recognition session began");
  };

  // Fired once the browser actually begins capturing microphone audio.
  recognition.onaudiostart = () => traceEvent("onaudiostart", "mic audio capture started");

  // Fired when the engine detects ANY sound (not necessarily speech). If
  // this never fires while you're audibly talking, the problem is almost
  // certainly upstream of the browser: wrong input device, muted mic, or
  // OS-level mic permission silently not delivering audio.
  recognition.onsoundstart = () => traceEvent("onsoundstart", "sound detected");

  // Fired when the engine believes the detected sound is speech.
  recognition.onspeechstart = () => traceEvent("onspeechstart", "speech detected");
  recognition.onspeechend = () => traceEvent("onspeechend", "speech ended");
  recognition.onsoundend = () => traceEvent("onsoundend", "sound ended");
  recognition.onaudioend = () => traceEvent("onaudioend", "mic audio capture stopped");

  recognition.onresult = (event) => {
    const transcript = event.results[0][0].transcript.trim();
    traceEvent("onresult", transcript || "(empty transcript)");
    if (transcript) {
      sendMessage(transcript);
    }
  };

  // Fires when speech was detected but the engine couldn't match it to any
  // recognizable text - distinct from onerror, and easy to miss since it
  // leaves no trace by default.
  recognition.onnomatch = () => {
    traceEvent("onnomatch", "speech detected but nothing recognizable came back");
    lastErrorMessage = "Didn't catch that - try speaking closer to the mic, or type it.";
  };

  recognition.onerror = (event) => {
    traceEvent("onerror", event.error);
    lastErrorMessage = `Mic error (${event.error}). Try typing instead.`;
    sublineEl.textContent = lastErrorMessage;
  };

  recognition.onend = () => {
    listening = false;
    micBtn.classList.remove("is-listening");
    micBtn.setAttribute("aria-label", "Talk");
    traceEvent("onend", "recognition session ended");
    stopMicLevelPump();
    // Only reset to idle if nothing else (sendMessage -> "thinking") has
    // already claimed the avatar state - onresult fires sendMessage just
    // before this, and that transition shouldn't get clobbered back.
    if (clip.state === "listening") {
      setAvatarState("idle");
      sublineEl.textContent = lastErrorMessage || IDLE_SUBLINE;
    }
  };
} else {
  micBtn.disabled = true;
  micBtn.setAttribute("aria-label", "Mic not supported");
  sublineEl.textContent = "This browser doesn't support voice input. Type below instead.";
}

micBtn.addEventListener("click", () => {
  if (!recognition || listening) return;
  try {
    recognition.start();
  } catch (err) {
    sublineEl.textContent = "Couldn't start the mic. Try typing instead.";
  }
});

textForm.addEventListener("submit", (event) => {
  event.preventDefault();
  const text = textInput.value.trim();
  if (!text) return;
  textInput.value = "";
  sendMessage(text);
});

// Suggested starting points - real phrases matching what Sarjy actually
// does (booking + general chat), sent through the real /chat call like any
// typed message. Not canned replies.
chipsEl.addEventListener("click", (event) => {
  const chip = event.target.closest(".chip");
  if (!chip) return;
  sendMessage(chip.textContent.trim());
});

// Appends to the full scrollable transcript (memory made visible - see
// loadHistory below) and also updates the hero caption/you-said line, so a
// page refresh naturally shows the latest real exchange instead of always
// resetting to the canned greeting.
function appendLine(role, text) {
  const line = document.createElement("p");
  line.className = `line ${role}`;
  line.textContent = `${role === "user" ? "You" : "Sarjy"}: ${text}`;
  logEl.appendChild(line);
  logEl.scrollTop = logEl.scrollHeight;

  if (role === "user") {
    youSaidEl.textContent = `You: ${text}`;
    youSaidEl.style.display = "block";
  } else if (role === "assistant") {
    captionEl.textContent = text;
  }
}

function speak(text) {
  if (!("speechSynthesis" in window)) {
    setAvatarState("idle");
    return;
  }
  window.speechSynthesis.cancel();
  const utterance = new SpeechSynthesisUtterance(text);
  utterance.lang = "en-US";

  utterance.onstart = () => setAvatarState("speaking");
  // Fires roughly per word in supporting browsers - real TTS word timing,
  // per the handoff README's integration hook. The avatar's own internal
  // envelope/decay handles the rest of the motion.
  utterance.onboundary = () => clip.onWordBoundary();
  utterance.onend = () => setAvatarState("idle");
  utterance.onerror = () => setAvatarState("idle");

  window.speechSynthesis.speak(utterance);
}

// Replay prior turns on load so a page refresh visibly doesn't lose the
// conversation - the same cross-session memory the server enforces via
// history replay into the LLM context, made visible in the UI too.
async function loadHistory() {
  try {
    const response = await fetch(`/history?user_id=${encodeURIComponent(userId)}`);
    if (!response.ok) return;
    const data = await response.json();
    for (const msg of data.messages) {
      if (msg.role === "user" || msg.role === "assistant") {
        appendLine(msg.role, msg.content);
      }
    }
  } catch (err) {
    // History replay is a nice-to-have; a failure here shouldn't block
    // using the app, so it's swallowed rather than surfaced.
  }
}

async function sendMessage(text) {
  appendLine("user", text);
  sublineEl.textContent = "Thinking...";
  setAvatarState("thinking");

  try {
    const response = await fetch("/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ user_id: userId, message: text }),
    });

    if (!response.ok) {
      throw new Error(`Server returned ${response.status}`);
    }

    const data = await response.json();
    appendLine("assistant", data.reply);
    speak(data.reply);
  } catch (err) {
    const fallback = "Sorry, I couldn't reach the server. Please try again.";
    appendLine("assistant", fallback);
    speak(fallback);
  } finally {
    sublineEl.textContent = IDLE_SUBLINE;
  }
}

loadHistory();
