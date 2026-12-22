// Bounded, keyboard-operable context actions. Opening a menu never mutates the model.
let active = null;
export function closeContextMenu({restoreFocus = false} = {}) {
  const current=active;
  if(!current) return;
  active=null;
  current.menu.remove();
  document.removeEventListener('pointerdown',current.outside,true);
  document.removeEventListener('keydown',current.keydown,true);
  window.removeEventListener('resize',current.resize);
  if(restoreFocus && current.prior?.isConnected) current.prior.focus({preventScroll:true});
}
export function openContextMenu({event, label, items, owner=null}) {
  closeContextMenu();
  if(!items?.length) return null;
  event?.preventDefault();
  event?.stopPropagation();
  const menu=document.createElement('div');
  menu.className='engineering-context-menu'; menu.setAttribute('role','menu'); menu.setAttribute('aria-label',label);
  const title=document.createElement('div'); title.className='engineering-context-title'; title.textContent=label; menu.append(title);
  const buttons=[]; const prior=owner||document.activeElement;
  for(const item of items) {
    const b=document.createElement('button'); b.type='button'; b.setAttribute('role','menuitem'); b.textContent=item.label;
    b.disabled=Boolean(item.disabled); b.tabIndex=-1;
    b.addEventListener('click',()=>{ closeContextMenu(); item.action?.(); });
    menu.append(b); buttons.push(b);
  }
  const permitted=buttons.filter(b=>!b.disabled);
  const focusIndex=i=>permitted[((i%permitted.length)+permitted.length)%permitted.length]?.focus({preventScroll:true});
  const outside=e=>{if(!menu.contains(e.target)) closeContextMenu();};
  const keydown=e=>{
    if(e.key==='Escape'){e.preventDefault();e.stopPropagation();closeContextMenu({restoreFocus:true});return;}
    if(e.key==='Tab'){closeContextMenu();return;}
    if(!permitted.length)return;
    const idx=permitted.indexOf(document.activeElement);
    if(['ArrowDown','ArrowUp','Home','End'].includes(e.key)){
      e.preventDefault();e.stopPropagation();focusIndex(e.key==='Home'?0:e.key==='End'?permitted.length-1:idx+(e.key==='ArrowDown'?1:-1));
    }
  };
  const resize=()=>closeContextMenu();
  active={menu,prior,outside,keydown,resize};
  document.body.append(menu);
  const fallback=owner?.getBoundingClientRect();
  const x=event?.clientX||fallback?.left||8,y=event?.clientY||fallback?.bottom||8;
  menu.style.left=Math.max(8,Math.min(x,window.innerWidth-menu.offsetWidth-8))+'px';
  menu.style.top=Math.max(8,Math.min(y,window.innerHeight-menu.offsetHeight-8))+'px';
  document.addEventListener('pointerdown',outside,true); document.addEventListener('keydown',keydown,true); window.addEventListener('resize',resize);
  focusIndex(0);
  return menu;
}
