// Local preview. Only the submitted preset identifier leaves this component.
export default function ({parentElement, data, setStateValue, key}) {
  if (ArrayBuffer.isView(data) || data instanceof ArrayBuffer) data = JSON.parse(new TextDecoder().decode(data));
  const root = parentElement.querySelector(".ca-picker");
  const signature = JSON.stringify([key, data]);
  if (root._choices?.signature === signature) {
    root._choices.set = setStateValue;
    return;
  }
  const state = root._choices = {signature, set:setStateValue};
  root.replaceChildren();
  const groups = {forest:"月影森林", traveler:"暮色旅人", fantasy:"星夜幻想"};
  const cache = new Map();
  const node = (parent, tag, style, text) => {
    const item = document.createElement(tag);
    item.className = style;
    if (text) item.textContent = text;
    parent.append(item);
    return item;
  };
  const button = (parent, text, callback) => {
    const btn = node(parent, "button", "", text);
    btn.type = "button";
    btn.onclick = event => { event.stopPropagation(); callback(); };
    return btn;
  };
  const load = group => {
    if (!data.sheets[group]) return null;
    if (!cache.has(group)) {
      const src = new URL(data.sheets[group].replace(/^\/media\//, "./media/"), document.baseURI).href;
      if (new URL(src).origin !== new URL(document.baseURI).origin) return null;
      const image = new Image();
      image.src = src;
      cache.set(group, image.decode().then(() =>
        (group === "neutral" ? image.naturalWidth === 128 && image.naturalHeight === 128 :
          image.naturalWidth === 512 && image.naturalHeight === 384) ? src : null
      ).catch(() => null));
    }
    return cache.get(group);
  };
  async function paint(el, id) {
    const [group, ordinal] = id.split("_");
    const index = Number(ordinal) - 1;
    el.dataset.avatar = id;
    el.classList.add("ca-fallback");
    el.style.backgroundImage = "";
    el.style.backgroundSize = "";
    el.style.backgroundPosition = "";
    const src = await load(group);
    if (el.dataset.avatar !== id || !src) return;
    el.classList.remove("ca-fallback");
    el.style.backgroundImage = "url(" + JSON.stringify(src) + ")";
    el.style.backgroundSize = group === "neutral" ? "cover" : "400% 300%";
    el.style.backgroundPosition = group === "neutral" ? "center" :
      ((index % 4) * 100 / 3) + "% " + (Math.floor(index / 4) * 50) + "%";
  }
  const head = node(root, "div", "ca-head");
  const preview = node(head, "span", "ca-face");
  const caption = node(head, "strong", "");
  caption.setAttribute("aria-live", "polite");
  const tabs = node(root, "div", "ca-tabs");
  const grid = node(root, "div", "ca-grid");
  let selected = data.current;
  function update() {
    const id = selected || data.defaultId;
    paint(preview, id);
    const label = selected ? data.catalog[id] : "默认头像";
    caption.textContent = label + (selected === data.current ? "" : " · 待保存");
    for (const btn of grid.children) btn.setAttribute("aria-pressed", btn.dataset.id === selected);
  }
  function select(id) {
    selected = id;
    state.set("selection", id);
    update();
  }
  function show(group) {
    for (const tab of tabs.children) tab.setAttribute("aria-pressed", tab.dataset.group === group);
    grid.replaceChildren();
    for (const [id, name] of Object.entries(data.catalog)) {
      if (!id.startsWith(group + "_")) continue;
      const btn = button(grid, "", () => select(id));
      btn.setAttribute("aria-label", name);
      btn.dataset.id = id;
      const face = node(btn, "span", "ca-face");
      face.setAttribute("aria-hidden", "true");
      paint(face, id);
      btn.title = name;
    }
    update();
  }
  for (const [group, name] of Object.entries(groups)) {
    button(tabs, name, () => show(group)).dataset.group = group;
  }
  button(root, "恢复默认头像", () => select("")).className = "ca-reset";
  show(selected ? selected.split("_")[0] : "forest");
}
