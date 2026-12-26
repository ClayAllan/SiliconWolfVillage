export default function({data, parentElement, setStateValue}) {
  const source = new TextDecoder().decode(data);
  const frame = parentElement.querySelector('iframe');
  let watcher;
  const bind = () => {
    const page = frame.contentDocument;
    if (!page?.body) return;
    frame.contentWindow.clubFinish = report => setStateValue("report", JSON.stringify(report));
    const fit = () => {
      const height = Math.ceil(page.body.getBoundingClientRect().bottom) + 12;
      if (height > 40 && height < 32000 && Math.abs(frame.offsetHeight-height)>1) {
        frame.style.height = height + 'px';
      }
    };
    watcher?.disconnect();
    watcher = new ResizeObserver(fit);
    watcher.observe(page.body);
    fit();
  };
  frame.onload = bind;
  if (frame.srcdoc !== source) frame.srcdoc = source;
  else bind();
  return () => { watcher?.disconnect(); frame.onload = null; };
}
