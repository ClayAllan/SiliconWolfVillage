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
    note.textContent = "请遮好屏幕，避免旁人看到身份。";
  } else if (!data.playing) {
    note.textContent = "已确认身份。需要时可再次按住看牌。";
  }
  const board = node("div", "ct-seats");
  const ballot = data.actions.find(s => !data.night && s.action === "vote");
  const targeted = new Set(["guard", "wolf", "intent", "seer", "poison", "antidote",
                            "shoot", "transfer", "vote", "recommend"]);
  const instruction = node("div", "guide");
  instruction.setAttribute("role", "status");
  const history = node("div", "history");
  const dock = node("div", "dock");
  const controls = node("div", "controls");
  const peek = button("本席操作", "primary", () => state.open ? hide() : open());
  function paintSeats(spec, select) {
    board.replaceChildren();
    for (const {n, name, status, style} of data.seats) {
      const legal = spec?.choices.some(c => c.value === n);
      const tile = spec ? button("", "", () => select(n)) : node("div", "");
      tile.className = "ct-seat " + style;
      tile.dataset.seat = n;
      tile.title = name;
      if (spec) {
        tile.disabled = !legal;
        tile.setAttribute("aria-label", n + " 号 · " + name + (status ? " · " + status : ""));
        tile.setAttribute("aria-pressed", String(state.choices.get(spec.action) === n));
      }
      const portrait = node("div", "ct-avatar");
      portrait.dataset.n = n;
      portrait.append(node("small", "", n));
      tile.append(portrait, node("b", "", name), node("span", "", status));
      board.append(tile);
    }
  }
  function hide() {
    cover();
    clearTimeout(privacyDelay);
    state.open = false;
    state.choices.clear();
    state.mode = null;
    state.quickVote = false;
    if (!data.playing) return;
    panel.replaceChildren();
    panel.hidden = true;
    history.replaceChildren();
    peek.textContent = "本席操作";
    peek.className = "primary";
    peek.setAttribute("aria-expanded", "false");
    instruction.textContent = data.night ? "听到自己的角色再操作" :
      ballot ? "点头像投票，确认前可改选" :
      data.actions.some(s => s.action !== "explode") ? "轮到你了 · 打开本席操作" : "请听主持口令";
    // Daytime ballots can start on the board. Never open a role action or
    // expose private history automatically, including during death resolution.
    paintSeats(ballot, n => {
      if (pending || document.hidden) return;
      state.quickVote = true;
      state.choices.set("vote", n);
      open();
    });
  }
  function privacyTimer() {
    clearTimeout(privacyDelay);
    privacyDelay = setTimeout(hide, 20000);
  }
  function send(action, value) {
    if (pending || document.hidden) return;
    pending = true;
    hide();
    note.textContent = "正在提交…";
    peek.disabled = true;
    if (confirm) confirm.disabled = true;
    setTriggerValue("move", {action, value});
    releaseDelay = setTimeout(() => {
      pending = false;
      peek.disabled = false;
      if (confirm) confirm.disabled = !state.seen;
      note.textContent = "请先核对当前进度，再决定是否重试。";
    }, 6000);
  }
  function actionPanel(spec, intent) {
    const section = node("div", "action");
    const onBoard = targeted.has(spec.action);
    const selectedValue = () => state.choices.get(spec.action) ?? null;
    const suggest = intent && button(intent.label, "wide", () => send(intent.action, selectedValue()));
    const commit = button(spec.label, "primary", () => {
      const value = selectedValue();
      const check = {
        explode: "确认自爆",
        shoot: value ? "确认向 " + value + " 号开枪" : "确认不开枪",
        transfer: value ? "确认将警徽交给 " + value + " 号" : "确认撕毁警徽",
      }[spec.action];
      if (!check) return send(spec.action, value);
      // Keep cancel in place. A double tap cannot approve the second prompt.
      for (const target of wrap.querySelectorAll(".ct-seat, .more button")) target.disabled = true;
      commit.disabled = false;
      commit.textContent = "取消";
      commit.className = "";
      commit.onclick = open;
      section.append(button(check, "danger wide", () => send(spec.action, value)));
    });
    if (spec.choices.length) {
      const grid = node("div", spec.action === "order" ? "options directions" : "options");
      const update = () => {
        const selected = spec.choices.find(c => c.value === selectedValue());
        const label = onBoard && selected?.value ? selected.value + " 号 · " +
          data.seats.find(s => s.n === selected.value).name : selected?.label;
        instruction.textContent = selected ? "已选 " + label : onBoard ?
          ({poison:"点头像选毒药目标", antidote:"点亮起的头像救人", wolf:"点头像选刀口 · 意向不计票"}[spec.action] || "点头像选择对象") : "请选择";
        commit.disabled = !selected;
        if (suggest) suggest.disabled = !selected;
        for (const pick of [...board.querySelectorAll("button"), ...grid.children]) {
          const value = Number(pick.dataset.value ?? pick.dataset.seat);
          pick.setAttribute("aria-pressed", String(value === selectedValue()));
        }
      };
      const choose = value => {
        state.choices.set(spec.action, value);
        privacyTimer();
        update();
      };
      if (onBoard) paintSeats(spec, choose);
      for (const choice of spec.choices) {
        if (onBoard && choice.value > 0) continue;
        const pick = button(choice.label, "", () => choose(choice.value));
        pick.dataset.value = choice.value;
        grid.append(pick);
      }
      if (grid.children.length) section.append(grid);
      if (onBoard) section.classList.add("target");
      if (suggest) section.append(suggest);
      update();
    } else if (spec.action === "explode") {
      commit.className = "danger";
    } else if (spec.action === "skip") {
      commit.className = "";
    }
    section.append(commit);
    return section;
  }
  function open() {
    if (document.hidden || pending) return;
    state.open = true;
    peek.textContent = state.quickVote ? "取消选择" : "隐藏本席操作";
    peek.className = "";
    peek.setAttribute("aria-expanded", "true");
    panel.hidden = false;
    panel.replaceChildren();
    history.replaceChildren();
    paintSeats();
    instruction.textContent = data.submitted ? "本轮已提交" :
      data.actions.length ? "" : "当前无需操作，请听口令";
    // A ballot tap is not consent to display a previous night result.
    if (!state.quickVote && data.private.length) {
      history.append(node("div", "", data.private.at(-1)));
      if (data.private.length > 1) {
        const details = node("details", "");
        details.append(node("summary", "", "较早的私密记录"));
        for (const message of data.private.slice(0, -1)) details.append(node("div", "", message));
        history.append(details);
      }
    }
    const intent = data.actions.find(s => s.action === "intent");
    const wolf = data.actions.find(s => s.action === "wolf");
    const shared = intent && wolf && JSON.stringify(intent.choices) === JSON.stringify(wolf.choices);
    const visible = state.quickVote ? [ballot] : data.actions;
    const modes = visible.filter(s => targeted.has(s.action) && !(shared && s === intent));
    const current = modes.find(s => s.action === state.mode) || modes[0];
    if (modes.length > 1) {
      const tabs = node("div", "row modes");
      for (const spec of modes) {
        const tab = button(({antidote:"解药", poison:"毒药"})[spec.action] || spec.label, "", () => {
          state.choices.clear();
          state.mode = spec.action;
          open();
        });
        tab.setAttribute("aria-pressed", String(spec === current));
        tabs.append(tab);
      }
      history.append(tabs);
    }
    for (const spec of visible) {
      if (targeted.has(spec.action) && spec !== current) continue;
      panel.append(actionPanel(spec, shared && spec === wolf && intent));
    }
    privacyTimer();
  }
  if (data.playing) {
    wrap.classList.add("playing");
    copy.lastChild.remove();
    dock.append(hold, peek);
    controls.append(history, instruction, board, panel);
    wrap.append(dock, controls);
    controls.onclick = controls.onkeydown = () => { if (state.open) privacyTimer(); };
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
