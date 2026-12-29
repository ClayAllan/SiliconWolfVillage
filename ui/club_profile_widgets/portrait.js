// The header receives public labels and a local static asset only.
export default function ({parentElement, data, setTriggerValue}) {
  const root = parentElement.querySelector(".c-profile");
  root.querySelector("h2").textContent = data.nickname;
  root.querySelector("div > span").textContent = data.role;
  const face = root.querySelector(".c-avatar");
  face.setAttribute("aria-label", data.label);
  face.style.removeProperty("--portrait");
  if (data.image) {
    const url = new URL(data.image, document.baseURI);
    if (url.origin === new URL(document.baseURI).origin) {
      face.style.setProperty("--portrait", "url(" + JSON.stringify(url.href) + ")");
    }
  }
  root.querySelector("button").onclick = () => setTriggerValue("open", true);
}
