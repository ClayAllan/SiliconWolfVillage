// A single state value works both inside a form and at the live roster check.
// Only public, server-supplied presets enter this component.
export default function ({parentElement, data, setStateValue, key}) {
  if (ArrayBuffer.isView(data) || data instanceof ArrayBuffer) data = JSON.parse(new TextDecoder().decode(data));
  const root = parentElement.querySelector(".cp-picker");
  if (root._picker && root._picker.key === key && root._picker.saved === data.selected) {
    root._picker.set = setStateValue;
    return;
  }
  root.replaceChildren();
  root.dataset.picker = data.picker;
  root.style.setProperty("--cp-atlas", "url(" + data.atlas + ")");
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
  const lookup = (size, mechanical) => data.choices.find(p => p.size === size && p.mechanical === mechanical);
  let active = data.choices[data.selected];
  const tabs = data.sizes.map(size => {
    const el = button(sizes, "cp-size", size + " 人", () => {
      select(lookup(size, active.mechanical) || lookup(size, false));
    });
    el.textContent = size;
    return el;
  });
  const tiles = [false, true].map(mechanical => {
    const el = button(cards, "cp-card" + (mechanical ? " cp-machine" : ""), "", () => {
      select(lookup(active.size, mechanical));
    });
    const art = node(el, "span", "cp-art");
    art.setAttribute("aria-hidden", "true");
    const tag = node(art, "span", "cp-tag");
    const name = node(el, "strong", "cp-name");
    const meta = node(el, "span", "cp-counts");
    return {el, mechanical, name, tag, meta};
  });
  function draw() {
    tabs.forEach((el, i) => el.setAttribute("aria-pressed", data.sizes[i] === active.size));
    for (const {el, mechanical, name, tag, meta} of tiles) {
      const config = lookup(active.size, mechanical);
      el.disabled = !config;
      el.setAttribute("aria-pressed", active === config);
      name.textContent = config?.title || "机械狼通灵师";
      meta.textContent = config?.counts || "仅限 9–12 人";
      tag.textContent = config?.dual ? "守卫双边" : "";
      el.setAttribute("aria-label", name.textContent);
      el.setAttribute("aria-description", meta.textContent + " " + tag.textContent);
    }
  }
  function select(next) {
    if (!next || active === next) return;
    active = next;
    draw();
    state.set("selection", active.index);
  }
  draw();
}
