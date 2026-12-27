// The host screen receives *only* the public script. Never use a network
// synthesis service or fall back to the browser's unspecified default voice.
export default function ({parentElement, data}) {
  const root = parentElement.querySelector(".table-widget");
  const synth = window.speechSynthesis;
  const voice = () => synth?.getVoices().find(v => v.localService && /^zh([-_]|$)/i.test(v.lang));
  if (!root._speaker) {
    root.innerHTML = '<div class="row"><button type="button">开启语音</button>' +
      '<button type="button">重播口令</button></div><div class="hint" role="status"></div>';
    root._speaker = {enabled: false, playing: null};
  }
  const status = root._speaker;
  const [toggle, replay] = root.querySelectorAll("button");
  const hint = root.querySelector(".hint");
  function stop() {
    if (status.playing) {
      status.playing = null;
      synth?.cancel();
    }
  }
  function refresh() {
    const available = Boolean(voice() && window.SpeechSynthesisUtterance);
    toggle.textContent = status.enabled ? "关闭语音" : "开启语音";
    toggle.setAttribute("aria-pressed", String(status.enabled));
    replay.disabled = data.paused || !available;
    hint.textContent = !available ? "未找到本机中文语音，请按屏幕口令主持。" :
      data.paused ? "对局已暂停，语音同步暂停。" :
      status.enabled ? "本机中文播报已开。请保持公屏常亮，勿切到后台。" :
      "建议只在一台设备开启。可用「重播口令」试听。";
  }
  function speak() {
    stop();
    const local = voice();
    if (document.hidden || data.paused || !local || !window.SpeechSynthesisUtterance) return;
    const utterance = new SpeechSynthesisUtterance(data.prompt);
    utterance.voice = local;
    utterance.lang = local.lang;
    utterance.rate = 0.92;
    utterance.onend = () => {
      if (status.playing === utterance) status.playing = null;
    };
    utterance.onerror = () => {
      if (status.playing !== utterance) return;
      status.playing = null;
      status.enabled = false;
      refresh();
      hint.textContent = "播报未完成，请按屏幕提示主持，或点击重播口令。";
    };
    status.playing = utterance;
    synth.speak(utterance);
  }
  toggle.onclick = () => {
    status.enabled = !status.enabled && Boolean(voice());
    refresh();
    if (status.enabled) speak();
    else stop();
  };
  replay.onclick = speak;
  refresh();
  const seen = data.turn + "/" + data.paused;
  if (seen !== status.seen) {
    status.seen = seen;
    if (data.paused) stop();
    else if (status.enabled) speak();
  }
  const visibility = () => {
    if (document.hidden) stop();
    else if (status.enabled) speak();
  };
  synth?.addEventListener("voiceschanged", refresh);
  document.addEventListener("visibilitychange", visibility);
  return () => {
    document.removeEventListener("visibilitychange", visibility);
    synth?.removeEventListener("voiceschanged", refresh);
    // Streamlit calls cleanup on updates as well as removal. A poll must not
    // interrupt an utterance midway through a sentence.
    queueMicrotask(() => { if (!root.isConnected) stop(); });
  };
}
