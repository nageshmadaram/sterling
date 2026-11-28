import {test,expect,type Page} from '@playwright/test';

/** No broker, real media requests or external directories: validate rendered
 * queue switching and view transitions inside the real sandboxed media page. */
async function openMedia(page:Page,kind:'tv'|'radio'){
  await page.setViewportSize({width:1440,height:900});
  await page.route('**/*',route=>{
    const host=new URL(route.request().url()).hostname;
    return host==='127.0.0.1'||host==='localhost'?route.continue():route.abort();
  });
  await page.route('**/__media_rail_host__',route=>route.fulfill({
    contentType:'text/html',
    body:`<!doctype html><meta name="viewport" content="width=device-width,initial-scale=1">
    <style>body{margin:0}iframe{border:0;width:100vw;height:100dvh}</style>
    <iframe id="player" src="/${kind}/index.html" sandbox="allow-scripts allow-forms"
      allow="autoplay; fullscreen" allowfullscreen></iframe>
    <script>
      const frame=document.getElementById('player');
      addEventListener('message',event=>{
        if(event.source!==frame.contentWindow)return;
        if(event.data?.type==='sterling.${kind}.ready'){
          frame.contentWindow.postMessage({type:'sterling.${kind}.hydrate',hostHeader:true,
            values:${JSON.stringify(kind==='radio'
              ? {omnicast_v11_config:JSON.stringify({bootBehavior:'quiet',activeCategory:'all',catalogSources:[]})}
              : {streamos_theme_v14:'library'})}},'*');
          frame.contentWindow.postMessage({type:'sterling.${kind}.ack'},'*');
        }
      });
    </script>`
  }));
  await page.goto('/__media_rail_host__');
  const frame=page.frameLocator('#player');
  await expect(frame.locator(kind==='tv'?'#right-rail-chips':'html[data-radio-ready="true"]')).toBeAttached();
  return frame;
}

test('TV recommendation tabs replace rather than overlap panels, and stay in column bounds',async({page})=>{
  const frame=await openMedia(page,'tv');
  const rail=frame.locator('#watch-up-next-rail');
  await expect(rail).toBeVisible();
  const suggested=rail.locator('.sd-queue');
  const legacy=frame.locator('#up-next-container');
  const same=frame.getByRole('tab',{name:'Same Language'});
  await same.click();
  await expect(same).toHaveAttribute('aria-selected','true');
  await expect(legacy).toHaveAttribute('data-mode','same_lang');
  await expect(legacy).toBeVisible();
  await expect(suggested).toBeHidden();

  await frame.getByRole('tab',{name:'Recent History'}).click();
  await expect(legacy).toHaveAttribute('data-mode','recently_played');
  await expect(legacy).toHaveAttribute('aria-labelledby','rchip-recently_played');
  await frame.getByRole('tab',{name:'Live EPG'}).click();
  await expect(legacy).toHaveAttribute('data-mode','epg');
  await expect(legacy.locator('[data-epg-head-rows]')).toHaveCount(1);
  await frame.getByRole('tab',{name:'Indian Queue'}).click();
  await expect(legacy).toHaveAttribute('data-mode','indian');
  const indianFilter=frame.locator('#right-contextual-subbar');
  await expect(indianFilter).toBeVisible();
  await indianFilter.getByRole('button',{name:'Telugu'}).click();
  await expect(indianFilter.getByRole('button',{name:'Telugu'})).toHaveAttribute('aria-pressed','true');

  await frame.getByRole('tab',{name:'Suggested'}).click();
  await expect(legacy).toBeHidden();
  await expect(suggested).toBeVisible();
  const bounds=await frame.locator('#watch-columns').evaluate(node=>{
    const left=node.getBoundingClientRect();
    const right=document.getElementById('watch-up-next-rail')!.getBoundingClientRect();
    const catalog=document.getElementById('catalog-section')!.getBoundingClientRect();
    return {inside:right.right<=left.right+2,
      separated:right.bottom<=catalog.top+2,
      width:right.width};
  });
  expect(bounds.inside).toBe(true);
  expect(bounds.separated).toBe(true);
  expect(bounds.width).toBeGreaterThan(280);
});

test('Radio History and Liked hide Suggested, and Explore can be exited',async({page})=>{
  const frame=await openMedia(page,'radio');
  const tabs=frame.locator('.radio-queue-tabs');
  const suggested=frame.locator('#radio-suggested-panel');
  const regular=frame.locator('#radio-queue-panel');
  await tabs.getByRole('tab',{name:'History'}).click();
  await expect(tabs.getByRole('tab',{name:'History'})).toHaveAttribute('aria-selected','true');
  await expect(suggested).toBeHidden();
  await expect(regular).toBeVisible();
  await tabs.getByRole('tab',{name:'Liked'}).click();
  await expect(suggested).toBeHidden();
  await tabs.getByRole('tab',{name:'Up next'}).click();
  await expect(suggested).toBeVisible();
  await expect(regular).toBeHidden();

  await frame.locator('#sp-chip-discover').click();
  const explore=frame.locator('#radio-explore');
  await expect(explore.locator('[data-explore-start]')).toHaveCount(0);
  await expect(explore.getByRole('button',{name:'Search map',exact:true})).toBeVisible();
  await expect(explore.locator('[data-explore-feedback]')).toContainText('Explore');
  await expect(explore.locator('[data-discovery-search]')).toBeHidden();
  await explore.getByRole('button',{name:'Search map',exact:true}).click();
  await expect(frame.locator('#radio-explore [data-discovery-search]')).toBeVisible();
  await frame.locator('#sp-chip-te').click();
  await expect(frame.locator('#radio-explore')).toBeHidden();
  await expect(frame.locator('#radio-watch-scene')).toBeVisible();
});

test('TV Explore presents a discoverable search and restores player navigation',async({page})=>{
  const frame=await openMedia(page,'tv');
  await frame.locator('.sd-discovery-nav [data-discovery-open]').click();
  const explore=frame.locator('#tv-explore');
  await expect(explore).toBeVisible();
  await expect(explore.locator('[data-explore-start]')).toHaveCount(0);
  await expect(explore.getByRole('button',{name:'Search map',exact:true})).toBeVisible();
  await expect(explore.locator('[data-explore-feedback]')).toContainText('Explore');
  await expect(explore.locator('[data-discovery-search]')).toBeHidden();
  await explore.getByRole('button',{name:'Search map',exact:true}).click();
  await expect(explore.locator('[data-discovery-search]')).toBeVisible();
  await frame.locator('.sd-discovery-nav [data-discovery-route=home]').click();
  await expect(explore).toBeHidden();
  await expect(frame.locator('#player-stage')).toBeVisible();
});
