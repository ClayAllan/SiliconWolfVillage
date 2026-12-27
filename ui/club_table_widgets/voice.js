// This component receives the public script only, even on the organizer's phone.
export default function ({parentElement, data, setTriggerValue}) {
  if (ArrayBuffer.isView(data) || data instanceof ArrayBuffer) data = JSON.parse(new TextDecoder().decode(data));
  const root = parentElement.querySelector(".table-widget");
  const host = root._host ??= mount(root);
  host.update(data, setTriggerValue);
  // Streamlit runs cleanup on every poll as well as on removal.
  return () => queueMicrotask(() => {
    if (!root.isConnected) {
      host.destroy();
      delete root._host;
    }
  });
}

function mount(root) {
  root.innerHTML = `
    <details class="voice-panel">
      <summary>声音 · 关闭</summary>
      <div class="broadcast">
        <div class="row">
          <button type="button" class="primary">开启语音</button>
          <button type="button">重播口令</button>
        </div>
        <div class="mix">
          <button type="button" class="listen">试听</button>
          <label><input type="checkbox" checked>氛围音效</label>
        </div>
        <div class="hint" role="status"></div>
      </div>
    </details>`;
  const summary = root.querySelector("summary");
  const [toggle, replay, test] = root.querySelectorAll("button");
  const effects = root.querySelector("input");
  const hint = root.querySelector(".hint");
  const synth = window.speechSynthesis;
  const local = () => synth?.getVoices().find(v => v.localService && /^zh([-_]|$)/i.test(v.lang));
  const sources = new Set();
  const accents = new Set();
  let data, ctx, bank, loading, bed, spoken, lock, lockPending;
  let syncing = false, trigger, reminderBank, reminded = false;
  let enabled = false, disposed = false, generation = 0, warned = false, problem = "";
  const active = () => enabled && !syncing && !data.paused && !document.hidden && !disposed;
  const fx = () => effects.checked && !!bank;
  const valid = token => !disposed && token === generation && !document.hidden && !data.paused;

  function refresh() {
    summary.textContent = "声音 · " + (problem ? "查看提示" : !enabled ? "关闭" :
      syncing ? "同步中" : data.paused ? "暂停" : "开启");
    toggle.textContent = enabled ? "关闭语音" : "开启语音";
    toggle.setAttribute("aria-pressed", String(enabled));
    toggle.disabled = !enabled && (syncing || data.paused);
    replay.disabled = test.disabled = syncing || data.paused;
    hint.textContent = syncing ? "正在核对最新口令，请稍候。若长时间无响应，请刷新牌桌。" :
      data.paused ? "对局已暂停，语音同步暂停。" :
      problem || (loading && !bank ? "正在加载主持语音…" :
      !enabled ? "请先试听，全桌只开一台手机。" :
      (bank ? "本机正在播报" : "使用本机中文语音，音效不可用") +
      (lock && !lock.released ? " · 已请求常亮" : " · 请保持亮屏") + "，勿切到后台。");
  }
  async function keepAwake() {
    if (!active() || lockPending || lock || !navigator.wakeLock || data.turn === "ended") return;
    lockPending = true;
    try {
      const handle = await navigator.wakeLock.request("screen");
      if (!active() || data.turn === "ended") await handle.release();
      else {
        lock = handle;
        handle.addEventListener("release", () => {
          if (lock === handle) lock = null;
          refresh();
        }, {once:true});
      }
    } catch { /* Embedded browsers may not grant a screen wake lock. */ }
    finally { lockPending = false; refresh(); }
  }
  function release() {
    lock?.release().catch(() => {});
    lock = null;
  }
  function stopBed() {
    if (bed) {
      const {source, gain} = bed;
      const t = ctx.currentTime;
      gain.gain.cancelScheduledValues(t);
      gain.gain.setTargetAtTime(0, t, .07);
      source.stop(t + .4);
      bed = null;
    }
  }
  function stop(all = true) {
    generation++;
    if (spoken) { spoken = null; synth.cancel(); }
    for (const source of sources) source.stop();
    sources.clear();
    accents.clear();
    if (all) { stopBed(); release(); }
  }
  // Unlock audio synchronously during the user's tap, then fetch one
  // same-origin sprite. No microphone, remote synthesis or private text.
  async function prepare() {
    if (bank && ctx.state === "running") return;
    if (!data.url) return;
    if (loading) return loading;
    const controller = new AbortController();
    let timeout;
    async function decode(path) {
      const url = new URL(path.replace(/^\/media\//, "./media/"), document.baseURI);
      if (url.origin !== location.origin) throw Error();
      const response = await fetch(url, {mode:"same-origin", signal:controller.signal});
      if (!response.ok) throw Error();
      return ctx.decodeAudioData(await response.arrayBuffer());
    }
    async function load() {
      ctx ??= new (window.AudioContext || window.webkitAudioContext)();
      if (ctx.state !== "running") await ctx.resume();
      if (bank) return bank;
      if (data.reminderUrl && !reminderBank) {
        decode(data.reminderUrl).then(buffer => { reminderBank = buffer; }).catch(() => {});
      }
      return decode(data.url);
    }
    try {
      loading = Promise.race([load(), new Promise((_, reject) => {
        timeout = setTimeout(() => { controller.abort(); reject(Error()); }, 8000);
      })]).catch(() => null);
      refresh();
      bank = await loading;
    } finally { clearTimeout(timeout); loading = null; refresh(); }
  }
  function sound(id, time, volume = 1, loop = false) {
    const reminder = id === "reminder";
    const [offset, length] = reminder ? [0, reminderBank.duration] : data.clips[id];
    const source = ctx.createBufferSource(), gain = ctx.createGain();
    source.buffer = reminder ? reminderBank : bank;
    source.connect(gain).connect(ctx.destination);
    gain.gain.setValueAtTime(volume, time);
    if (loop) {
      source.loop = true;
      source.loopStart = offset;
      source.loopEnd = offset + length;
      gain.gain.setValueAtTime(0, time);
      gain.gain.linearRampToValueAtTime(volume, time + 1);
      source.start(time, offset);
      bed = {source, gain};
    } else {
      sources.add(source);
      if (id === "howl" || id === "birds") accents.add(source);
      source.onended = () => {
        sources.delete(source);
        accents.delete(source);
      };
      source.start(time, offset, length);
    }
    return length;
  }
  function ambience() {
    if (!active() || !data.night || !fx()) stopBed();
    else if (!bed) sound("night", ctx.currentTime, .19, true);
  }
  function fallback(text) {
    const voice = local();
    if (!voice || !window.SpeechSynthesisUtterance) {
      problem = "此设备无法播报，请按屏幕口令主持，或换一台设备。";
      enabled = false;
      stop();
      refresh();
      return;
    }
    const u = spoken = new SpeechSynthesisUtterance(text);
    u.voice = voice;
    u.lang = voice.lang;
    u.rate = .94;
    u.onend = () => { if (spoken === u) spoken = null; };
    u.onerror = () => {
      if (spoken !== u) return;
      spoken = null;
      problem = "播报中断，请查看屏幕并点「重播口令」。";
      refresh();
    };
    synth.speak(u);
  }
  async function play(kind = "turn") {
    stop(false);
    const token = generation;
    problem = "";
    const preview = kind === "preview";
    const lines = preview ? [{text:"语音试听，请确认大家都能听清。", clips:["preview"]}] :
      kind === "reminder" ? [{text:"请按口令完成操作。", clips:reminderBank ? ["reminder"] : []}] :
      kind === "clock" ? [{text:"发言还剩十秒。", clips:["clock"]}] : data.lines;
    await prepare();
    if (!valid(token)) return;
    try {
      ambience();
      if (!bank || ctx.state !== "running") {
        fallback(lines.map(l => l.text).join(""));
        return;
      }
      let t = ctx.currentTime + .04;
      for (const line of lines) {
        let ids = line.clips;
        if (!ids.length || ids.some(id => id === "reminder" ? !reminderBank : !data.clips[id])) {
          if (local()) {
            stop(false);
            fallback(lines.map(l => l.text).join(""));
            return;
          }
          ids = ["look"];
          problem = "部分口令请看屏幕上的公开信息。";
        }
        for (const id of ids) {
          if (fx() && (id === "dark" || preview)) {
            sound("howl", t, .32);
            t += .85;
          }
          if (fx() && id === "dawn") sound("birds", t + 1.1, .38);
          t += sound(id, t) + (id === "dark" ? 1.25 : .12);
        }
      }
    } catch {
      stop(false);
      fallback(lines.map(l => l.text).join(""));
    } finally { refresh(); }
  }
  toggle.onclick = () => {
    enabled = !enabled;
    problem = "";
    if (enabled) { keepAwake(); play(); }
    else stop();
    refresh();
  };
  replay.onclick = () => play();
  test.onclick = () => play("preview");
  effects.onchange = () => {
    if (!effects.checked) for (const source of accents) source.stop();
    ambience();
  };
  function visibility() {
    if (document.hidden) stop();
    else if (enabled) {
      // A phone may have stopped polling for an entire night. Never announce
      // the cached role on wake. Wait for a fresh server-side projection.
      syncing = true;
      refresh();
      trigger("sync", true);
    }
  }
  document.addEventListener("visibilitychange", visibility);
  function update(next, setTriggerValue) {
    trigger = setTriggerValue;
    const resumed = syncing && data && next.sync !== data.sync;
    if (resumed) syncing = false;
    const change = resumed || !data || next.turn !== data.turn || next.paused !== data.paused;
    if (!data || data.turn !== next.turn) warned = reminded = false;
    data = next;
    if (data.turn === "ended") release();
    if (change) {
      if (!active()) stop();
      else { keepAwake(); play(); }
    } else if (active() && data.overdue && !reminded && !loading && !sources.size && !spoken) {
      reminded = true;
      play("reminder");
    } else if (active() && !data.overdue && data.warning && !warned) {
      warned = true;
      play("clock");
    }
    refresh();
  }
  function destroy() {
    disposed = true;
    stop();
    document.removeEventListener("visibilitychange", visibility);
    ctx?.close().catch(() => {});
  }
  return {update, destroy};
}
