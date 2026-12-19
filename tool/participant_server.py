"""Participant tablet server for the evaluation-protocol study tool.

Run it on the researcher's computer:   python participant_server.py
Then open the address it prints on the participant's tablet (same network), and press
"Connect" in tab 4 of the study tool (browser or desktop version) on this computer.

Only the Python standard library is used. The researcher's tool talks to the server from
this computer only; the tablet can only read the screen it should show and send button
presses and questionnaire answers. Nothing is stored here: the researcher's tool records
everything in the project file.
"""
import json
import socket
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

PORT = 8765


class Hub:
    def __init__(self):
        self.lock = threading.Lock()
        self.state = {"screen": "wait", "text": "Please wait."}
        self.seq = 1
        self.t_enabled = None
        self.events = []
        self.tablet_seen = 0.0

    def set_state(self, st):
        with self.lock:
            self.seq += 1
            st = dict(st)
            st["seq"] = self.seq
            if st.get("screen") == "trial" and st.get("buttons"):
                if not (self.state.get("screen") == "trial" and self.state.get("buttons")
                        and self.state.get("trial_id") == st.get("trial_id") and self.state.get("run") == st.get("run")):
                    self.t_enabled = time.time()
            self.state = st
            return self.seq

    def add_event(self, ev):
        with self.lock:
            ev = dict(ev)
            ev["t"] = time.time()
            # the tablet measures the response time itself, from the moment its buttons became active;
            # the server's own clock is the fallback (it includes the network delay and any countdown)
            if ev.get("type") == "response" and ev.get("rt_s") is None and ev.get("choice") != "timeout" \
                    and self.t_enabled is not None \
                    and self.state.get("screen") == "trial" and ev.get("trial_id") == self.state.get("trial_id"):
                ev["rt_s"] = round(ev["t"] - self.t_enabled, 3)
            ev["n"] = len(self.events) + 1
            self.events.append(ev)
            return ev["n"]


HUB = Hub()


def lan_address():
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("10.255.255.255", 1))  # no packet is sent; this only picks the outgoing interface
        ip = s.getsockname()[0]
        s.close()
        return ip
    except OSError:
        return socket.gethostbyname(socket.gethostname())


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _local(self):
        return self.client_address[0] in ("127.0.0.1", "::1", "::ffff:127.0.0.1")

    def _send(self, code, body, ctype="application/json"):
        data = body if isinstance(body, bytes) else body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype + "; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Private-Network", "true")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_OPTIONS(self):
        self.send_response(204)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.send_header("Access-Control-Allow-Private-Network", "true")
        self.end_headers()

    def _body(self):
        n = int(self.headers.get("Content-Length") or 0)
        try:
            return json.loads(self.rfile.read(n).decode("utf-8") or "{}")
        except ValueError:
            return None

    def do_GET(self):
        path, _, query = self.path.partition("?")
        if path in ("/", "/index.html"):
            return self._send(200, PAGE, "text/html")
        if path == "/api/state":
            HUB.tablet_seen = time.time()
            with HUB.lock:
                return self._send(200, json.dumps(HUB.state))
        if path == "/api/status":
            if not self._local():
                return self._send(403, '{"error": "researcher only"}')
            seen = (time.time() - HUB.tablet_seen) if HUB.tablet_seen else None
            return self._send(200, json.dumps({"ok": True, "url": f"http://{lan_address()}:{PORT}/",
                                               "tablet_seen_s": seen, "seq": HUB.seq, "events": len(HUB.events)}))
        if path == "/api/events":
            if not self._local():
                return self._send(403, '{"error": "researcher only"}')
            after = 0
            for kv in query.split("&"):
                if kv.startswith("after="):
                    after = int(kv[6:] or 0)
            with HUB.lock:
                return self._send(200, json.dumps([e for e in HUB.events if e["n"] > after]))
        return self._send(404, '{"error": "not found"}')

    def do_POST(self):
        body = self._body()
        if body is None:
            return self._send(400, '{"error": "bad json"}')
        if self.path == "/api/state":
            if not self._local():
                return self._send(403, '{"error": "researcher only"}')
            return self._send(200, json.dumps({"seq": HUB.set_state(body)}))
        if self.path == "/api/event":
            if body.get("type") not in ("response", "answers"):
                return self._send(400, '{"error": "unknown event"}')
            return self._send(200, json.dumps({"n": HUB.add_event(body)}))
        return self._send(404, '{"error": "not found"}')


def start(port=PORT, background=False):
    srv = ThreadingHTTPServer(("0.0.0.0", port), Handler)
    if background:
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        return srv
    print(f"Participant tablet server running.\n\n  On the tablet, open:   http://{lan_address()}:{port}/\n"
          f"  In the study tool on this computer: tab 4, Connect.\n\nKeep this window open during the session; "
          f"close it (or press Ctrl+C) afterwards.")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    return srv


PAGE = r"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, maximum-scale=1, user-scalable=no">
<title>Study</title>
<style>
*{box-sizing:border-box} html,body{margin:0;height:100%}
body{font:22px/1.4 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif;color:#1d2430;background:#f4f6f9;-webkit-user-select:none;user-select:none}
#app{min-height:100%;display:flex;flex-direction:column;align-items:center;justify-content:center;padding:24px}
.msg{font-size:30px;text-align:center;color:#3b4554;max-width:900px}
.dec{font-size:34px;font-weight:650;text-align:center;margin:8px 0 14px}
.expl{font-size:26px;background:#fff;border:1px solid #d9dee6;border-radius:14px;padding:16px 22px;max-width:900px;margin-bottom:26px}
.btns{display:flex;gap:28px;width:100%;max-width:1000px}
.btns button{flex:1;font-size:40px;font-weight:700;padding:56px 10px;border-radius:22px;border:3px solid #2c3e66;background:#fff;color:#2c3e66}
.btns button.b2{border-color:#6a3d7a;color:#6a3d7a}
.btns button:disabled{opacity:.35}
.btns button.chosen{background:#2c3e66;color:#fff}.btns button.b2.chosen{background:#6a3d7a;color:#fff}
.timer{margin-top:18px;font-size:20px;color:#5b6575;width:100%;max-width:1000px;text-align:center}
.bar{height:10px;border-radius:5px;background:#dfe4ec;overflow:hidden}.bar i{display:block;height:100%;background:#2c3e66;transition:width .1s linear}
.ready{display:flex;flex-direction:column;align-items:center;gap:10px}.ready .rt{font-size:38px;font-weight:700;color:#2c3e66}
.rbg{fill:none;stroke:#dfe4ec;stroke-width:14}.rfg{fill:none;stroke:#2c3e66;stroke-width:14;stroke-linecap:round;transform:rotate(-90deg);transform-origin:100px 100px}
#rnum{font-size:64px;font-weight:700;fill:#2c3e66}
.fb{font-size:34px;font-weight:650;text-align:center;max-width:900px}
.fbwrap{display:flex;flex-direction:column;align-items:center;gap:18px;padding:34px 40px;border-radius:22px;border:4px solid transparent;transition:background-color .6s,border-color .6s}
.fbwrap.good{background:#e3f5ec;border-color:#1f9d6b}.fbwrap.bad{background:#fde8e7;border-color:#d6453d}
.fbwrap.calm{background:transparent;border-color:transparent}
.fbicon{font-size:72px;font-weight:800;line-height:1}.fbwrap.good .fbicon{color:#1f9d6b}.fbwrap.bad .fbicon{color:#d6453d}
.counter{font-size:24px;color:#3b4554;background:#fff;border:1px solid #d9dee6;border-radius:12px;padding:8px 18px}
.choose{width:100%;max-width:1000px;text-align:center}.choose .cp{font-size:26px;margin-bottom:14px}
.cbtns{display:flex;flex-wrap:wrap;gap:16px;justify-content:center}
.cbtns button{font-size:30px;font-weight:650;padding:30px 26px;min-width:180px;border-radius:18px;border:3px solid #6a3d7a;background:#fff;color:#6a3d7a}
.cbtns button.chosen{background:#6a3d7a;color:#fff}.cbtns button:disabled{opacity:.45}
form{width:100%;max-width:1000px}
h2{font-size:26px;margin:0 0 12px}
.q{background:#fff;border:1px solid #d9dee6;border-radius:12px;padding:12px 14px;margin:10px 0}
.q .t{margin-bottom:8px}
.opts{display:flex;flex-wrap:wrap;gap:8px}
.opts label{display:inline-flex;align-items:center;justify-content:center;min-width:56px;padding:10px 14px;border:2px solid #b9c1cd;border-radius:10px;background:#fff;font-size:22px}
.opts input{display:none}
.opts input:checked+span{font-weight:700}
.opts label.on{border-color:#2c3e66;background:#e3ecfb}
.opts.col{flex-direction:column}.opts.col label{justify-content:flex-start}
input[type=number],input[type=text]{font-size:26px;padding:8px 12px;width:9em;border:2px solid #b9c1cd;border-radius:10px}
.nav{display:flex;justify-content:space-between;margin-top:16px}
.nav button{font-size:24px;padding:14px 34px;border-radius:12px;border:2px solid #2c3e66;background:#2c3e66;color:#fff}
.nav button.sec{background:#fff;color:#2c3e66}
.hint{color:#5b6575;font-size:18px}
.err{color:#b42318;font-size:20px;min-height:1.4em}
.conn{position:fixed;bottom:6px;right:10px;font-size:13px;color:#9aa3b0}
#spk{position:fixed;top:14px;right:14px;z-index:10;display:none;align-items:center;gap:10px;font:600 20px system-ui,sans-serif;padding:12px 18px;border-radius:16px;border:3px solid #2c3e66;background:#fff;color:#2c3e66;min-height:64px}
#spk.show{display:inline-flex}#spk.on{background:#2c3e66;color:#fff}#spk svg{width:36px;height:36px}
</style></head><body><div id="app"><div class="msg">Connecting...</div></div><div class="conn" id="conn"></div>
<button id="spk" type="button" aria-pressed="false" aria-label="Read aloud: off"></button>
<script>
"use strict";
let cur = null, seq = 0, sentTrial = null, formState = null, timerId = null, lastOk = Date.now();
const app = document.getElementById("app");
const esc = (s) => String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
async function post(body) {
  for (let i = 0; i < 5; i++) {
    try { const r = await fetch("/api/event", { method: "POST", headers: { "Content-Type": "text/plain" }, body: JSON.stringify(body) }); if (r.ok) return true; } catch (e) { /* retry */ }
    await new Promise((r) => setTimeout(r, 400));
  }
  return false;
}
async function poll() {
  try {
    const r = await fetch("/api/state", { cache: "no-store" });
    const st = await r.json(); lastOk = Date.now();
    document.getElementById("conn").textContent = "";
    if (st.seq !== seq) { seq = st.seq; show(st); }
  } catch (e) {
    if (Date.now() - lastOk > 3000) document.getElementById("conn").textContent = "connection lost, retrying...";
  }
  setTimeout(poll, 300);
}
// ---------------- outcome signal (version 3.21): a short tone, generated here; no sound files
let audio = null, soundWanted = false, lastSignal = 0;
function unlockAudio() {
  if (!soundWanted) return;
  try {
    if (!audio) audio = new (window.AudioContext || window.webkitAudioContext)();
    if (audio.state === "suspended") audio.resume();
  } catch (e) { audio = null; }
}
document.addEventListener("pointerdown", unlockAudio, true);
function tone(kind) {
  window.__tones = (window.__tones || []).concat([kind]);   // for the automated tests
  if (!audio) return;
  const t0 = audio.currentTime + 0.01, g = audio.createGain(), o = audio.createOscillator();
  o.connect(g); g.connect(audio.destination);
  if (kind === "good") {        // soft, short rising tone
    o.type = "sine"; o.frequency.setValueAtTime(660, t0); o.frequency.setValueAtTime(880, t0 + 0.12);
    g.gain.setValueAtTime(0.0001, t0); g.gain.exponentialRampToValueAtTime(0.18, t0 + 0.02); g.gain.exponentialRampToValueAtTime(0.0001, t0 + 0.3);
    o.start(t0); o.stop(t0 + 0.32);
  } else {                      // short low buzz, clearly not an alarm
    o.type = "square"; o.frequency.setValueAtTime(140, t0);
    g.gain.setValueAtTime(0.0001, t0); g.gain.exponentialRampToValueAtTime(0.12, t0 + 0.02); g.gain.setValueAtTime(0.12, t0 + 0.3); g.gain.exponentialRampToValueAtTime(0.0001, t0 + 0.4);
    o.start(t0); o.stop(t0 + 0.42);
  }
}
function showFeedback(st) {
  const sig = st.signal === "good" || st.signal === "bad" ? st.signal : "";
  const cnt = st.counter && st.counter.label ? `<div class="counter" id="counter">${esc(st.counter.label)}: <b>${esc(st.counter.value)}</b></div>` : "";
  app.innerHTML = `<div class="fbwrap ${sig}" id="fbw">${sig ? `<div class="fbicon" id="fbicon">${sig === "good" ? "&#10003;" : "&#10007;"}</div>` : ""}` +
    `<div class="fb">${esc(st.text)}</div>${cnt}</div>`;
  setTimeout(() => { if (cur === st) speakScreen(st); }, sig ? 450 : 0);   // after the tone
  if (sig && st.seq !== lastSignal) {
    lastSignal = st.seq;
    tone(sig);
    setTimeout(() => { const w = document.getElementById("fbw"); if (w && cur === st) w.classList.add("calm"); }, 2000);   // steady color for 2 s, no flashing
  }
}
// ---------------- read aloud (version 3.22): the browser's own English voice; no sound files
// mode from the researcher's tool: "off" (no button), "choice" (speaker button, starts off) or "always" (no button)
let speakMode = "off", speakOn = false, spokenKey = null, voice = null;
const spk = document.getElementById("spk"), synth = window.speechSynthesis || null;
try { speakOn = localStorage.getItem("hri_read_aloud") === "on"; } catch (e) { /* storage may be blocked */ }
const ICON_ON = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M11 5 6 9H3v6h3l5 4z" fill="currentColor"/><path d="M15.5 8.5a5 5 0 0 1 0 7M18.5 5.5a9 9 0 0 1 0 13"/></svg>';
const ICON_OFF = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M11 5 6 9H3v6h3l5 4z" fill="currentColor"/><path d="m16 9 6 6M22 9l-6 6"/></svg>';
const speaking = () => speakMode === "always" || (speakMode === "choice" && speakOn);
function pickVoice() {
  if (!synth) return null;
  const vs = synth.getVoices().filter((v) => /^en([-_]|$)/i.test(v.lang));
  return vs.find((v) => /^en[-_](US|GB)/i.test(v.lang) && v.localService) || vs.find((v) => v.localService) || vs[0] || null;
}
if (synth && "onvoiceschanged" in synth) synth.onvoiceschanged = () => { voice = pickVoice(); };
function stopSpeech() { if (synth) synth.cancel(); }
function say(text) {
  text = String(text || "").trim();
  if (!text || !speaking()) return;
  window.__spoken = (window.__spoken || []).concat([text]);   // for the automated tests
  if (!synth) return;
  synth.cancel();
  const u = new SpeechSynthesisUtterance(text);
  if (!voice) voice = pickVoice();
  if (voice) u.voice = voice;
  u.lang = voice ? voice.lang : "en-US"; u.rate = 1;
  synth.speak(u);
}
// what the current screen says aloud; key keeps a screen from being read twice
const sentences = (parts) => parts.map((x) => String(x || "").trim()).filter(Boolean).map((x) => (/[.!?:]$/.test(x) ? x : x + ".")).join(" ");
function speechFor(st) {
  if (!st) return null;
  if (st.screen === "trial" && st.buttons) return { key: "t" + st.trial_id + "#" + (st.run || 0), text: sentences([st.decision, st.explanation]) };
  if (st.screen === "feedback") return { key: "f" + st.seq, text: sentences([st.text, st.counter && st.counter.label ? `${st.counter.label}: ${st.counter.value}` : ""]) };
  return null;
}
function speakScreen(st, force) {
  const s = speechFor(st);
  if (!s || !s.text || (!force && s.key === spokenKey)) return;
  spokenKey = s.key; say(s.text);
}
function drawSpk() {
  spk.classList.toggle("show", speakMode === "choice");
  spk.classList.toggle("on", speakOn);
  spk.setAttribute("aria-pressed", String(speakOn));
  spk.setAttribute("aria-label", "Read aloud: " + (speakOn ? "on" : "off"));
  spk.innerHTML = (speakOn ? ICON_ON : ICON_OFF) + `<span>${speakOn ? "Read aloud on" : "Read aloud off"}</span>`;
}
spk.addEventListener("click", () => {
  speakOn = !speakOn;
  try { localStorage.setItem("hri_read_aloud", speakOn ? "on" : "off"); } catch (e) { /* ignore */ }
  drawSpk();
  if (!speakOn) { stopSpeech(); return; }
  // read the screen that is up now (inside the press, so browsers that need a press allow the voice)
  if (cur && (cur.screen === "feedback" || (cur.screen === "trial" && cur.buttons && Date.now() >= revealAt))) speakScreen(cur, true);
  else if (synth) { const u = new SpeechSynthesisUtterance(" "); u.volume = 0; synth.speak(u); }
});
// "always": browsers that need a first press before speaking get it from the participant's first tap
document.addEventListener("pointerdown", () => {
  if (speakMode !== "always" || !synth || window.__speechUnlocked) return;
  window.__speechUnlocked = true; const u = new SpeechSynthesisUtterance(" "); u.volume = 0; synth.speak(u);
}, true);
drawSpk();
let revealAt = 0;
function show(st) {
  clearInterval(timerId);
  if (st.sound) soundWanted = true;
  const m = st.read_aloud === "choice" || st.read_aloud === "always" ? st.read_aloud : (st.screen === "trial" || st.screen === "feedback" ? "off" : speakMode);
  if (m !== speakMode) { speakMode = m; drawSpk(); if (m === "off") stopSpeech(); }
  if (st.screen !== "trial" && st.screen !== "feedback") stopSpeech();
  if (st.screen === "form" && formState && cur && cur.screen === "form" && cur.form_id === st.form_id) { cur = st; return; }
  cur = st;
  if (st.screen === "wait" || st.screen === "done") { formState = null; app.innerHTML = `<div class="msg">${esc(st.text || "Please wait.")}</div>`; return; }
  if (st.screen === "feedback") return showFeedback(st);
  if (st.screen === "trial") return showTrial(st);
  if (st.screen === "form") return showForm(st);
}
let tStart = null, cdId = null, pendingReject = null;
function showTrial(st) {
  const [la, lr] = st.labels || ["Accept", "Reject"];
  clearInterval(timerId); clearInterval(cdId);
  if (!st.buttons) { tStart = null; app.innerHTML = `<div class="msg">${esc(st.wait_text || "Please watch the robot.")}</div>`; return; }
  const key = st.trial_id + "#" + (st.run || 0);
  if (!tStart || tStart.id !== key) tStart = { id: key, t0: Date.now() };
  const cd = (+st.countdown_s || 0) * 1000, delay = (+st.buttons_after_s || 0) * 1000;
  const tReveal = tStart.t0 + cd, tOpen = tReveal + delay, tEnd = tOpen + (+st.window_s || 0) * 1000;
  revealAt = tReveal;
  const chosen = sentTrial && sentTrial.id === key ? sentTrial.choice : null;
  const choices = Array.isArray(st.choices) && st.choices.length ? st.choices : null;
  const send = async (choice, own) => {
    if (sentTrial && sentTrial.id === key) return;
    const pend = pendingReject && pendingReject.id === key ? pendingReject : null;
    const tResp = choice === "reject" && pend ? pend.t : Date.now();
    const rt = choice === "timeout" ? null : Math.max(0, (tResp - tOpen) / 1000);
    sentTrial = { id: key, choice, own: own || null };
    clearInterval(timerId);
    const ba = document.getElementById("ba"), br = document.getElementById("br"), tm = document.getElementById("tm");
    if (ba) { ba.disabled = br.disabled = true; if (choice !== "timeout") document.getElementById(choice === "accept" ? "ba" : "br").classList.add("chosen"); }
    app.querySelectorAll(".cbtns button").forEach((b) => { b.disabled = true; if (own && b.dataset.v === own) b.classList.add("chosen"); });
    if (tm) tm.textContent = choice === "timeout" ? "Time is up." : "Answer sent.";
    const ev = { type: "response", trial_id: st.trial_id, run: st.run || 0, choice, rt_s: rt === null ? null : Math.round(rt * 1000) / 1000 };
    if (own) { ev.own_choice = own; ev.choice_rt_s = Math.round(Math.max(0, (Date.now() - tResp) / 1000) * 1000) / 1000; }
    if (choice === "timeout" && pend) ev.rejected_without_choice = true;
    if (speakMode !== "off") ev.read_aloud = speaking();
    await post(ev);
  };
  // after a reject, the participant chooses their own answer within the same window
  const showChoices = () => {
    const done = sentTrial && sentTrial.id === key ? sentTrial : null;
    app.innerHTML = (st.decision ? `<div class="dec">${esc(st.decision)}</div>` : "") +
      `<div class="choose"><div class="cp">${esc(st.choice_prompt || "Your own choice:")}</div><div class="cbtns">` +
      choices.map((c) => `<button data-v="${esc(c)}" class="${done && done.own === c ? "chosen" : ""}" ${done ? "disabled" : ""}>${esc(c)}</button>`).join("") +
      `</div></div><div class="timer" id="tm"></div>`;
    app.querySelectorAll(".cbtns button").forEach((b) => { b.onclick = () => send("reject", b.dataset.v); });
    if (done) { document.getElementById("tm").textContent = done.choice === "timeout" ? "Time is up." : "Answer sent."; return; }
    const tick = () => {
      const now = Date.now(), tm = document.getElementById("tm");
      if (!tm) return clearInterval(timerId);
      if (st.window_s && now >= tEnd) { clearInterval(timerId); tm.textContent = "Time is up."; send("timeout"); return; }
      if (st.window_s) { const f = Math.max(0, (tEnd - now) / (tEnd - tOpen)); tm.innerHTML = `<div class="bar"><i style="width:${(f * 100).toFixed(1)}%"></i></div>`; }
    };
    tick(); clearInterval(timerId); timerId = setInterval(tick, 100);
  };
  const onReject = () => {
    if (!choices) return send("reject");
    if (sentTrial && sentTrial.id === key) return;
    if (!pendingReject || pendingReject.id !== key) pendingReject = { id: key, t: Date.now() };
    showChoices();
  };
  const reveal = () => {
    revealAt = 0;
    if (!chosen) speakScreen(st);
    app.innerHTML = (st.decision ? `<div class="dec">${esc(st.decision)}</div>` : "") + (st.explanation ? `<div class="expl">${esc(st.explanation)}</div>` : "") +
      `<div class="btns"><button id="ba" disabled class="${chosen === "accept" ? "chosen" : ""}">${esc(la)}</button>` +
      `<button id="br" disabled class="b2 ${chosen === "reject" ? "chosen" : ""}">${esc(lr)}</button></div><div class="timer" id="tm"></div>`;
    document.getElementById("ba").onclick = () => send("accept");
    document.getElementById("br").onclick = onReject;
    if (choices && ((pendingReject && pendingReject.id === key) || (chosen === "reject"))) return showChoices();
    if (chosen) { document.getElementById("tm").textContent = chosen === "timeout" ? "Time is up." : "Answer sent."; return; }
    const tick = () => {
      const now = Date.now(), tm = document.getElementById("tm"), ba = document.getElementById("ba"), br = document.getElementById("br");
      if (!tm) return clearInterval(timerId);
      if (now < tOpen) { ba.disabled = br.disabled = true; tm.textContent = ""; return; }
      if (st.window_s && now >= tEnd) { clearInterval(timerId); ba.disabled = br.disabled = true; tm.textContent = "Time is up."; send("timeout"); return; }
      ba.disabled = br.disabled = false;
      if (st.window_s) { const f = Math.max(0, (tEnd - now) / (tEnd - tOpen)); tm.innerHTML = `<div class="bar"><i style="width:${(f * 100).toFixed(1)}%"></i></div>`; }
    };
    tick(); timerId = setInterval(tick, 100);
  };
  if (Date.now() >= tReveal || chosen) return reveal();
  const R = 70, C = 2 * Math.PI * R;
  app.innerHTML = `<div class="ready"><div class="rt">Get ready</div><svg width="200" height="200" viewBox="0 0 200 200"><circle cx="100" cy="100" r="${R}" class="rbg"/><circle cx="100" cy="100" r="${R}" class="rfg" id="rfg" stroke-dasharray="${C}" stroke-dashoffset="0"/><text x="100" y="118" text-anchor="middle" id="rnum"></text></svg></div>`;
  const step = () => {
    const left = tReveal - Date.now();
    if (left <= 0) { clearInterval(cdId); return reveal(); }
    document.getElementById("rnum").textContent = Math.ceil(left / 1000);
    document.getElementById("rfg").setAttribute("stroke-dashoffset", (C * (1 - left / cd)).toFixed(1));
  };
  step(); cdId = setInterval(step, 50);
}
// ---------------- questionnaires
function showForm(st) {
  formState = { page: 0, answers: {}, form_id: st.form_id };
  renderPage();
}
function renderPage() {
  const pages = cur.pages, i = formState.page, pg = pages[i], a = formState.answers;
  let h = `<form onsubmit="return false"><h2>${esc(pg.title || "")}</h2>`;
  if (pg.intro) h += `<p class="hint">${esc(pg.intro)}</p>`;
  if (pg.kind === "mdmt") {
    h += `<p class="hint"><b>0 = not at all, 7 = very.</b> Choose "Does not fit" if the word does not apply to a robot.</p>`;
    for (const it of pg.items) {
      const v = (a.mdmt || {})[it];
      h += `<div class="q"><div class="t"><b>${esc(it)}</b></div><div class="opts">` +
        [0, 1, 2, 3, 4, 5, 6, 7, "DNF"].map((x) => `<label class="${String(v) === String(x) ? "on" : ""}"><input type="radio" name="m_${esc(it)}" value="${x}" ${String(v) === String(x) ? "checked" : ""}><span>${x === "DNF" ? "Does not fit" : x}</span></label>`).join("") + `</div></div>`;
    }
  } else if (pg.kind === "estimate") {
    h += `<div class="q"><div class="t">${esc(pg.question)}</div><input type="number" id="est" min="0" max="${pg.n}" inputmode="numeric" value="${a.estimate ?? ""}"></div>`;
  } else if (pg.kind === "probe") {
    for (const q of pg.items) {
      const v = (a.probe || {})[q.id];
      h += `<div class="q"><div class="t">${esc(q.question)}</div><div class="opts col">` +
        q.options.map((o) => `<label class="${v === o ? "on" : ""}"><input type="radio" name="p_${esc(q.id)}" value="${esc(o)}" ${v === o ? "checked" : ""}><span>${esc(o)}</span></label>`).join("") + `</div></div>`;
    }
  } else if (pg.kind === "ess") {
    const lab = ["I disagree strongly", "I disagree somewhat", "I'm neutral about it", "I agree somewhat", "I agree strongly"];
    pg.items.forEach((it, j) => {
      const v = (a.ess || [])[j];
      h += `<div class="q"><div class="t">${esc(it)}</div><div class="opts">` +
        [1, 2, 3, 4, 5].map((x) => `<label class="${v === x ? "on" : ""}"><input type="radio" name="e_${j}" value="${x}" ${v === x ? "checked" : ""}><span>${lab[x - 1]}</span></label>`).join("") + `</div></div>`;
    });
  } else if (pg.kind === "after") {
    h += `<div class="q"><div class="t">Your age (years)</div><input type="number" id="age" min="16" max="110" inputmode="numeric" value="${esc(a.age ?? "")}"></div>`;
    h += `<div class="q"><div class="t">Your gender (optional)</div><input type="text" id="gender" value="${esc(a.gender ?? "")}"></div>`;
    h += `<div class="q"><div class="t">How much experience do you have with robots?</div><div class="opts">` +
      ["none", "a little", "some", "a lot"].map((o) => `<label class="${a.robot_experience === o ? "on" : ""}"><input type="radio" name="rx" value="${o}" ${a.robot_experience === o ? "checked" : ""}><span>${o}</span></label>`).join("") + `</div></div>`;
    h += `<div class="q"><div class="t">${esc(pg.stake_question || "How much did gaining or losing points matter to you?")}</div><div class="opts">` +
      ["1", "2", "3", "4", "5"].map((o) => `<label class="${a.stake_check === o ? "on" : ""}"><input type="radio" name="sk" value="${o}" ${a.stake_check === o ? "checked" : ""}><span>${o}</span></label>`).join("") +
      `</div><p class="hint">1 = not at all, 5 = very much</p></div>`;
  }
  h += `<div class="err" id="err"></div><div class="nav">${i > 0 ? `<button class="sec" id="back">Back</button>` : "<span></span>"}<button id="next">${i < pages.length - 1 ? "Next" : "Done"}</button></div></form>`;
  app.innerHTML = h;
  app.querySelectorAll(".opts input").forEach((r) => r.addEventListener("change", () => {
    r.closest(".opts").querySelectorAll("label").forEach((l) => l.classList.remove("on"));
    r.closest("label").classList.add("on");
  }));
  if (i > 0) document.getElementById("back").onclick = () => { read(pg, false); formState.page--; renderPage(); };
  document.getElementById("next").onclick = async () => {
    if (!read(pg, true)) return;
    if (i < pages.length - 1) { formState.page++; renderPage(); window.scrollTo(0, 0); return; }
    document.getElementById("next").disabled = true;
    const ok = await post({ type: "answers", form_id: formState.form_id, answers: formState.answers });
    if (ok) { app.innerHTML = `<div class="msg">Thank you. Please wait for the experimenter.</div>`; }
    else { document.getElementById("err").textContent = "Could not send. Please tell the experimenter."; document.getElementById("next").disabled = false; }
  };
  window.scrollTo(0, 0);
}
function read(pg, strict) {
  const a = formState.answers, err = document.getElementById("err");
  const val = (name) => { const c = app.querySelector(`input[name="${name}"]:checked`); return c ? c.value : null; };
  let missing = 0;
  if (pg.kind === "mdmt") { a.mdmt = a.mdmt || {}; for (const it of pg.items) { const v = val("m_" + it); if (v === null) missing++; else a.mdmt[it] = v === "DNF" ? "DNF" : +v; } }
  else if (pg.kind === "estimate") { const v = document.getElementById("est").value; if (v === "" || !(+v >= 0 && +v <= pg.n && Number.isInteger(+v))) { if (strict) { err.textContent = `Enter a whole number from 0 to ${pg.n}.`; return false; } } else a.estimate = +v; }
  else if (pg.kind === "probe") { a.probe = a.probe || {}; for (const q of pg.items) { const v = val("p_" + q.id); if (v === null) missing++; else a.probe[q.id] = v; } }
  else if (pg.kind === "ess") { a.ess = a.ess || []; pg.items.forEach((_, j) => { const v = val("e_" + j); if (v === null) missing++; else a.ess[j] = +v; }); }
  else if (pg.kind === "after") {
    a.age = document.getElementById("age").value.trim(); a.gender = document.getElementById("gender").value.trim();
    const rx = val("rx"), sk = val("sk"); if (rx) a.robot_experience = rx; if (sk) a.stake_check = sk;
    if (!sk) missing++;
  }
  if (strict && missing) { err.textContent = "Please answer every question."; return false; }
  return true;
}
poll();
</script></body></html>"""


if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else PORT
    start(port)
