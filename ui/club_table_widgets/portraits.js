// Background images can receive an HTML document with status 200 on a hosted mount.
function setPortraitSheet(root, property, source, fallback) {
  const cache = root.portraitSheets ??= new Map();
  const url = new URL(source.replace(/^\/media\//, "./media/"), document.baseURI);
  const src = url.href;
  if (cache.get(property)?.src === src) return;
  const image = new Image();
  cache.set(property, image);
  const show = (value, state) => {
    if (cache.get(property) !== image) return;
    root.style.setProperty(property, "url(" + JSON.stringify(value) + ")");
    root.setAttribute("data-sheet-" + property.slice(2), state);
  };
  show(fallback, "loading");
  image.onload = () => {
    if (image.naturalWidth === 1024 && image.naturalHeight === 512) show(src, "ready");
    else show(fallback, "fallback");
  };
  image.onerror = () => show(fallback, "fallback");
  image.src = src;
}
