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
    const names = ['hallmark-bg','hallmark-surface','hallmark-text','hallmark-border','text-muted'];
    if (typeof data.preset !== 'string' || !/^(?:hallmark-[a-z0-9-]+|stellar(?:-dark)?)$/.test(data.preset)) {
      delete root.dataset.material;
      names.concat(['hallmark-font','hallmark-radius']).forEach(name=>root.style.removeProperty('--'+name));
      return;
    }
    if (!data.tokens || !names.every(name=>/^#[0-9a-f]{6}$/i.test(data.tokens[name]))) return;
    names.forEach(name=>root.style.setProperty('--'+name,data.tokens[name]));
    root.style.removeProperty('--hallmark-font');root.style.removeProperty('--hallmark-radius');
    if(typeof data.font==='string' && data.font.length<=240 && /^[a-z0-9 "',_-]+$/i.test(data.font))root.style.setProperty('--hallmark-font',data.font);
    if(Number.isFinite(data.radius)&&data.radius>=0&&data.radius<=48)root.style.setProperty('--hallmark-radius',data.radius+'px');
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
