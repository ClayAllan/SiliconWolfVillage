// The server supplies one projected hand, never a deal. Browser masking
// protects a nearby player's view and grants no additional authority.
export default function ({parentElement, data, setTriggerValue}) {
  const root = parentElement.querySelector(".table-widget");
  if (ArrayBuffer.isView(data) || data instanceof ArrayBuffer) data = JSON.parse(new TextDecoder().decode(data));
  const {remaining, progress, rest = {}, ...layout} = data;
  const signature = JSON.stringify({...layout, rest:{...rest, remaining:null}});
  // Keep the original DOM during timer-only refreshes. Replacing a pressed
  // card, a keyboard focus target or a confirmation on each tick loses input.
  if (root._hand?.signature === signature) return root._hand.connect(remaining, setTriggerValue, progress, rest.remaining);
  const previous = root._hand?.scope === data.scope ? root._hand : null;
  const state = root._hand = {
    signature, scope:data.scope, seen:previous?.seen || false, choices:previous?.choices || new Map(),
    mode:previous?.mode, manual:previous?.manual, open:previous?.open, until:previous?.until,
    waiting:previous?.waiting,
  };
  const node = (tag, cls = "", text) => {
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
  const privacyKey = "swv.club.manualActions";
  const localPreference = Symbol.for(privacyKey);
  let manualOnly = document[localPreference] || false;
  try { manualOnly ||= sessionStorage.getItem(privacyKey) === "1"; } catch { /* blocked storage */ }
  const privateSeat = !!data.seat && !!data.back;
  const art = data.sheets && avatarBook({sheets:data.sheets});
  const wrap = node("div", "village " + (data.night ? "night" : "day"));
  const dimKey = "swv.club.dimNight";
  let dimNight = document[Symbol.for(dimKey)] || false;
  try { dimNight = sessionStorage.getItem(dimKey) === "1"; } catch {}
  wrap.classList.toggle("dim", dimNight);
  wrap.classList.toggle("demo", !!data.demo);
  wrap.classList.toggle("screen", !!data.public);
  wrap.dataset.phase = data.phase;
  const rows = Math.ceil(data.seats.length / 2) || 6;
  wrap.style.setProperty("--rows", rows);
  const board = node("div", "ct-seats");
  const center = node("section", "center");
  const phase = node("div", "ct-phase");
  const time = node("time");
  const meter = node("div", "ballot-meter");
  const meterLabel = node("span"), meterTrack = node("progress");
  meter.append(meterLabel, meterTrack);
  const note = node("div", "hint");
  note.setAttribute("role", "status");
  const panel = node("div", "commands");
  const blast = node("div", "blast");
  const identity = node("div", "role-detail");
  const restClock = node("div", "rest-clock");
  const instruction = node("div", "guide");
  instruction.setAttribute("role", "status");
  const history = node("div", "history");
  const dock = node("div", "dock");
  const sheet = node("section", "sheet");
  sheet.hidden = true;
  const sheetClose = button("关闭", "", closeSheet);
  const peek = button("本席操作", "", () => state.manual ? hide() : open(true));
  const shield = button("收起", "conceal", hide);
  const special = new Set(["guard","wolf","seer","poison","antidote","learn","mechanic_kill","pierce",
                            "gargoyle_check","gargoyle_kill","charm","dream","magic_first","magic_second",
                            "fear","merchant_target","lucky_guard","lucky_poison","lucky_seer",
                            "duel","shoot","transfer","vote","recommend","explode_take"]);
  let pending = false, privacyDelay, releaseDelay, coverDelay, showDelay;
  let dismissal;
  const number = n => String(n).padStart(2, "0");
  function hostChecklist(checks) {
    const details = node("details", "host-preflight");
    const summary = node("summary");
    const waiting = node("div", "waiting");
    const seated = (label, seats) => {
      for (const n of seats) {
        const name = data.seats[n - 1].name;
        waiting.append(node("div", "", label + " · " + number(n) + " 号 " + name));
      }
    };
    if (checks.unread) {
      summary.textContent = "待确认看牌 " + checks.unread.length + " 人";
      seated("待确认看牌", checks.unread);
    } else {
      summary.textContent = "已就绪 " + data.confirmed.length + "/" + data.seats.length +
        " · 未选座 " + checks.unseated.length + " 人 · 待就绪 " + checks.unready.length + " 人";
      for (const name of checks.unseated) waiting.append(node("div", "", "未选座 · " + name));
      seated("待就绪", checks.unready);
    }
    details.append(summary, waiting);
    details.open = !!previous?.checklist?.open && !document.hidden;
    return details;
  }
  const result = data.result;
  const info = data.roleInfo;
  const myTurn = data.actions.some(a => !["explode","explode_take","duel"].includes(a.action));
  const canAct = data.actions.length > 0;
  const hasPrompt = canAct || result || (data.phase === "witch" && !data.submitted && data.notes?.length);
  const autoOpen = data.playing && !manualOnly && hasPrompt;
  const hold = button("", "hold", null);
  hold.setAttribute("aria-label", "按住看牌");
  const imprint = node("div");
  // Only the trusted, server-generated moon_cards snippets use innerHTML.
  imprint.innerHTML = data.back || "";
  const back = imprint.querySelector("img");
  const copy = node("strong", "", number(data.seat) + " 号 · 按住看牌");
  if (back) hold.append(back, copy);
  function cover() {
    clearTimeout(showDelay);
    clearTimeout(coverDelay);
    wrap.querySelector(".wv-identity-face")?.remove();
  }
  function reveal() {
    if (!privateSeat || state.waiting || document.hidden || wrap.querySelector(".wv-identity-face")) return;
    imprint.innerHTML = data.face;
    const card = imprint.querySelector(".wv-identity-face");
    if (!card) return;
    wrap.append(card);
    coverDelay = setTimeout(cover, 5000);
    showDelay = setTimeout(() => {
      if (!wrap.contains(card)) return;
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
  const confirm = data.confirm ? button("已记住身份", "primary wide", () => send("read", null)) : null;
  if (confirm) confirm.disabled = !state.seen;

  function paintSeats(spec, select) {
    board.replaceChildren();
    for (const {n, name, avatar, status, style} of data.seats) {
      const sitting = data.canSit && !data.ready;
      const vacant = style.split(" ").includes("empty");
      const exchange = sitting && data.swap && n !== data.seat && !vacant && !data.confirmed.includes(n);
      const legal = sitting ? vacant || exchange : spec?.choices.some(c => c.value === n);
      const tile = spec || sitting ? button("", "", () => sitting ? send(exchange ? "swap" : "seat", n) : select(n)) : node("div");
      tile.className = "ct-seat " + style;
      tile.dataset.seat = n;
      const left = n <= rows;
      const row = left ? n : data.seats.length + 1 - n;
      const start = 2 * row - 1 + (!left && data.seats.length % 2 ? 1 : 0);
      tile.style.gridArea = start + " / " + (left ? 1 : 3) + " / span 2";
      if (n === data.nextSpeaker) tile.classList.add("up-next");
      tile.title = name + (status ? " · " + status : "");
      if (spec || sitting) {
        tile.disabled = !legal;
        const label = sitting ? number(n) + " 号" + (vacant ? "" : " · " + (n === data.seat ? "我" : name)) :
          n + " 号 · " + tile.title;
        tile.setAttribute("aria-label", label);
        if (spec) tile.setAttribute("aria-pressed", String(state.choices.get(spec.action) === n));
      }
      const portrait = node("div", "ct-avatar");
      portrait.dataset.n = n;
      if (!vacant) art?.paint(portrait, avatar);
      portrait.append(node("small", "", n));
      const wolf = state.open && info?.wolves?.find(w => w.seat === n);
      const mark = state.open && (wolf ? "狼队" :
        info?.kind === "guard" && info.previous === n ? "昨守" :
        info?.kind === "beauty" && info.previous === n ? "昨魅" :
        info?.kind === "dreamer" && info.previous === n ? "昨梦" :
        info?.kind === "nightmare" && info.previous === n ? "昨恐" :
        (info?.kills?.includes(n) || info?.kill === n) ? "刀口" :
        (state.manual || info?.kind === "seer" || info?.kind === "mechanic" || info?.kind === "gargoyle" ||
          info?.kind === "magician" || info?.kind === "lucky" || data.phase === "wolf" ||
          (result?.kind === "seer" && result.target === n)) && data.marks?.[n]);
      if (n === data.seat) {
        tile.classList.add("mine");
        tile.classList.toggle("acting", !!state.open && myTurn);
      }
      if (status.includes("警长")) portrait.append(node("i", "sheriff", "警"));
      if (mark) {
        const team = mark === "狼队";
        tile.classList.toggle("pack", team);
        const badge = node("i", "mark" + (mark === "好人" ? " good" : ""), mark);
        if (team) {
          badge.prepend(node("span", "claw"));
          const label = n === data.seat ? "自己 · 狼人" : wolf?.lastNight ? "狼队友 · 最后一夜" : "狼队友";
          if (tile.hasAttribute("aria-label")) tile.setAttribute("aria-label", tile.getAttribute("aria-label") + " · " + label);
          badge.title = label;
          if (wolf?.lastNight) tile.classList.add("last-wolf");
        }
        portrait.append(badge);
      }
      if (state.open && result?.kind === "wolf" && result.target === n) tile.classList.add("locked-target");
      if (["已就绪","已阅"].includes(status)) portrait.append(node("i", "ready", "✓"));
      if (style.includes("speaking")) portrait.append(node("i", "wave", "▮▍▮"));
      tile.append(portrait, node("b", "", n === data.seat && name !== "我" ? "我·" + name : name));
      if (status) tile.append(node("span", "sr", status));
      board.append(tile);
    }
  }
  function closeSheet() {
    sheet.hidden = true;
    sheet.replaceChildren();
  }
  function showSheet(title, ...children) {
    closeSheet();
    const header = node("div", "sheet-head");
    header.append(node("strong", "", title), sheetClose);
    sheet.append(header, ...children);
    sheet.hidden = false;
    sheetClose.focus({preventScroll:true});
  }
  function settings() {
    hide();
    const items = [];
    if (privateSeat && data.automatic) {
      const label = node("label", "privacy");
      const box = node("input");
      box.type = "checkbox";
      box.checked = manualOnly;
      box.onchange = () => {
        document[localPreference] = manualOnly = box.checked;
        try { sessionStorage.setItem(privacyKey, manualOnly ? "1" : "0"); }
        catch { note.textContent = "浏览器不支持保存偏好，重载后请重新检查设置。"; }
        if (manualOnly) hide();
        else if (hasPrompt) open(false);
        closeSheet();
      };
      label.append(box, node("strong", "", "隐私保护模式"));
      items.push(label, node("p", "", "开启后，轮到你时需点「本席操作」。默认自动显示，请遮好屏幕。"));
    }
    const dim = node("label", "privacy"), box = node("input");
    box.type = "checkbox";
    box.checked = wrap.classList.contains("dim");
    box.onchange = () => {
      wrap.classList.toggle("dim", box.checked);
      document[Symbol.for(dimKey)] = box.checked;
      try { sessionStorage.setItem(dimKey, box.checked ? "1" : "0"); } catch {}
    };
    dim.append(box, node("strong", "", "夜间暗光模式"));
    items.push(dim);
    if (data.controller && data.stage === "playing") items.push(button("暂停对局", "wide", () => breaks(false)));
    items.push(node("p", "", "按住看牌，松手盖牌。切到后台会隐藏私人信息。"));
    showSheet("牌桌设置", ...items);
  }
  function hide() {
    cover();
    closeSheet();
    clearTimeout(privacyDelay);
    state.open = state.manual = false;
    state.choices.clear();
    state.mode = null;
    panel.replaceChildren();
    identity.replaceChildren();
    blast.replaceChildren();
    wrap.classList.remove("may-blast", "taking");
    history.replaceChildren();
    instruction.classList.remove("submitted");
    shield.hidden = true;
    peek.textContent = "本席操作";
    peek.setAttribute("aria-expanded", "false");
    instruction.textContent = !data.playing ? "" : data.night ? "听到自己的角色后点本席操作" :
      myTurn ? "轮到你了 · 点本席操作" : "请听主持口令";
    paintSeats();
  }
  function privacyTimer(reset=true) {
    clearTimeout(privacyDelay);
    if (info?.kind === "wolf" || ["seer","hunter","learn","grave"].includes(result?.kind)) return;
    if (!state.open || (!state.manual && !data.night && data.phase !== "death")) return;
    if (reset || !state.until) state.until = Date.now() + 20000;
    privacyDelay = setTimeout(hide, Math.max(0, state.until - Date.now()));
  }
  function breaks(extend) {
    hide();
    const options = node("div", "break-options");
    for (const n of [1,3,5,10,null]) {
      const label = n ? n + " 分钟" : "手动恢复";
      options.append(button(label, n === 3 ? "primary" : "", () => send(extend ? "extend" : "pause", n)));
    }
    showSheet(extend ? "延长休息" : "暂停对局", options, node("p", "", "时间到只提醒，由主持人确认继续。"));
  }
  function roleDetail() {
    identity.replaceChildren();
    if (myTurn) identity.append(node("strong", "turn-label",
      data.speaker === data.seat ? "轮到你发言了" : "轮到你了 · " + number(data.seat) + " 号"));
    if (!info) return;
    if (info.kind === "wolf") {
      const pack = node("div", "pack-count", "狼队存活 " + info.alive + " / " + info.total);
      const last = info.wolves.find(w => w.lastNight);
      if (last) pack.append(node("div", "", number(last.seat) + " 号 · 最后一夜"));
      identity.append(pack);
    } else if (info.kind === "mechanic") {
      identity.append(node("div", "pack-count", info.learned ? "已学 · " + info.learned : "尚未学习"));
      identity.append(node("div", "", info.hasKnife ? "已接刀" : "未接刀"));
      if (info.learned === "狼人") identity.append(node("div", "", info.pierce ? "破盾刀 ×1" : "破盾刀已用"));
      if (info.learned === "女巫") identity.append(node("div", "", info.poison ? "毒药 ×1" : "毒药已用"));
      if (info.previous) identity.append(node("div", "", "昨守 " + number(info.previous) + " 号"));
    } else if (info.kind === "gargoyle") {
      identity.append(node("div", "pack-count", info.hasKnife ? "已接刀 · 今晚落刀" : "未接刀 · 查验身份"));
    } else if (info.kind === "magician") {
      identity.append(node("div", "pack-count", info.first ? "已选 " + number(info.first) + " 号 · 请选第二位" :
        "已换过 · " + (info.used?.length ? info.used.map(number).join("、") + " 号" : "无")));
    } else if (info.kind === "beauty" && info.previous) {
      identity.append(node("div", "", "昨夜魅惑 " + number(info.previous) + " 号 · 不可连魅"));
    } else if (info.kind === "dreamer" && info.previous) {
      identity.append(node("div", "", "昨夜摄梦 " + number(info.previous) + " 号 · 再选将使其出局"));
    } else if (info.kind === "nightmare" && info.previous) {
      identity.append(node("div", "", "昨夜恐惧 " + number(info.previous) + " 号 · 不可连恐"));
    } else if (info.kind === "merchant") {
      const skillName = {1:"查验", 2:"毒药", 3:"守护"}[info.skill];
      identity.append(node("div", "pack-count", skillName ? "已选赋予 · " + skillName + " · 请选目标" : "全局一次 · 赠狼将反噬出局"));
    } else if (info.kind === "lucky") {
      const skillName = {seer:"查验", poison:"毒药", guard:"守护"}[info.skill] || "技能";
      identity.append(node("div", "pack-count", "幸运儿 · 拥有一次性" + skillName));
    }
    if ((info.kind === "seer" || info.kind === "mechanic" || info.kind === "gargoyle") && info.checks?.length) {
      const checks = new Map(info.checks.map(c => [c.target, c.camp]));
      const wolves = [...checks.values()].filter(v => v === "狼人").length;
      const recap = node("details", "checks");
      const exact = data.board === "机械狼通灵师" || info.kind === "gargoyle";
      recap.append(node("summary", "", exact ?
        "查验记录 · " + info.checks.length + " 次" : "已验 " + checks.size + " 人 · " + (checks.size - wolves) + " 好 " + wolves + " 狼"));
      for (const c of info.checks) recap.append(node("div", "", "第 " + c.round + " 夜 · " + number(c.target) + " 号 · " + c.camp));
      identity.append(recap);
    } else if (info.kind === "witch") {
      const bottles = node("div", "bottles");
      for (const [id,label] of [["antidote","解药"],["poison","毒药"]])
        bottles.append(node("span", id + (info[id] ? "" : " used"), label + (info[id] ? " ×1" : " 已用")));
      identity.append(bottles);
    } else if (info.kind === "guard" && info.previous) {
      identity.append(node("div", "", "昨夜守护 " + number(info.previous) + " 号 · 不可连守"));
    }
  }
  function send(action, value) {
    if (pending || state.waiting || document.hidden || state !== root._hand) return;
    pending = true;
    if (action !== "wolf") hide();
    note.textContent = "正在提交…";
    for (const b of wrap.querySelectorAll("button")) b.disabled = true;
    state.trigger("move", {action, value});
    releaseDelay = setTimeout(() => {
      if (state !== root._hand) return;
      pending = false;
      for (const b of wrap.querySelectorAll("button")) b.disabled = false;
      if (confirm) confirm.disabled = !state.seen;
      if (state.open) open(state.manual);
      else paintSeats();
      note.textContent = "操作结果未确认。请先核对最新进度，再决定是否重试。";
    }, 6000);
  }
  function actionPanel(spec) {
    const section = node("div", "action");
    const onBoard = special.has(spec.action);
    const selectedValue = () => state.choices.get(spec.action) ?? null;
    const commit = button(spec.label, "primary", () => {
      const value = selectedValue();
      if (spec.choices.length && !spec.choices.some(c => c.value === value)) return;
      const prior = spec.action === "seer" && info?.checks?.slice().reverse().find(c => c.target === value);
      const check = {
        explode: "确认自爆",
        explode_take: "确认自爆并带走 " + value + " 号",
        duel: "确认翻牌骑士并决斗 " + value + " 号",
        learn: value ? "确认学习 " + value + " 号" : null,
        pierce: value ? "确认破盾 " + value + " 号" : null,
        shoot: value ? "确认向 " + value + " 号开枪" : "确认不开枪",
        transfer: value ? "确认将警徽交给 " + value + " 号" : "确认撕毁警徽",
      }[spec.action] || (prior && "仍要查验 " + value + " 号");
      if (!check) return send(spec.action, value);
      if (prior) instruction.textContent = "第 " + prior.round + " 夜已验为" + prior.camp + "，要再次查验吗？";
      // Keep cancel in place. A double tap cannot approve the second prompt.
      for (const target of wrap.querySelectorAll("button.ct-seat, .commands button, .modes button, .blast button")) target.disabled = true;
      section.querySelector(".begin-take")?.remove();
      commit.disabled = false;
      commit.removeAttribute("aria-label");
      commit.textContent = "取消";
      commit.className = "";
      commit.onclick = () => open(state.manual);
      const approve = button(check, "danger wide", () => send(spec.action, value));
      approve.disabled = true;
      section.append(approve);
      setTimeout(() => { approve.disabled = false; }, 380);
    });
    if (spec.choices.length) {
      const grid = node("div", spec.action === "order" ? "options directions" : "options");
      const update = () => {
        const selected = spec.choices.find(c => c.value === selectedValue());
        const label = onBoard && selected?.value ? selected.value + " 号 · " +
          data.seats.find(s => s.n === selected.value).name : selected?.label;
        instruction.textContent = selected ? "已选 " + label : onBoard ?
          ({poison:"点头像选毒药目标", antidote:"点亮起的头像救人", wolf:"商定后由一人点头像落刀",
            explode_take:"点头像选要带走的玩家", duel:"点头像选要决斗的玩家 · 全局一次",
            charm:"点头像选今晚魅惑的对象", dream:"点头像选今晚的梦游者",
            fear:"点头像选今晚要恐惧的玩家，或不恐惧",
            merchant_target:"点头像选要赋予技能的玩家",
            lucky_guard:"点头像选幸运守护对象，或留待后夜",
            lucky_poison:"点头像选幸运毒药目标，或留待后夜",
            lucky_seer:"点头像选幸运查验目标，或留待后夜",
            gargoyle_check:"点头像查验具体身份", gargoyle_kill:"选择落刀目标或空刀",
            magic_first:"选第一位交换对象，或今晚不交换", magic_second:"选第二位交换对象",
            learn:"选择学习对象 · 仅一次", mechanic_kill:"选择普通刀目标", pierce:"选择另一人 · 破盾刀仅一次"}[spec.action] || "点头像选择对象") : "请选择";
        commit.disabled = !selected;
        if (spec.action === "explode_take") {
          commit.className = "danger";
          commit.textContent = selected ? "带走 " + selected.value + " 号" : "请选择目标";
        }
        if (spec.action === "duel") {
          commit.className = "danger";
          commit.textContent = selected ? "决斗 " + selected.value + " 号" : "请选择目标";
        }
        if (spec.action === "wolf" || spec.action === "gargoyle_kill") commit.textContent = selected?.value === 0 ? "确认空刀" : spec.label;
        if (spec.action === "magic_first") commit.textContent = selected?.value === 0 ? "确认不交换" : selected ? "已选 " + selected.value + " 号 · 下一步" : "请选择";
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
        const pick = button(choice.label, "option", () => choose(choice.value));
        pick.dataset.value = choice.value;
        grid.append(pick);
      }
      if (grid.children.length) section.append(grid);
      if (onBoard) section.classList.add("target");
      update();
    } else if (spec.action === "explode") {
      commit.className = "danger explode";
      commit.setAttribute("aria-label", spec.label);
      commit.textContent = "狼人自爆";
    } else if (spec.action === "skip") {
      commit.className = "";
    }
    section.append(commit);
    return section;
  }
  function resultCard(outcome) {
    const card = node("div", "outcome " + outcome.kind);
    card.setAttribute("role", "status");
    const target = outcome.target;
    const name = target ? number(target) + " 号 · " + data.seats[target - 1].name : "空刀";
    if (outcome.kind === "grave") {
      if (target) {
        card.classList.toggle("negative", outcome.camp === "狼人");
        card.append(node("b", "", "昨日放逐 · " + name), node("strong", "", outcome.camp + "阵营"));
      } else {
        card.append(node("b", "", data.notes?.[0] || "没有放逐结果"));
      }
    } else if (outcome.kind === "learn") {
      card.classList.add("vision");
      card.append(node("b", "", "已学习 · " + name), node("strong", "", outcome.role));
    } else if (outcome.kind === "seer") {
      card.classList.add("vision");
      const exact = data.board === "机械狼通灵师" || info?.kind === "gargoyle";
      card.classList.toggle("negative", ["狼人","机械狼","石像鬼","白狼王","狼美人"].includes(outcome.camp));
      card.append(node("b", "", name), node("strong", "", outcome.camp + (exact ? "" : "阵营")));
    } else if (outcome.kind === "hunter") {
      card.classList.toggle("negative", !outcome.canShoot);
      card.append(node("span", "rifle"), node("strong", "", outcome.canShoot ? "可开枪" : "不可开枪"));
    } else {
      card.append(node("b", "done", "狼队已行动"), node("strong", "", name));
    }
    return card;
  }
  function open(manual, restore=false) {
    if (document.hidden || state.waiting || pending) return;
    state.open = true;
    state.manual = manual;
    closeSheet();
    peek.textContent = manual ? "隐藏本席操作" : "本席操作";
    peek.setAttribute("aria-expanded", String(manual));
    shield.hidden = manual;
    roleDetail();
    blast.replaceChildren();
    panel.replaceChildren();
    history.replaceChildren();
    paintSeats();
    instruction.classList.toggle("submitted", !!data.submitted && !result);
    instruction.textContent = result ? "" : data.submitted ? "本轮已提交" :
      data.actions.length || data.notes?.length ? "" : "当前无需操作";
    // Only the server can offer self-destruct or duel. In privacy mode this panel
    // and all role markers still require an explicit tap.
    const take = data.actions.find(a => a.action === "explode_take");
    const duel = data.actions.find(a => a.action === "duel");
    const taking = take && state.mode === "explode_take";
    const dueling = duel && state.mode === "duel";
    const visible = taking ? [take] : dueling ? [duel] : data.actions.filter(a => a !== take && a !== duel);
    wrap.classList.toggle("taking", !!(taking || dueling));
    const messages = manual ? data.private : data.notes || [];
    if (result) history.append(resultCard(result));
    else if (messages.length) history.append(node("div", "message", messages.at(-1)));
    if (result ? manual && messages.length : messages.length > 1) {
      const records = button(manual ? "全部私密记录" : "本轮消息", "link", () => {
        showSheet("仅自己可见", ...messages.slice().reverse().map(text => node("p", "", text)));
      });
      history.append(records);
    }
    const modes = visible.filter(s => special.has(s.action));
    const current = modes.find(s => s.action === state.mode) || modes[0];
    if (modes.length > 1) {
      const tabs = node("div", "row modes");
      for (const spec of modes) {
        const tab = button(({antidote:"解药", poison:"毒药"})[spec.action] || spec.label, spec.action, () => {
          state.choices.clear();
          state.mode = spec.action;
          open(state.manual);
        });
        tab.setAttribute("aria-pressed", String(spec === current));
        tabs.append(tab);
      }
      history.append(tabs);
    }
    for (const spec of visible) {
      if (special.has(spec.action) && spec !== current) continue;
      const controls = actionPanel(spec);
      if (spec.action === "explode" && take) {
        const ordinary = controls.querySelector("button");
        ordinary.textContent = "普通自爆";
        ordinary.setAttribute("aria-label", "普通自爆");
        controls.append(button("自爆带人", "danger begin-take", () => {
          state.choices.clear();
          state.mode = "explode_take";
          open(state.manual);
        }));
      }
      (spec.action === "explode" ? blast : panel).append(controls);
    }
    if (duel && !dueling) {
      blast.append(button("骑士决斗", "danger begin-take", () => {
        state.choices.clear();
        state.mode = "duel";
        open(state.manual);
      }));
    }
    if (taking || dueling) {
      panel.append(button("返回", "wide exit-take", () => {
        state.choices.clear();
        state.mode = null;
        open(state.manual);
      }));
    }
    wrap.classList.toggle("may-blast", !!blast.children.length);
    privacyTimer(!restore);
  }

  const sky = node("div", "sky");
  sky.setAttribute("aria-hidden", "true");
  sky.append(node("div", "mist"), node("div", "stars"));
  const emblem = node("div", "emblem");
  if (data.speaker) {
    const avatar = node("div", "ct-avatar speaker");
    avatar.dataset.n = data.speaker;
    art?.paint(avatar, data.seats[data.speaker - 1].avatar);
    emblem.append(avatar, node("strong", "", data.speaker + " 号 · " + data.seats[data.speaker - 1].name));
  } else if (data.stage === "ended") {
    emblem.append(node("span", "victory", "♛"));
  } else {
    emblem.append(node("div", "orb"));
  }
  phase.append(node("small", "badge", data.badge), node("h2", "", data.title), time, meter,
               node("p", "", data.prompt));
  if (data.nextSpeaker) phase.append(node("div", "up-label", "下一位 · " + number(data.nextSpeaker) + " 号"));
  if (data.tally) {
    const summary = node("div", "vote-summary");
    const votes = Object.entries(data.tally.votes).sort((a,b) => b[1] - a[1]);
    if (data.tally.abstain) votes.push(["弃票", data.tally.abstain]);
    const max = Math.max(1, ...votes.map(row => row[1]));
    summary.append(node("b", "", data.tally.title + " · 计票"));
    for (const [seat, count] of votes) {
      const line = node("div", "vote-line");
      const bar = node("i");
      bar.style.width = (count / max * 100) + "%";
      line.append(bar, node("span", "", seat === "弃票" ? seat : number(seat) + " 号"), node("b", "", count + " 票"));
      summary.append(line);
    }
    phase.append(summary);
    setTimeout(() => summary.remove(), 5500);
  }
  center.append(emblem, phase);
  if (data.stage === "paused") center.append(restClock);
  if (rest.requested && data.controller) {
    const req = node("div", "request");
    req.append(node("strong", "", "有玩家申请暂停"),
      button("同意 3 分钟", "primary", () => send("pause", 3)),
      button("其他时长", "", () => breaks(false)), button("忽略", "", () => send("dismiss_pause", null)));
    center.prepend(req);
  }
  if (data.stage === "seating" && data.canSit) {
    center.append(node("p", "guide", data.ready ? "已就绪 · " + data.seat + " 号" :
      data.seat ? "已选 " + data.seat + " 号 · " + (data.swap ? "点未就绪玩家换座" : "可换空位") : "点两侧空位入座"));
    if (data.swap && !data.ready) {
      for (const n of data.swap.incoming)
        center.append(button("同意与 " + n + " 号换座", "wide", () => send("swap", n)));
      if (data.swap.outgoing)
        center.append(button("撤回与 " + data.swap.outgoing + " 号换座", "wide", () => send("swap", data.swap.outgoing)));
    }
    if (data.seat) center.append(button(data.ready ? "取消就绪" : "确认座位", "primary wide",
      () => send(data.ready ? "unready" : "ready", null)));
  }
  if (data.stage === "paused" && data.controller && rest.phase === "rest") {
    center.append(button("继续对局", "primary wide", () => send("resume", null)));
    if (rest.remaining != null) center.append(button("延长休息", "wide", () => breaks(true)));
  }
  if (privateSeat && data.stage === "cards") {
    hold.classList.add("deal");
    center.append(hold);
    if (confirm) {
      center.append(confirm);
      if (data.automatic) center.append(node("div", "hint", manualOnly ? "隐私保护已开启" : "轮到你时自动显示操作，请遮好屏幕"));
    }
    else center.append(node("div", "guide", "已确认身份"));
  } else if (privateSeat) dock.append(hold);
  if (data.playing) {
    center.append(identity, history, instruction, panel, shield);
    dock.append(peek);
    center.addEventListener("click", () => privacyTimer());
    center.addEventListener("keydown", () => privacyTimer());
  }
  if (data.stage === "playing" || data.records?.length) {
    dock.append(button("记录", "", () => {
      hide();
      const lines = data.records?.length ? data.records.slice().reverse() : ["暂时没有公开记录"];
      showSheet("公开记录", ...lines.map(t => node("p", "", t)));
    }));
  }
  if (data.boardGuide) {
    dock.append(button("规则", "", () => {
      hide();
      const g = data.boardGuide;
      showSheet("板子速查 · " + g.title,
        node("p", "", "阵容：" + g.roles.join("、")),
        node("p", "", "夜间顺序：" + g.order.join(" → ")),
        node("p", "", "要点：" + g.tags.join(" · ")));
    }));
  }
  if (privateSeat || (data.controller && data.stage === "playing")) {
    dock.append(button("设置", "", settings));
  }
  center.append(note);
  const field = node("div", "field");
  field.append(sky, board, center, blast, sheet);
  if (!data.public && ["playing","judge"].includes(data.stage) && (data.controller || rest.can_request)) {
    const quick = button("Ⅱ", "quick-break", () => {
      if (data.controller) return breaks(false);
      hide();
      showSheet("申请暂停", node("p", "", "仅向主持人匿名提示，等待同意后再休息。"),
        button("匿名申请暂停", "primary wide", () => send("request_pause", null)));
    });
    quick.setAttribute("aria-label", data.controller ? "快捷暂停" : "申请暂停");
    field.append(quick);
  }
  wrap.append(field, dock);
  if (data.preflight && !data.public) {
    state.checklist = hostChecklist(data.preflight);
    wrap.append(state.checklist);
  }
  wrap.onkeydown = e => { if (e.key === "Escape") hide(); };
  shield.hidden = true;
  if (data.playing && !document.hidden && (previous ? state.open : autoOpen)) open(!!state.manual, true);
  else hide();
  root.replaceChildren(wrap);

  function waitForSync() {
    if (data.public || data.stage === "ended") return;
    // Neither a timeout nor a sleeping tab proves whether a move arrived.
    // Ask only for a new projection, never replay a pending command.
    clearTimeout(releaseDelay);
    hide();
    state.waiting = true;
    if (state.checklist) state.checklist.hidden = true;
    for (const b of wrap.querySelectorAll("button")) b.disabled = true;
    note.textContent = "等待同步座位和进度。若长时间无响应，请刷新并用原账号进入本桌。";
  }
  const obscured = () => {
    waitForSync();
    if (state.waiting && !document.hidden) state.trigger("wake", true);
  };
  if (state.waiting) waitForSync();
  state.connect = (seconds, trigger, count, restSeconds) => {
    clearTimeout(dismissal);
    state.trigger = trigger;
    if (data.stage === "paused") restClock.textContent = restSeconds == null ? "手动恢复" :
      number(Math.floor(restSeconds / 60)) + ":" + number(restSeconds % 60);
    meter.hidden = !count;
    if (count) {
      const label = ["join","withdraw"].includes(data.phase) ? "已选择" : "已投票";
      meterLabel.textContent = label + " " + count.done + " / " + count.total;
      meterTrack.setAttribute("aria-label", label);
      meterTrack.max = count.total;
      meterTrack.value = count.done;
    }
    time.hidden = seconds == null;
    if (seconds != null) {
      time.textContent = seconds ? number(Math.floor(seconds / 60)) + ":" + number(seconds % 60) : "等待操作";
      time.title = data.night || data.phase === "death" ? "最短等待时间" : "发言时间";
      time.dataset.label = seconds ? (data.night || data.phase === "death" ? "最短等待" : "发言剩余") : "";
    }
    window.addEventListener("blur", hide);
    window.addEventListener("pagehide", hide);
    document.addEventListener("visibilitychange", obscured);
    window.addEventListener("offline", waitForSync);
    window.addEventListener("online", obscured);
    return () => {
      window.removeEventListener("blur", hide);
      window.removeEventListener("pagehide", hide);
      document.removeEventListener("visibilitychange", obscured);
      window.removeEventListener("offline", waitForSync);
      window.removeEventListener("online", obscured);
      // A timer refresh immediately reconnects the same projection.
      dismissal = setTimeout(() => {
        clearTimeout(releaseDelay);
        clearTimeout(privacyDelay);
        cover();
      }, 0);
    };
  };
  return state.connect(remaining, setTriggerValue, progress, rest.remaining);
}
