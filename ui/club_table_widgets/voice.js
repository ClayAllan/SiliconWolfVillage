// This component receives the public script only, even on the organizer's phone.
export default function ({parentElement, data, setTriggerValue}) {
  if (ArrayBuffer.isView(data) || data instanceof ArrayBuffer) data = JSON.parse(new TextDecoder().decode(data));
  const root = parentElement.querySelector(".table-widget");
  if (data.preferences) {
    if (!root.querySelector(".preferences")) preferences(root);
    return;
  }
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
        ${levels()}
        ${paceRow()}
        ${presetsRow()}
        ${root.id === "judge-audio" ? soundboardRow() : ""}
        <div class="hint" role="status"></div>
      </div>
    </details>`;
  const summary = root.querySelector("summary");
  const [toggle, replay, test] = root.querySelectorAll("button");
  const effects = root.querySelector("input");
  const hint = root.querySelector(".hint:not(.storage-tip)");
  const level = root.querySelector(".ambient input");
  const speechLevel = root.querySelector(".speech input");
  let speechBus;
  let pace = readPace();
  const cues = {
    closing:["closing","对局即将暂停，请保持闭眼，放下手机。"],
    rest:["rest","对局已暂停，大家可以睁眼休息了。"],
    overdue:["breakDone","休息时间到了，请大家回到座位，等待主持人继续游戏。"],
    resuming:["resuming","游戏继续。天黑请闭眼。"],
    request:["request","有玩家申请暂停，请主持人确认。"],
    resumeDay:["resumeDay","游戏继续。"],
  };
  const accentsByClip = {
    guard:"fxGuard", wolf:"fxWolf", witch:"fxWitch", seer:"fxSeer", hunter:"fxHunter",
    grave:"fxSeer", magician:"fxWitch", dreamer:"fxGuard", gargoyle:"fxWolf", beauty:"fxWolf",
    nightmare:"fxWolf", merchant:"fxWitch", lucky:"fxSeer",
    mech:"fxMech", medium:"fxMedium", mechCheck:"fxMech", fire:"gun",
    dawn:"birds", dead:"bell", martyr:"bell", idiotFlip:"bell", idiotFlipBadge:"bell",
    knightDuel:"gun", duelEnd:"bell", duelFail:"bell",
    shoot:"gun", boom:"blast", boomElection:"blast", explode:"blast",
  };
  const synth = window.speechSynthesis;
  const local = () => {
    const voices = synth?.getVoices().filter(v => v.localService && /^zh([-_]|$)/i.test(v.lang)) || [];
    return voices.find(v => /^zh[-_](CN|Hans)([-_]|$)/i.test(v.lang)) || voices[0];
  };
  const sources = new Set();
  const accents = new Set();
  const eyeGap = 3;
  let eyeLock = false, eyeTimer, following;
  // Fast practice can enter last words while the dawn chime is still playing.
  // Finish the public result, then read only the latest actionable prompt.
  let morning = false, nextTurn = false;
  const reportIndex = lines => lines.findIndex(line => ["safe", "dead"].includes(line.clips[0]));
  function finishMorning() {
    morning = false;
    if (nextTurn) {
      nextTurn = false;
      play("turn");
    }
  }
  // The human judge may advance by tapping. Keep that page covered until
  // the speaker has actually finished the closing call and its silent gap.
  function holdEyes(locked) {
    eyeLock = locked;
    root.onEyeLock?.(locked);
  }
  function releaseEyes() {
    holdEyes(false);
    const queued = following;
    following = null;
    if (queued) play(queued.kind, queued.report);
    refresh();
  }
  let data, ctx, bank, loading, bed, spoken, lock, lockPending;
  let syncing = false, trigger, reminderBank, extraBank, reminded = false;
  let requested = false, speechUntil = 0;
  let enabled = false, disposed = false, generation = 0, warned = false, problem = "";
  const active = () => enabled && !syncing && !data.paused && !document.hidden && !disposed;
  const fx = () => effects.checked && !!bank;
  const valid = token => !disposed && token === generation && !document.hidden && !syncing;

  function refresh() {
    summary.textContent = "声音 · " + (problem ? "查看提示" : !enabled ? "关闭" :
      syncing ? "同步中" : data.paused ? "暂停" : "开启");
    toggle.textContent = enabled ? "关闭语音" : "开启语音";
    toggle.setAttribute("aria-pressed", String(enabled));
    toggle.disabled = !enabled && (syncing || data.paused);
    replay.disabled = test.disabled = syncing || data.paused || eyeLock;
    hint.textContent = syncing ? "正在核对最新口令，请稍候。若长时间无响应，请刷新牌桌。" :
      data.paused ? "休息中，等待主持人继续。" :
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
    morning = nextTurn = false;
    clearTimeout(eyeTimer);
    following = null;
    holdEyes(false);
    if (spoken) { spoken = null; synth.cancel(); }
    for (const source of sources) source.stop();
    sources.clear();
    accents.clear();
    if (all) { stopBed(); release(); }
  }
  // Unlock audio synchronously during the user's tap, then fetch one
  // same-origin sprite. No microphone, remote synthesis or private text.
  async function prepare() {
    if (bank && ctx.state === "running" && (!data.mechanical || extraBank)) return;
    if (!data.url) return;
    if (loading) return loading;
    const controller = new AbortController();
    let timeout;
    async function decode(path) {
      if (path.startsWith("data:audio/mpeg;base64,")) {
        const bytes = Uint8Array.from(atob(path.split(",")[1]), c => c.charCodeAt(0));
        return ctx.decodeAudioData(bytes.buffer);
      }
      const url = new URL(path.replace(/^\/media\//, "./media/"), document.baseURI);
      if (url.origin !== new URL(document.baseURI).origin) throw Error();
      const response = await fetch(url, {mode:"same-origin", signal:controller.signal});
      if (!response.ok) throw Error();
      return ctx.decodeAudioData(await response.arrayBuffer());
    }
    async function load() {
      ctx ??= new (window.AudioContext || window.webkitAudioContext)();
      if (ctx.state !== "running") await ctx.resume();
      if (data.reminderUrl && !reminderBank) {
        decode(data.reminderUrl).then(buffer => { reminderBank = buffer; }).catch(() => {});
      }
      // Only mechanical games fetch the extra sprite. Keep the original
      // recordings byte-identical and usable independently on classic boards.
      const [main, extra] = await Promise.all([
        bank || decode(data.url),
        data.mechanical && !extraBank && data.extraUrl ? decode(data.extraUrl).catch(() => null) : null,
      ]);
      if (extra) extraBank = extra;
      return main;
    }
    try {
      loading = Promise.race([load(), new Promise((_, reject) => {
        timeout = setTimeout(() => { controller.abort(); reject(Error()); }, 8000);
      })]).catch(() => null);
      refresh();
      bank = await loading;
    } finally { clearTimeout(timeout); loading = null; refresh(); }
  }
  function sound(id, time, volume = 1, loop = false, onFinish, slice) {
    const reminder = id === "reminder";
    const extra = data.extraClips?.[id];
    const clip = slice || (reminder ? [0, reminderBank.duration] : extra || data.clips[id]);
    if (Array.isArray(clip[0])) {
      // Treat the whole utterance as a single cue. The three-second gap
      // after graveOff starts at the end of its last syllable.
      let cursor = time;
      for (const [i, part] of clip.entries()) {
        cursor += part[2];
        cursor += sound(id, cursor, volume, false, i === clip.length - 1 ? onFinish : null, part);
      }
      return cursor - time;
    }
    const [offset, length] = clip;
    const source = ctx.createBufferSource(), gain = ctx.createGain();
    source.buffer = reminder ? reminderBank : extra ? extraBank : bank;
    const accent = id === "howl" || Object.values(accentsByClip).includes(id);
    const rate = (!loop && !accent && !reminder) ? pace : 1;
    source.playbackRate.value = rate;
    const effective = length / rate;
    if (!loop && !accent && !speechBus) {
      speechBus = ctx.createGain();
      speechBus.gain.value = Number(speechLevel.value) / 100;
      speechBus.connect(ctx.destination);
    }
    source.connect(gain).connect(loop || accent ? ctx.destination : speechBus);
    if (slice) {
      // Short fades prevent clicks at cuts within a word.
      gain.gain.setValueAtTime(0, time);
      gain.gain.linearRampToValueAtTime(volume, time + .007);
      gain.gain.setValueAtTime(volume, time + effective - .007);
      gain.gain.linearRampToValueAtTime(0, time + effective);
    } else gain.gain.setValueAtTime(volume, time);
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
      if (accent) accents.add(source);
      source.onended = () => {
        sources.delete(source);
        accents.delete(source);
        onFinish?.();
      };
      source.start(time, offset, length);
    }
    return effective;
  }
  function ambience() {
    if (!active() || !data.night || !fx()) stopBed();
    else {
      const t = ctx.currentTime, volume = Number(level.value) * .008;
      if (!bed) sound("night", t, 0, true);
      const gain = bed.gain.gain;
      gain.cancelScheduledValues(t);
      if (speechUntil > t) gain.setTargetAtTime(volume * .36, t, .055);
      gain.setTargetAtTime(volume, Math.max(t, speechUntil), .32);
    }
  }
  function fallback(text, then) {
    const voice = local();
    if (!voice || !window.SpeechSynthesisUtterance) {
      problem = "此设备无法播报，请按屏幕口令主持，或换一台设备。";
      enabled = false;
      stop();
      refresh();
      return;
    }
    // Avoid digit-by-digit readings of 10–12 on phone speech engines.
    const seats = ["", "一", "二", "三", "四", "五", "六", "七", "八", "九", "十", "十一", "十二"];
    const script = text.replace(/\d+号/g, value => {
      const n = Number(value.slice(0, -1));
      return seats[n] ? seats[n] + "号" : value;
    });
    const token = generation;
    const boundary = script.indexOf("请闭眼。");
    const cut = boundary < 0 ? script.length : boundary + "请闭眼。".length;
    const u = spoken = new SpeechSynthesisUtterance(script.slice(0, cut));
    u.voice = voice;
    u.lang = voice.lang;
    u.rate = Math.max(.75, Math.min(1.25, .92 * pace));
    u.volume = Number(speechLevel.value) / 100;
    u.onend = () => {
      if (spoken !== u || !valid(token)) return;
      spoken = null;
      if (boundary < 0) { then?.(); return; }
      // Local voices have unpredictable durations. Start the clock on end.
      eyeTimer = setTimeout(() => {
        if (!valid(token)) return;
        releaseEyes();
        if (!valid(token)) return;
        if (cut < script.length) fallback(script.slice(cut), then);
        else then?.();
      }, eyeGap * 1000);
    };
    u.onerror = () => {
      if (spoken !== u) return;
      spoken = null;
      morning = nextTurn = false;
      releaseEyes();
      problem = "播报中断，请查看屏幕并点「重播口令」。";
      refresh();
    };
    synth.speak(u);
  }
  async function play(kind = "turn", heldReport) {
    if (morning && kind === "turn") {
      nextTurn = true;
      return;
    }
    // A slow close-eyes instruction may outlast the entire death window.
    // Keep just the released public result if a later turn replaces it.
    if (eyeLock && (kind === "turn" || kind === "resume")) {
      const index = kind === "turn" ? reportIndex(data.lines) : -1;
      const report = index < 0 ? following?.report :
        {turn:data.turn, lines:data.lines.slice(0, index + 1)};
      following = {kind, report};
      return;
    }
    stop(false);
    const token = generation;
    problem = "";
    const preview = kind === "preview";
    let lines = cues[kind] ? [{text:cues[kind][1], clips:[cues[kind][0]]}] :
      preview ? [{text:"语音试听，请确认大家都能听清。", clips:["preview"]}] :
      kind === "reminder" ? [{text:"请按口令完成操作。", clips:reminderBank ? ["reminder"] : []}] :
      kind === "clock" ? [{text:"发言还剩十秒。", clips:["clock"]}] : data.lines;
    if (kind === "resume") {
      // A new night can share its prompt with the previous day's outcome.
      // After a break only the current actor should open their eyes.
      lines = lines.slice(-1).map(line => ({
        text:line.text.split("请闭眼。").at(-1),
        clips:line.clips.filter(id => !id.endsWith("Off") && id !== "dark"),
      })).filter(line => line.text);
    }
    if (heldReport && heldReport.turn !== data.turn) lines = [...heldReport.lines, ...lines];
    const report = reportIndex(lines);
    morning = report >= 0;
    const closing = lines.some(line => line.text.includes("请闭眼。"));
    function speakLocally() {
      // Decoding can fail after the next turn arrived. Changing playback
      // method for this cue must not discard the waiting public result.
      const pending = nextTurn, queued = following;
      stop(false);
      const localToken = generation;
      morning = report >= 0;
      nextTurn = pending;
      following = queued;
      if (closing) holdEyes(true);
      const text = lines.map(l => l.text);
      if (!morning) return fallback(text.join(""));
      fallback(text.slice(0, report + 1).join(""), () => {
        finishMorning();
        if (valid(localToken) && report + 1 < text.length) fallback(text.slice(report + 1).join(""));
      });
    }
    if (closing) holdEyes(true);
    await prepare();
    if (!valid(token)) return;
    if (!lines.length) { ambience(); refresh(); return; }
    try {
      ambience();
      if (!bank || ctx.state !== "running" || (data.mechanical && !extraBank)) {
        speakLocally();
        return;
      }
      let t = ctx.currentTime + .04, openAt;
      for (const line of lines) {
        let ids = line.clips;
        if (!ids.length || ids.some(id => id === "reminder" ? !reminderBank :
            !(data.clips[id] || (extraBank && data.extraClips?.[id])))) {
          if (local()) {
            speakLocally();
            return;
          }
          ids = ["look"];
          problem = "部分口令请看屏幕上的公开信息。";
        }
        for (const [index, id] of ids.entries()) {
          if (fx() && (id === "dark" || preview)) {
            sound("howl", t, .32);
            t += .85;
          }
          const accent = accentsByClip[id];
          if (fx() && accent) sound(accent, t + (id === "dawn" ? 1.1 : .06), .32);
          const lastSeat = line === lines[report] && index === ids.length - 1;
          t += sound(id, t, 1, false, lastSeat ? () => {
            if (valid(token)) finishMorning();
          } : undefined);
          if (id === "dark" || id.endsWith("Off") || id === "resuming") {
            t += eyeGap;
            openAt = t;
          } else t += .12;
        }
      }
      if (eyeLock) {
        const unlock = () => {
          if (!valid(token)) return;
          const left = (openAt ?? t) - ctx.currentTime;
          if (left > 0) eyeTimer = setTimeout(unlock, Math.ceil(left * 1000));
          else releaseEyes();
        };
        unlock();
      }
      speechUntil = t;
      ambience();
    } catch {
      speakLocally();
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
  const syncPace = bindPace(root, next => { pace = next; });
  async function triggerCue(id) {
    if (syncing || eyeLock || !data?.clips?.[id]) return;
    await prepare();
    if (!bank || ctx.state !== "running") return;
    const accent = id === "howl" || Object.values(accentsByClip).includes(id);
    sound(id, ctx.currentTime + .03, accent ? .55 : 1);
  }
  for (const btn of root.querySelectorAll(".soundboard button[data-sfx]")) {
    btn.onclick = () => { triggerCue(btn.dataset.sfx); };
  }
  const applyMix = bindMixer(root, () => {
    if (speechBus) speechBus.gain.setTargetAtTime(Number(speechLevel.value) / 100, ctx.currentTime, .02);
    if (!effects.checked) for (const source of accents) source.stop();
    ambience();
  });
  bindPresets(root, preset => {
    applyMix(preset.effects, preset.speech, preset.ambient);
    syncPace(preset.pace);
  });
  function visibility() {
    if (document.hidden) stop();
    else if (trigger) {
      // Even a muted device can replay a cue manually. Never offer a cached
      // instruction on wake. Wait for a fresh server-side projection.
      syncing = true;
      refresh();
      trigger("sync", true);
    }
  }
  function offline() {
    stop();
    syncing = true;
    refresh();
  }
  document.addEventListener("visibilitychange", visibility);
  // The stand-alone paper judge still works offline using its local state.
  if (root.id !== "judge-audio") {
    window.addEventListener("offline", offline);
    window.addEventListener("online", visibility);
  }
  function update(next, setTriggerValue) {
    trigger = setTriggerValue;
    const resumed = syncing && data && next.sync !== data.sync;
    if (resumed) syncing = false;
    const restart = data?.paused && !next.paused && data.breakPhase !== "live";
    const change = resumed || !data || next.turn !== data.turn || next.paused !== data.paused ||
      next.breakPhase !== data.breakPhase;
    if (!next.requested) requested = false;
    if (!data || data.turn !== next.turn) warned = reminded = false;
    data = next;
    if (data.turn === "ended") release();
    if (change) {
      if (!active()) {
        stop();
        if (enabled && !syncing && !document.hidden && data.paused && cues[data.breakPhase]) play(data.breakPhase);
      } else {
        keepAwake();
        play(restart ? data.night ? "resume" : "resumeDay" : "turn");
      }
    } else if (active() && (eyeLock || morning)) {
      // Keep reminders and requests out of the silent interval.
    } else if (active() && data.requested && !requested && !sources.size && !loading && !spoken) {
      requested = true;
      play("request");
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
    window.removeEventListener("offline", offline);
    window.removeEventListener("online", visibility);
    ctx?.close().catch(() => {});
  }
  return {update, destroy, triggerCue};
}

const PACE_KEY = "swv.club.pace.v1";
const PACES = [[.92, "沉稳"], [1, "标准"], [1.12, "紧凑"]];

function readPace() {
  try {
    const v = Number(localStorage.getItem(PACE_KEY));
    if (PACES.some(([p]) => p === v)) return v;
  } catch {}
  return 1;
}

function paceRow() {
  return '<div class="pace" role="group" aria-label="播报语速"><span>语速</span>' +
    PACES.map(([v, label]) => `<button type="button" data-pace="${v}">${label}</button>`).join("") +
    "</div>";
}

function bindPace(root, changed) {
  const buttons = [...root.querySelectorAll(".pace button[data-pace]")];
  let current = readPace();
  const paint = () => {
    for (const b of buttons) b.setAttribute("aria-pressed", String(Number(b.dataset.pace) === current));
  };
  const apply = next => {
    current = PACES.some(([p]) => p === next) ? next : 1;
    paint();
    changed(current);
    try { localStorage.setItem(PACE_KEY, String(current)); } catch {}
  };
  for (const b of buttons) {
    b.onclick = () => apply(Number(b.dataset.pace));
  }
  paint();
  return apply;
}

const MIX_PRESETS = [
  {id:"ominous", label:"暗夜压迫", effects:true, speech:100, ambient:78, pace:.92},
  {id:"clear", label:"清晰主持", effects:true, speech:100, ambient:28, pace:1},
  {id:"clean", label:"纯净口令", effects:false, speech:100, ambient:0, pace:1.12},
];

function presetsRow() {
  return '<div class="mix-presets" role="group" aria-label="混音预设"><span>预设</span>' +
    MIX_PRESETS.map(p => `<button type="button" data-preset="${p.id}">${p.label}</button>`).join("") +
    "</div>";
}

function bindPresets(root, onPick) {
  for (const b of root.querySelectorAll(".mix-presets button[data-preset]")) {
    b.onclick = () => {
      const preset = MIX_PRESETS.find(p => p.id === b.dataset.preset);
      if (preset) onPick(preset);
    };
  }
}

function soundboardRow() {
  const items = [
    ["howl", "狼嚎"], ["birds", "晨鸟"], ["bell", "敲钟"],
    ["gun", "开枪"], ["blast", "自爆"], ["clock", "剩10秒"],
  ];
  return '<div class="soundboard" role="group" aria-label="快捷音效">' +
    items.map(([id, label]) => `<button type="button" data-sfx="${id}">${label}</button>`).join("") +
    "</div>";
}

function levels() {
  return '<label class="level speech">主持语音<input type="range" min="0" max="100" value="100"><output>100%</output></label>' +
    '<label class="level ambient">夜间环境声<input type="range" min="0" max="100" value="62"><output>62%</output></label>' +
    '<div class="storage-tip hint" role="status"></div>';
}

function bindMixer(root, changed) {
  const effects = root.querySelector(".mix input");
  const speech = root.querySelector(".speech input"), ambient = root.querySelector(".ambient input");
  const tip = root.querySelector(".storage-tip");
  const key = "swv.club.mix.v1";
  const warn = () => { tip.textContent = "浏览器限制了本机存储，声音设置仅在本次页面有效。"; };
  const refresh = () => {
    ambient.disabled = !effects.checked;
    for (const input of [ambient, speech]) input.nextElementSibling.textContent = input.value + "%";
  };
  let save;
  function bind(read, write) {
    if (save) return;
    save = write;
    try {
      const values = JSON.parse(read() || "null");
      if (Array.isArray(values) && values.length === 3 && typeof values[0] === "boolean" &&
          values.slice(1).every(v => Number.isInteger(v) && v >= 0 && v <= 100)) {
        effects.checked = values[0];
        speech.value = values[1];
        ambient.value = values[2];
      }
    } catch { warn(); }
    refresh();
  }
  if (root.id === "judge-audio" && window.parent !== window) {
    // An embedded judge never needs a direct handle to device storage.
    window.clubBindMixer = bind;
  } else {
    bind(() => localStorage.getItem(key), values => localStorage.setItem(key, JSON.stringify(values)));
  }
  function update() {
    refresh();
    changed();
    try { save?.([effects.checked, Number(speech.value), Number(ambient.value)]); } catch { warn(); }
  }
  speech.oninput = ambient.oninput = effects.onchange = update;
  return (fx, sp, amb) => {
    effects.checked = fx;
    speech.value = String(sp);
    ambient.value = String(amb);
    update();
  };
}

function preferences(root) {
  root.innerHTML = '<div class="preferences broadcast">' +
    '<div class="mix"><label><input type="checkbox" checked>氛围音效</label></div>' + levels() + paceRow() + presetsRow() +
    '<p class="hint">声音设置保存在本机浏览器。每桌仅需一台设备手动开启语音。</p>' +
    '<label class="manual"><input type="checkbox">隐私保护模式</label>' +
    '<label class="dim"><input type="checkbox">夜间暗光模式</label>' +
    '<p class="hint">隐私和暗光仅在当前标签页的电子牌桌生效。开启隐私保护后，需点「本席操作」查看自己的行动。</p>' +
    '<p role="status" class="session-tip hint"></p></div>';
  const applyMix = bindMixer(root, () => {});
  const syncPace = bindPace(root, () => {});
  bindPresets(root, preset => {
    applyMix(preset.effects, preset.speech, preset.ambient);
    syncPace(preset.pace);
  });
  const warn = () => { root.querySelector(".session-tip").textContent = "未能保存偏好，请在牌桌内再次核对。"; };
  for (const [cls, key] of [["manual","swv.club.manualActions"], ["dim","swv.club.dimNight"]]) {
    const input = root.querySelector("." + cls + " input");
    input.checked = !!document[Symbol.for(key)];
    try { input.checked = sessionStorage.getItem(key) === "1"; } catch { warn(); }
    input.onchange = () => {
      document[Symbol.for(key)] = input.checked;
      try { sessionStorage.setItem(key, input.checked ? "1" : "0"); } catch { warn(); }
    };
  }
}
