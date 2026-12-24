(() => {
  const {catalog,sorts,notes}=previewData;
  const path=location.pathname, query=new URLSearchParams(location.search);
  const $=(s,base=document)=>base.querySelector(s);
  const all=(s,base=document)=>Array.from(base.querySelectorAll(s));
  const read=(key, fallback=null)=>JSON.parse(localStorage.getItem(key))??fallback;
  const save=(key,value)=>localStorage.setItem(key,JSON.stringify(value));
  const node=(tag,text,cls='')=>{const el=document.createElement(tag);el.textContent=text;el.className=cls;return el};
  const baseTheme=read('theme','light');
  document.documentElement.dataset.appearance=baseTheme;
  const css=node('style',`
    .demo-link,.demo-directory a {display:flex;align-items:center;min-height:46px;font-weight:700}
    .opening .demo-link {display:inline-flex;margin-top:10px}
    .demo-directory {display:grid;gap:var(--lg);grid-template-columns:repeat(auto-fit,minmax(min(100%,20rem),1fr));margin-block:var(--space)}
    .demo-directory h2 {margin-bottom:var(--sm)}
    .demo-directory a {border-top:1px solid var(--line);text-decoration:none;justify-content:space-between}
    .demo-directory a:after {content:"→"}
    .demo-message {position:fixed;bottom:calc(78px + env(safe-area-inset-bottom));left:50%;transform:translateX(-50%);z-index:90;background:var(--ink);color:var(--canvas);padding:12px 18px;border-radius:10px;max-width:94%;width:max-content;pointer-events:none}
    .demo-entry {display:block;border-top:1px solid var(--line);padding-block:16px;overflow-wrap:anywhere}
    .demo-entry p {white-space:pre-wrap}
    .demo-entry small {color:var(--quiet)}
    .demo-entry a {min-height:44px;display:inline-flex;align-items:center}
    .demo-directory + button {margin-bottom:2rem}
  `);
  document.head.append(css);
  function toast(text) {
    $('.demo-message')?.remove();
    const el=node('div',text,'demo-message');el.role='status';document.body.append(el);
    setTimeout(()=>el.remove(),2600);
  }
  function go(url,msg) {
    if(msg) sessionStorage.setItem('notice',msg);
    location.assign(url);
  }
  function entry(item) {
    const el=node('article','','demo-entry');
    el.append(node('small','You · Demo'),node('h3',item.title||item.name||''),node('p',item.body||item.description||item.summary||''));
    if(item.rating||item.usefulness)el.append(node('strong',(item.rating||item.usefulness)+'/5'));
    return el;
  }
  function add(key,item) {
    save(key,[item,...read(key,[])].slice(0,30));
  }
  const activity={
    like:['Support','Supported'],save:['Save','Saved'],follow:['Follow product','Following product'],
    test:['I tried this product','I reported trying this product'],interest:['Express interest','Interested']
  };
  function updateAction(form) {
    const button=$('button',form), key=new URL(form.action).pathname;
    if(!button)return;
    const kind=key.split('/').at(-2);
    if(!form.dataset.original)form.dataset.original=button.textContent.trim();
    let original=form.dataset.original;
    const initial=button.getAttribute('aria-pressed')==='true'||original.startsWith('Unfollow');
    const on=read(key,initial);
    button.setAttribute('aria-pressed',String(on));
    if(key.includes('/activity/'))button.textContent=activity[kind][Number(on)];
    else if(key.includes('/react/'))button.textContent=original.replace(/\((\d+)\)/,(_,n)=>'('+(Number(n)+Number(on))+')');
    else if(kind==='vote')button.textContent=on?'Remove vote':original;
    else if(kind==='follow')button.textContent=on?'Unfollow creator':'Follow creator';
    else if(kind==='block')button.textContent=on?'Unblock user':'Block user';
  }
  function theme(mode) {
    document.documentElement.dataset.appearance=mode;
    $('.theme-toggle').setAttribute('aria-pressed',String(mode==='dark'));
    $('.theme-form input[name=appearance]').value=mode==='dark'?'light':'dark';
    const radio=$('input[type=radio][name=appearance][value='+mode+']');
    if(radio)radio.checked=true;
  }
  function filterProducts(){
    const q=(query.get('q')||'').trim().toLowerCase();
    const sort=query.get('sort')||'latest';
    const group=query.get('collection');
    if(!q&&!query.has('stage')&&!query.has('category')&&sort==='latest')return;
    const results=$('.product-results');
    $('.product-board')?.remove();
    $('.collection-nav')?.remove();
    for(const [key,value] of query){
      const field=$('.discovery-filters [name="'+key+'"]');
      if(field)field.value=value;
    }
    $('.header-search input').value=q;
    const clear=node('a','Clear filters','button tertiary');
    clear.href='/products/';$('.discovery-filters .actions').append(clear);
    all('.product-row,.empty',results).forEach(el=>el.remove());
    let count=0;
    for(const url of sorts[sort]||sorts.latest) {
      const item=catalog[url];
      if((group&&!item.groups.includes(group))||(query.get('category')&&query.get('category')!==item.category)||
        (query.get('stage')&&query.get('stage')!==item.stage)||!item.search.includes(q))continue;
      results.insertAdjacentHTML('beforeend',item.row);count++;
    }
    $('.actions .meta',results).textContent=count+' found';
    if(!count)results.append(node('p','No matches. Try a different search.','empty'));
  }
  function library(){
    const tab=query.get('tab'), root=$('.shelf');
    if(tab==='creators'){
      all('article',root).forEach(e=>e.remove());
      const links=['maya','nila'].filter(name=>read('/people/'+name+'/follow/',name==='maya'));
      for(const name of links) {
        const link=node('a',name==='maya'?'Maya':'Nila','demo-link');link.href='/people/'+name+'/';root.append(link);
      }
      $('.page-heading p',root).textContent=links.length+' followed';
      return;
    }
    const type=tab==='following'?'follow':'save';
    all('.product-row',root).forEach(row=>row.remove());
    const list=Object.keys(catalog).filter(url=>read(url+'activity/'+type+'/',url===(type==='save'?'/products/p/patch/':'/products/p/pause/')));
    $('.page-heading p',root).textContent=list.length+(type==='save'?' saved':' followed');
    list.forEach(url=>root.insertAdjacentHTML('beforeend',catalog[url].row));
  }
  function markRead(key){
    save(key,true);
    const remaining=Object.keys(notes).filter(k=>!read(k)).length;
    if(!remaining)all('.unread-dot').forEach(el=>el.remove());
    const count=$('.activity-log .page-heading p');
    if(count)count.textContent=remaining+' unread';
    if(!remaining)$('form[action="/notifications/read-all/"]')?.remove();
    all('.unread-note').forEach(el=>{
      if(!read(new URL($('form',el).action).pathname))return;
      el.classList.remove('unread-note');$('p span',el)?.remove();
      if(query.has('show'))el.remove();
    });
  }
  window.addEventListener('DOMContentLoaded',()=>{
    theme(baseTheme);
    const notice=sessionStorage.getItem('notice');
    if(notice){toast(notice);sessionStorage.removeItem('notice')}
    $('#reset-demo')?.addEventListener('click',()=>{localStorage.clear();go('/','Demo reset')});
    for(const form of document.forms)if(/\/(activity|react|vote|follow|block)\//.test(form.action))updateAction(form);
    markRead('opened');
    if(path==='/library/')library();
    if(path==='/products/')filterProducts();
    if(path==='/problems/'){
      const q=query.get('q')||'';
      $('#problem-search').value=q;
      $('#problem-sort').value=query.get('sort')||'latest';
      const list=$('[aria-label="Problem listings"]');
      for(const item of read('problems',[]).reverse())list.prepend(entry(item));
      for(const row of all('article',list))if(!row.textContent.toLowerCase().includes(q.toLowerCase()))row.remove();
      if(!$('article',list))list.append(node('p','No matching problems.','empty'));
    }
    if(path==='/products/'||path==='/creator/'||path==='/products/manage/'){
      const list=$('.product-results,.personal-feed section,.site-main .tabs');
      for(const item of read('products',[])){
        if(path==='/products/'&&item.draft)continue;
        if(path==='/products/manage/'&&query.has('state')&&query.get('state')!==(item.draft?'draft':'published'))continue;
        const el=entry(item);
        if(item.draft)$('small',el).textContent='Draft · Demo';
        if(list.matches('.tabs'))list.after(el);else list.firstElementChild.after(el);
      }
    }
    if(path.endsWith('/feedback/')&&query.has('step')){
      const context=read(path);
      if(context){
        const aside=$('.feedback-note');all('p',aside).forEach(p=>p.remove());
        aside.append(node('p',context.tried==='yes'?'You tried this product.':'You haven’t tried it yet.'),node('p',context.test_context||''));
      }
    }
    const tab=query.get('tab')||'feedback';
    if($('#community')) {
      const entries=read(path+tab,[]);
      if(entries.length)$('#community .empty')?.remove();
      for(const item of entries.reverse())$('#community .tabs').after(entry(item));
    }
    const thread=$('.message-log,.discussion-page,.need-layout');
    if(thread)for(const item of read('thread'+path,[]).reverse())thread.append(entry(item));
    if(path==='/settings/'||path==='/people/arun/'){
      const info=read('profile');
      if(info&&path==='/settings/')for(const key of ['display_name','username','bio'])$('#id_'+key).value=info[key];
      if(info&&path==='/people/arun/'){
        $('.identity h1').textContent=info.display_name||info.username;
        $('.identity p').textContent='@'+info.username;
        $('.prose').textContent=info.bio;
      }
    }
    if(read('interests'))all('input[name=interests]').forEach(input=>input.checked=read('interests').includes(input.value));
    if($('.product-editor')&&read('draft'+path)){
      for(const el of $('.product-editor').elements)if(el.name&&el.type!=='file'&&el.type!=='submit'&&el.type!=='hidden'){
        const val=read('draft'+path)[el.name];
        if(el.type==='checkbox')el.checked=!!val;else if(val!==undefined)el.value=val;
      }
    }
  });
  window.addEventListener('submit',ev=>{
    const form=ev.target;
    if(form.method==='dialog')return;
    ev.preventDefault();ev.stopImmediatePropagation();
    const action=new URL(form.action).pathname;
    const fd=new FormData(form), data=Object.fromEntries([...fd].filter(([k,v])=>typeof v==='string'));
    if(form.method==='get')return go(action+'?'+new URLSearchParams(fd));
    if(action==='/theme/'){save('theme',data.appearance);theme(data.appearance);return}
    if(action==='/mode/creator/')return go('/creator/');
    if(/\/(activity|react|vote|follow|block)\//.test(action)){
      const on=$('button',form).getAttribute('aria-pressed')!=='true';
      save(action,on);updateAction(form);return toast(on?'Added in demo':'Removed in demo');
    }
    if(action in notes){markRead(action);return go(notes[action])}
    if(action==='/notifications/read-all/'){Object.keys(notes).forEach(markRead);return toast('All caught up')}
    if(path==='/settings/appearance/'){save('theme',data.appearance);theme(data.appearance);return toast('Theme saved')}
    if(path==='/welcome/'||path==='/settings/'){
      save('interests',fd.getAll('interests'));
      if(path==='/settings/')save('profile',data);
      return go(path==='/welcome/'?'/dashboard/':'/people/arun/','Saved on this device');
    }
    if(form.matches('.product-editor')){
      const draft=ev.submitter?.value==='save';
      save('draft'+path,data);
      add('products',{...data,draft});form.reset();
      return go('/products/manage/?state='+(draft?'draft':'published'),draft?'Demo draft saved':'Added to demo');
    }
    if(path==='/problems/new/'){add('problems',data);form.reset();return go('/problems/','Added to demo')}
    const flow=path.match(/^\/product\/(\d+)\/(feedback|participate)\/(\w+)?/);
    if(flow){
      const product=Object.keys(catalog).find(url=>catalog[url].pk===Number(flow[1]));
      if(flow[2]==='feedback'&&!query.has('step')){
        save(path,data);form.reset();return go(path+'?step=reflect');
      }
      const tab=flow[3]||'feedback';
      add(product+tab,data);form.reset();return go(product+'?tab='+tab+'#community','Saved in demo');
    }
    if(path.startsWith('/messages/')||form.id==='reply-form'||path.match(/^\/problems\/\d+\/(discuss|propose)/)){
      let target=path.replace(/(discuss|propose)\/.*/,'');
      if(path.startsWith('/messages/contact/'))target='/messages/1/';
      add('thread'+target,data);form.reset();
      if(target!==path)return go(target,'Added in demo');
      const item=entry(data);$('.message-log,.discussion-page,.need-layout').append(item);
      item.scrollIntoView({block:'center'});return toast('Saved on this device');
    }
    if(path.endsWith('/update/')){
      const dest=path.replace(/update\/$/,'');add(dest+'updates',data);return go(dest+'?tab=updates#community','Added to demo');
    }
    form.reset();toast('Preview only · No changes sent');
  },true);
})();
