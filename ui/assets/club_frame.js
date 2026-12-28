export default function({data, parentElement, setStateValue, setTriggerValue}) {
  // Keep the live frame stable while the server echoes newer draft versions.
  const {source, draft, paused, resuming, audio} = JSON.parse(new TextDecoder().decode(data));
  const frame = parentElement.querySelector('iframe');
  let watcher, prompts;
  const bind = () => {
    const page = frame.contentDocument;
    if (!page?.body) return;
    frame.contentWindow.clubSound?.(audio);
    frame.contentWindow.clubFinish = report => setStateValue("report", report === null ? null : JSON.stringify(report));
    if (draft !== undefined) {
      frame.contentWindow.clubDraft = value => setTriggerValue("draft", JSON.stringify(value));
      frame.contentWindow.clubRestore?.(draft);
      frame.contentWindow.postMessage({type:"club-pause", paused:!!paused, resuming:!!resuming}, "*");
    }
    // The digital judge mounts the sound controls on its first authorized restore.
    const mixKey = "swv.club.mix.v1";
    frame.contentWindow.clubBindMixer?.(() => localStorage.getItem(mixKey), values => {
      if (Array.isArray(values) && values.length === 3 && typeof values[0] === "boolean" &&
          values.slice(1).every(n => Number.isInteger(n) && n >= 0 && n <= 100)) {
        localStorage.setItem(mixKey, JSON.stringify([values[0], values[1], values[2]]));
      }
    });
    const fit = () => {
      const height = Math.ceil(page.body.getBoundingClientRect().bottom) + 12;
      if (height > 40 && height < 32000 && Math.abs(frame.offsetHeight-height)>1) {
        frame.style.height = height + 'px';
      }
    };
    watcher?.disconnect();
    // A fixed confirmation in a tall child frame may be above the phone viewport.
    prompts?.disconnect();
    prompts = new MutationObserver(() => {
      const button = page.querySelector('#erase:not([hidden]) [data-do="confirmClear"], #curtain:not([hidden]) #unlock');
      if (button) requestAnimationFrame(() => {
        const main = document.querySelector('[data-testid="stMain"]');
        const top = frame.getBoundingClientRect().top + button.getBoundingClientRect().top;
        main?.scrollBy({top: top - window.innerHeight/2, behavior:"instant"});
      });
    });
    for (const overlay of page.querySelectorAll('#erase, #curtain')) {
      prompts.observe(overlay, {attributes:true,attributeFilter:["hidden"]});
    }
    watcher = new ResizeObserver(fit);
    watcher.observe(page.body);
    fit();
  };
  frame.onload = bind;
  if (frame.srcdoc !== source) frame.srcdoc = source;
  else bind();
  return () => { prompts?.disconnect(); watcher?.disconnect(); frame.onload = null; };
}
