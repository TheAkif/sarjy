const logEl = document.getElementById("log");
const statusEl = document.getElementById("status");
const micBtn = document.getElementById("mic-btn");
const textForm = document.getElementById("text-form");
const textInput = document.getElementById("text-input");

const IDLE_STATUS = "Tap the mic and talk.";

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
    micBtn.textContent = "Listening...";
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
    statusEl.textContent = lastErrorMessage;
  };

  recognition.onend = () => {
    listening = false;
    micBtn.textContent = "Talk";
    traceEvent("onend", "recognition session ended");
    statusEl.textContent = lastErrorMessage || IDLE_STATUS;
  };
} else {
  micBtn.disabled = true;
  micBtn.textContent = "Mic not supported";
  statusEl.textContent = "This browser doesn't support voice input. Type below instead.";
}

micBtn.addEventListener("click", () => {
  if (!recognition || listening) return;
  try {
    recognition.start();
  } catch (err) {
    statusEl.textContent = "Couldn't start the mic. Try typing instead.";
  }
});

textForm.addEventListener("submit", (event) => {
  event.preventDefault();
  const text = textInput.value.trim();
  if (!text) return;
  textInput.value = "";
  sendMessage(text);
});

function appendLine(role, text) {
  const line = document.createElement("p");
  line.className = `line ${role}`;
  line.textContent = `${role === "user" ? "You" : "Sarjy"}: ${text}`;
  logEl.appendChild(line);
  logEl.scrollTop = logEl.scrollHeight;
}

function speak(text) {
  if (!("speechSynthesis" in window)) return;
  window.speechSynthesis.cancel();
  const utterance = new SpeechSynthesisUtterance(text);
  utterance.lang = "en-US";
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
  statusEl.textContent = "Thinking...";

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
    statusEl.textContent = IDLE_STATUS;
  }
}

loadHistory();
