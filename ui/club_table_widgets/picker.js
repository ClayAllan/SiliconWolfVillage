// A single state value works both inside a form and at the live roster check.
// Only public, server-supplied presets enter this component.
export default function ({parentElement, data, setStateValue, key}) {
  if (ArrayBuffer.isView(data) || data instanceof ArrayBuffer) data = JSON.parse(new TextDecoder().decode(data));
  const root = parentElement.querySelector(".cp-picker");
  setPortraitSheet(root, "--cp-atlas", data.atlas, data.fallback);
  setPortraitSheet(root, "--cp-extra", data.extraAtlas, data.extraFallback);
  if (data.svgAtlas) setPortraitSheet(root, "--cp-svg", data.svgAtlas, data.svgFallback);
  if (root._picker && root._picker.key === key && root._picker.saved === data.selected) {
    root._picker.set = setStateValue;
    return;
  }
  root.replaceChildren();
  root.dataset.picker = data.picker;
  const state = root._picker = {key, saved:data.selected, set:setStateValue};
  const node = (parent, tag, style, text) => {
    const el = document.createElement(tag);
    el.className = style;
    if (text) el.textContent = text;
    parent.append(el);
    return el;
  };
  const group = label => {
    const el = node(root, "div", "cp-group");
    el.setAttribute("role", "group");
    el.setAttribute("aria-label", label);
    return el;
  };
  const button = (parent, style, label, click) => {
    const el = node(parent, "button", style);
    el.type = "button";
    el.setAttribute("aria-label", label);
    el.onclick = event => {
      event.stopPropagation();
      click();
    };
    return el;
  };
  node(root, "div", "cp-title", data.title + "与板子");
  const sizes = group(data.title);
  const cards = group("选择板子");
  cards.classList.add("cp-options");
  const message = node(root, "p", "cp-reselect");
  message.setAttribute("role", "status");
  const detail = node(root, "details", "cp-detail");
  const summary = node(detail, "summary");
  const lineup = node(detail, "div");
  let active = data.choices.find(p => p.index === data.selected);
  let count = active?.size ?? -data.selected;
  let recommend = data.picker === "club_publish" && active?.board === null;
  const tabs = data.sizes.map(size => {
    const el = button(sizes, "cp-size", size + " 人", () => {
      if (count === size) return;
      count = size;
      // An unchanged family may follow the count. An unavailable one
      // always requires a new click, including when only one choice exists.
      active = active && data.choices.find(p => p.size === count &&
        (p.title === active.title || (recommend && p.board === null)));
      draw();
      state.set("selection", active?.index ?? -count);
    });
    el.textContent = size;
    return el;
  });
  function draw() {
    tabs.forEach((el,i) => el.setAttribute("aria-pressed", String(data.sizes[i] === count)));
    cards.replaceChildren();
    for (const row of data.choices.filter(p => p.size === count)) {
      const option = button(cards, "cp-option", row.title, () => {
        if (row === active) return;
        recommend = false;
        active = row;
        draw();
        cards.querySelector('[aria-pressed="true"]')?.focus({preventScroll:true});
        state.set("selection", row.index);
      });
      option.setAttribute("aria-pressed", String(active === row));
      const description = (row.dualRole ? row.dualRole + "双边。" : row.dual ? "守卫双边。" : "") + row.difference;
      option.setAttribute("aria-description", description);
      const icon = node(option, "span", "cp-art");
      icon.setAttribute("aria-hidden", "true");
      const slot = Number.isInteger(row.icon) ? row.icon :
        (row.title.startsWith("白狼王") ? (row.title.endsWith("守墓人") ? 10 : 8) : row.mechanical ? 1 : row.title === "预女守" ? 6 : 3);
      if (slot >= 16) icon.style.setProperty("--cp-atlas", "var(--cp-svg)");
      else if (slot >= 8) icon.style.setProperty("--cp-atlas", "var(--cp-extra)");
      const pos = slot % 8;
      icon.style.setProperty("--pos", (pos % 4)*100/3+"% "+Math.floor(pos/4)*100+"%");
      const text = node(option, "span", "cp-text");
      node(text, "strong", "cp-name", row.title);
      if (row.trial) node(text, "small", "cp-trial", "试玩");
      node(text, "span", "cp-difference", description);
      node(option, "span", "cp-check", row === active ? "✓" : "");
    }
    message.hidden = Boolean(active);
    message.textContent = active ? "" : "人数已变，原玩法不适用。请重新选择玩法。";
    detail.hidden = !active;
    summary.textContent = active ? "查看阵容 · " + active.counts : "";
    lineup.textContent = active?.deck ?? "";
  }
  draw();
}
