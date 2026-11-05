/* Display-only bridge; only the embedding window can select a supported scheme. */
(()=>{
  const apply=value=>{
    if(!['light','dark','grey'].includes(value))return;
    document.documentElement.dataset.colorScheme=value;
    document.documentElement.style.colorScheme=value==='light'?'light':'dark';
    document.documentElement.classList.toggle('dark',value!=='light');
  };
  const material = data => {
    const root = document.documentElement;
    const hallmarkNames=['hallmark-bg','hallmark-surface','hallmark-text','hallmark-border','text-muted'];
    const stellarNames=['stellar-bg','stellar-surface','stellar-text','stellar-border','stellar-muted'];
    const stellar=/^stellar(?:-dark)?$/.test(data.preset);
    const names=stellar?stellarNames:hallmarkNames;
    const allNames=[...new Set([...hallmarkNames,...stellarNames])];
    if (typeof data.preset !== 'string' || !(/^(?:hallmark-[a-z0-9-]+|stellar(?:-dark)?)$/.test(data.preset))) {
      delete root.dataset.material;
      allNames.concat(['hallmark-font','hallmark-radius','stellar-font','stellar-radius']).forEach(name=>root.style.removeProperty('--'+name));
      return;
    }
    if (!data.tokens || !names.every(name=>/^#[0-9a-f]{6}$/i.test(data.tokens[name]))) return;
    // Clear the previous protocol family, so switching materials cannot leave
    // stale inline values even if a future preset uses different token names.
    allNames.forEach(name=>root.style.removeProperty('--'+name));
    names.forEach(name=>root.style.setProperty('--'+name,data.tokens[name]));
    for(const name of ['hallmark-font','hallmark-radius','stellar-font','stellar-radius'])root.style.removeProperty('--'+name);
    const fontName=stellar?'--stellar-font':'--hallmark-font';
    const radiusName=stellar?'--stellar-radius':'--hallmark-radius';
    if(typeof data.font==='string' && data.font.length<=240 && /^[a-z0-9 "',_-]+$/i.test(data.font))root.style.setProperty(fontName,data.font);
    if(Number.isFinite(data.radius)&&data.radius>=0&&data.radius<=48)root.style.setProperty(radiusName,data.radius+'px');
    root.dataset.material=data.preset;
  };
  addEventListener('message',event=>{
    if(event.source!==parent||!event.data||typeof event.data!=='object')return;
    const d=event.data;
    if(d.type==='sterling.media.material')material(d);
    if(['sterling.radio.hydrate','sterling.tv.hydrate'].includes(d.type))apply(d.appearance);
    if(['sterling.radio.command','sterling.tv.command'].includes(d.type)&&d.action==='appearance')apply(d.value);
  });
})();
