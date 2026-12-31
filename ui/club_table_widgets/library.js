// The catalogue is public. Filtering and expanding never call either engine.
export default function ({parentElement, data}) {
  if (ArrayBuffer.isView(data) || data instanceof ArrayBuffer) data = JSON.parse(new TextDecoder().decode(data));
  const root = parentElement.querySelector(".swv-library");
  const state = root.library ??= {mode: "全部模式", camp: "全部阵营", selected: null};
  data.sheets.forEach(({url, fallback}, i) => setPortraitSheet(root, "--sl-sheet-" + i, url, fallback));
  function node(tag, cls, text) {
    const el = document.createElement(tag);
    el.className = cls;
    if (text) el.textContent = text;
    return el;
  }
  function button(cls, label) {
    const el = node("button", cls, label);
    el.type = "button";
    return el;
  }
  function available(card) {
    if (state.mode === "AI 对局") return card.ai.length > 0;
    if (state.mode === "线下俱乐部") return Object.keys(card.club).length > 0;
    return true;
  }
  function filters(key, labels) {
    const group = node("div", "sl-" + key);
    group.setAttribute("role", "group");
    group.setAttribute("aria-label", key === "mode" ? "游戏模式" : "角色阵营");
    for (const label of labels) {
      const option = button("", label);
      option.setAttribute("aria-pressed", String(state[key] === label));
      option.disabled = key === "camp" && label !== "全部阵营" &&
        !data.cards.some(card => available(card) && card.camp === label);
      option.onclick = () => {
        state[key] = label;
        state.selected = null;
        if (key === "mode" && !data.cards.some(card => available(card) && card.camp === state.camp)) {
          state.camp = "全部阵营";
        }
        render();
        root.querySelector(".sl-" + key + " [aria-pressed=true]").focus({preventScroll:true});
      };
      group.append(option);
    }
    return group;
  }
  function detail(card) {
    const panel = node("article", "sl-detail");
    panel.append(node("strong", "", card.name + " · " + (card.camp === "特殊" ? "阵营随情侣而定" : card.camp + "阵营")),
      node("p", "", card.cue));
    const close = button("sl-close", "×");
    close.setAttribute("aria-label", "收起详情");
    close.onclick = () => root.querySelector(".sl-card[aria-expanded=true]").click();
    panel.append(close);
    if (card.skill) {
      panel.append(node("p", "sl-skill", "线下玩法　" + card.skill));
      for (const [name, sizes] of Object.entries(card.club)) {
        panel.append(node("div", "sl-set", name + " · " + sizes.join(" / ") + " 人"));
      }
      const link = node("a", "", "前往线下约局　↗");
      link.href = "?play=club";
      link.target = "_self";
      panel.append(link);
    }
    if (card.ai.length) {
      const boards = node("details", "");
      boards.append(node("summary", "", "AI 对局 · " + card.ai.length + " 套板子"));
      for (const board of card.ai) boards.append(node("div", "sl-set", board));
      panel.append(boards);
    }
    return panel;
  }
  function render() {
    const grid = node("div", "sl-grid");
    for (const card of data.cards) {
      if (!available(card) || (state.camp !== "全部阵营" && state.camp !== card.camp)) continue;
      const selected = state.selected === card.name;
      const tile = button("sl-card");
      tile.dataset.camp = card.camp;
      tile.dataset.index = card.index;
      tile.setAttribute("aria-label", "查看" + card.name);
      tile.setAttribute("aria-expanded", String(selected));
      const picture = node("span", "sl-art");
      picture.style.backgroundImage = "var(--sl-sheet-" + Math.floor(card.index / 8) + ")";
      picture.style.backgroundPosition = (card.index % 4) * 100 / 3 + "% " + Math.floor(card.index % 8 / 4) * 100 + "%";
      const modes = [card.ai.length && "AI", card.skill && "线下"].filter(Boolean).join(" · ");
      tile.append(picture, node("span", "sl-side", card.camp), node("strong", "", card.name),
        node("small", "", modes));
      tile.onclick = () => {
        state.selected = selected ? null : card.name;
        render();
        const target = root.querySelector('.sl-card[data-index="' + card.index + '"]');
        target.focus({preventScroll:true});
        (selected ? target : root.querySelector(".sl-detail")).scrollIntoView({block:"nearest"});
      };
      grid.append(tile);
      if (selected) grid.append(detail(card));
    }
    root.replaceChildren(filters("mode", ["全部模式", "AI 对局", "线下俱乐部"]),
      filters("camp", ["全部阵营", "好人", "狼人", "特殊"]), grid);
  }
  render();
}
