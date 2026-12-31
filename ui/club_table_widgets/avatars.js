// Only public image bytes are cached. The containing document may outlive
// several hands, accounts and component roots. Never cache a roster here.
function avatarBook({sheets = {}, tiles = {}}) {
  const images = document[Symbol.for("swv.club.portraitImages")] ??= new Map();
  function cell(id) {
    const match = typeof id === "string" && /^(forest|traveler|fantasy)_(0[1-9]|1[0-2])$/.exec(id);
    const neutral = id === "neutral";
    if (!match && !neutral) return null;
    const tile = tiles[id];
    let src;
    if (neutral && tile) {
      if (!/^data:image\/svg\+xml;base64,[a-z0-9+/]+=*$/i.test(tile)) return null;
      src = tile;
    } else if (tile && /^data:image\/(?:webp|png|jpeg);base64,/.test(tile)) src = tile;
    else {
      const source = sheets[neutral ? id : match[1]];
      if (!source) return null;
      try {
        const url = new URL(source.replace(/^\/media\//, "./media/"), document.baseURI);
        if (url.origin !== new URL(document.baseURI).origin || !/^https?:$/.test(url.protocol)) return null;
        src = url.href;
      } catch { return null; }
    }
    if (!images.has(src)) {
      const image = new Image();
      const loaded = new Promise(resolve => {
        image.onerror = () => resolve(null);
        image.onload = async () => {
          try {
            if (image.decode) await image.decode();
            const valid = tile || neutral ? image.naturalWidth > 0 && image.naturalWidth === image.naturalHeight :
              image.naturalWidth === 512 && image.naturalHeight === 384;
            resolve(valid ? image : null);
          } catch { resolve(null); }
        };
        image.src = src;
      });
      images.set(src, loaded);
      // Bound the cache when a hosted process changes its media paths.
      if (images.size > 48) images.delete(images.keys().next().value);
    }
    const index = neutral ? 0 : Number(match[2]) - 1;
    return {loaded:images.get(src), tile:neutral || !!tile, x:index % 4, y:Math.floor(index / 4)};
  }
  function paint(target, id) {
    if (!id) return;
    const source = cell(id);
    target.dataset.avatarState = "fallback";
    if (id === "neutral") {
      // Keep a neutral occupant distinct from a vacant seat even offline.
      target.dataset.avatar = id;
      target.style.backgroundColor = "#516c7c";
      target.style.backgroundSize = "cover";
      target.style.backgroundImage = "radial-gradient(circle at 50% 35%,#e2ebef 21%,transparent 22%)," +
        "radial-gradient(ellipse 36% 36% at 50% 95%,#e2ebef 97%,transparent 100%)";
    }
    if (!source) return;
    target.dataset.avatar = id;
    source.loaded.then(image => {
      if (!image || target.dataset.avatar !== id) return;
      target.style.backgroundImage = "url(" + JSON.stringify(image.src) + ")";
      target.style.backgroundSize = source.tile ? "cover" : "400% 300%";
      target.style.backgroundPosition = (source.x * 100 / 3) + "% " + (source.y * 50) + "%";
      target.dataset.avatarState = "ready";
    });
  }
  async function crop(id) {
    const source = cell(id);
    if (!source) return null;
    const image = await source.loaded;
    if (!image) return null;
    return source.tile ? [image, 0, 0, image.naturalWidth, image.naturalHeight] :
      [image, source.x * 128, source.y * 128, 128, 128];
  }
  return {paint, crop};
}
