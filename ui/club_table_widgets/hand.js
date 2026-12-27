// Only one server-projected seat reaches this widget. Browser masking helps
// with shoulder surfing, never with authorization.
export default function ({parentElement, data, setTriggerValue}) {
  const root = parentElement.querySelector(".table-widget");
  const node = (tag, cls, text) => {
    const el = document.createElement(tag);
    el.className = cls;
    if (text !== undefined) el.textContent = text;
    return el;
  };
  const button = (text, cls, handler) => {
    const el = node("button", cls, text);
    el.type = "button";
    el.onclick = handler;
    return el;
  };
  // Keep a partially made choice through polling. The Python component key
  // changes at the next turn, seat, pause, or accepted command.
  if (root._hand?.scope !== data.scope) {
    root._hand = {scope: data.scope, seen: false, open: false, choices: new Map()};
  }
  const state = root._hand;
  const wrap = node("div", data.night ? "night" : "");
  const hold = button("", "hold wide", null);
  hold.setAttribute("aria-label", "按住看牌");
  const imprint = node("div", "");
  // These two fragments come from the static moon_cards allowlist. No user
  // strings, player-supplied nicknames, or game messages go into innerHTML.
  imprint.innerHTML = data.back;
  const back = imprint.querySelector("img");
  const copy = node("div", "");
  copy.append(node("strong", "", String(data.seat).padStart(2, "0") + " 号 · 按住看牌"),
              node("small", "", "松手盖牌，最多显示 5 秒"));
  hold.append(back, copy);
  wrap.append(hold);
  const panel = node("div", "more");
  const note = node("div", "hint");
  let showDelay, coverDelay, privacyDelay, releaseDelay;
  let pending = false;

  function cover() {
    clearTimeout(showDelay);
    clearTimeout(coverDelay);
    hold.querySelector(".wv-identity-face")?.remove();
    back.hidden = copy.hidden = false;
  }
  function reveal() {
    if (document.hidden || hold.querySelector(".wv-identity-face")) return;
    imprint.innerHTML = data.face;
    const card = imprint.querySelector(".wv-identity-face");
    if (!card) return;
    back.hidden = copy.hidden = true;
    hold.append(card);
    coverDelay = setTimeout(cover, 5000);
    showDelay = setTimeout(() => {
      if (!hold.contains(card)) return;
      state.seen = true;
      if (confirm) confirm.disabled = false;
    }, 250);
  }
  hold.onpointerdown = event => {
    if (!event.isPrimary || event.button !== 0) return;
    hold.setPointerCapture(event.pointerId);
    reveal();
  };
  hold.onpointerup = hold.onpointercancel = hold.onlostpointercapture = cover;
  hold.oncontextmenu = event => event.preventDefault();
  hold.onkeydown = event => {
    if (event.code !== "Space" && event.key !== "Enter") return;
    event.preventDefault();
    if (!event.repeat) reveal();
  };
  hold.onkeyup = hold.onblur = cover;

  const confirm = data.confirm ? button("已记住身份", "primary wide more", () => send("read", null)) : null;
  if (confirm) {
    confirm.disabled = !state.seen;
    wrap.append(confirm);
    note.textContent = "请避开旁人的视线，按住查看后再确认。";
  } else if (!data.playing) {
    note.textContent = "已确认身份。需要时可再次按住看牌。";
  }
  const peek = button("本席操作", "wide more", () => {
    if (state.open) hide();
    else open();
  });
  function hide() {
    cover();
    clearTimeout(privacyDelay);
    state.open = false;
    state.choices.clear();
    panel.replaceChildren();
    panel.hidden = true;
    peek.textContent = "本席操作";
    peek.setAttribute("aria-expanded", "false");
  }
  function privacyTimer() {
    clearTimeout(privacyDelay);
    privacyDelay = setTimeout(hide, 20000);
  }
  function send(action, value) {
    if (pending || document.hidden) return;
    pending = true;
    hide();
    note.textContent = "正在提交，请稍候。";
    peek.disabled = true;
    if (confirm) confirm.disabled = true;
    setTriggerValue("move", {action, value});
    // Recovery if a conflicting change or a connectivity failure prevented submission.
    releaseDelay = setTimeout(() => {
      pending = false;
      peek.disabled = false;
      if (confirm) confirm.disabled = !state.seen;
      note.textContent = "请先核对当前进度，再决定是否重试。";
    }, 6000);
  }
  function actionPanel(spec, intent) {
    const section = node("div", "action");
    const selectedValue = () => state.choices.get(spec.action) ?? null;
    const suggest = intent && button(intent.label, "wide", () => send(intent.action, selectedValue()));
    const commit = button(spec.label, "wide", () => {
      const value = selectedValue();
      const check = {
        explode: "确认自爆",
        shoot: value ? "确认向 " + value + " 号开枪" : "确认不开枪",
        transfer: value ? "确认将警徽交给 " + value + " 号" : "确认撕毁警徽",
      }[spec.action];
      if (!check) return send(spec.action, value);
      // A double tap in the same spot cancels instead of confirming.
      for (const target of section.querySelectorAll(".options button")) target.disabled = true;
      commit.textContent = "取消";
      commit.className = "wide";
      commit.onclick = open;
      section.append(button(check, "danger wide more", () => send(spec.action, value)));
    });
    if (spec.choices.length) {
      const grid = node("div", spec.action === "order" ? "options directions" : "options");
      const title = node("div", "hint");
      function update() {
        const selected = spec.choices.find(c => c.value === selectedValue());
        title.textContent = spec.label + (selected ? " · 已选 " + selected.label : " · 请先选择");
        commit.disabled = !selected;
        if (suggest) suggest.disabled = !selected;
      }
      update();
      commit.classList.add("primary");
      section.append(title, grid);
      for (const choice of spec.choices) {
        const pick = button(choice.label, "", () => {
          state.choices.set(spec.action, choice.value);
          for (const peer of grid.children) {
            peer.classList.toggle("selected", peer === pick);
            peer.setAttribute("aria-pressed", String(peer === pick));
          }
          update();
        });
        const selected = state.choices.get(spec.action) === choice.value;
        pick.classList.toggle("selected", selected);
        pick.setAttribute("aria-pressed", String(selected));
        grid.append(pick);
      }
      if (suggest) {
        section.append(suggest, node("div", "hint", "意向只提示狼队。每人仍需提交最终刀票。"));
        commit.classList.add("more");
      }
    } else if (spec.action === "explode") {
      commit.classList.add("danger");
    } else if (data.actions.length === 1) {
      commit.classList.add("primary");
    }
    section.append(commit);
    return section;
  }
  function open() {
    if (document.hidden) return;
    state.open = true;
    peek.textContent = "隐藏本席操作";
    peek.setAttribute("aria-expanded", "true");
    panel.hidden = false;
    panel.replaceChildren();
    const history = node("div", "history");
    for (const message of data.private.slice(-3)) history.append(node("div", "", message));
    panel.append(history);
    if (data.submitted) panel.append(node("div", "hint", "本轮已提交。"));
    const intent = data.actions.find(s => s.action === "intent");
    const wolf = data.actions.find(s => s.action === "wolf");
    const shared = intent && wolf && JSON.stringify(intent.choices) === JSON.stringify(wolf.choices);
    for (const spec of data.actions) {
      if (shared && spec === intent) continue;
      panel.append(actionPanel(spec, shared && spec === wolf && intent));
    }
    if (!data.actions.length) panel.append(node("div", "hint", "当前无需操作，请听口令。"));
    if (data.private.length > 3) {
      const details = node("details", "more");
      details.append(node("summary", "", "较早的私密记录"));
      for (const message of data.private.slice(0, -3)) details.append(node("div", "hint", message));
      panel.append(details);
    }
    privacyTimer();
  }
  if (data.playing) {
    wrap.append(peek, panel);
    note.textContent = data.night ? "听到自己的口令后，打开本席操作。提交后可再打开查看结果。" :
      (data.actions.some(s => s.action !== "explode") ? "轮到你了。请打开本席操作。" : "请听主持口令。");
    panel.onclick = panel.onkeydown = privacyTimer;
    if (state.open) open();
    else hide();
  }
  wrap.append(note);
  root.replaceChildren(wrap);
  const obscured = () => { if (document.hidden) hide(); };
  window.addEventListener("blur", hide);
  window.addEventListener("pagehide", hide);
  document.addEventListener("visibilitychange", obscured);
  return () => {
    cover();
    clearTimeout(privacyDelay);
    clearTimeout(releaseDelay);
    window.removeEventListener("blur", hide);
    window.removeEventListener("pagehide", hide);
    document.removeEventListener("visibilitychange", obscured);
  };
}
