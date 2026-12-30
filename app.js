let brandPrefs={};function inBrand(id){return !$("workspace").value||brandPrefs[id]?.brand===$("workspace").value}
const $ = (id) => document.getElementById(id);
const esc = (v) =>
  String(v ?? "").replace(/[&<>"']/g, (c) => "&#" + c.charCodeAt(0) + ";");
const local = (d) =>
  new Date(+d - d.getTimezoneOffset() * 60000).toISOString().slice(0, 16);
const fmt = (t) =>
  new Date(t * 1000).toLocaleString([], {
    month: "short",
    day: "numeric",
    year: "numeric",
    hour: "numeric",
    minute: "2-digit",
  });
const platforms = {
  instagram: "Instagram",
  facebook: "Facebook",
  linkedin: "LinkedIn",
  twitter: "X",
  tiktok: "TikTok",
  youtube: "YouTube",
  threads: "Threads",
};
const icon = (p) =>
  '<span class="icon ' +
  p +
  '">' +
  {
    instagram: '<svg viewBox="0 0 24 24" fill="none" stroke="white" stroke-width="2"><rect x="3" y="3" width="18" height="18" rx="5"/><circle cx="12" cy="12" r="4"/><circle cx="17" cy="7" r=".4"/></svg>',
    facebook: "f",
    linkedin: "in",
    twitter: "𝕏",
    tiktok: "♪",
    youtube: "▶",
    threads: "@",
  }[p] +
  "</span>";
let accounts = [],
  files = [],
  selected = new Map(),
  base = {},
  tab = "",
  peek = "",
  page = "compose",
  batch = crypto.randomUUID(),
  busy = 0,
  posting = false,
  rows = [];
const paths={pen:"M13 5H5a2 2 0 0 0-2 2v12a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-8M16 4l4 4M9 15l1-4L19 2l4 4-9 9-5 1z",calendar:"M5 5h14q2 0 2 2v12q0 2-2 2H5q-2 0-2-2V7q0-2 2-2M7 3v4m10-4v4M3 10h18M7 14h1m4 0h1m4 0h1M7 17h1m4 0h1",file:"M5 3h9l5 5v13H5zM14 3v6h5M9 13h6m-6 4h4",users:"M16 21v-2a5 5 0 0 0-5-5H7a5 5 0 0 0-5 5v2M9 3a4 4 0 1 0 .01 8A4 4 0 0 0 9 3M16 4a4 4 0 0 1 0 7m1 4q5 0 5 6",clock:"M12 2a10 10 0 1 0 .01 20A10 10 0 0 0 12 2M12 6v6l4 2",smile:"M12 2a10 10 0 1 0 .01 20A10 10 0 0 0 12 2M8 14q4 5 8 0M9 9h.1M15 9h.1",plus:"M5 12h14M12 5v14",refresh:"M21 4v6h-6M3 20v-6h6M4 9a9 9 0 0 1 17 1M3 14a9 9 0 0 0 17 1",more:"M5 12h1m5 0h1m5 0h1"}
const svg=k=>'<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-linecap="round" stroke-linejoin="round" stroke-width="1.8" aria-hidden="true"><path d="'+paths[k]+'"/></svg>'
document.querySelectorAll('[data-icon]').forEach(i=>i.innerHTML=svg(i.dataset.icon))
const scene=`<div class="landscape"><svg viewBox="0 0 400 206" preserveAspectRatio="xMidYMid slice" aria-hidden="true">
<defs><linearGradient id="sky" x2="0" y2="1"><stop stop-color="#ffb89c"/><stop offset=".62" stop-color="#ffdfb7"/><stop offset="1" stop-color="#ffd4aa"/></linearGradient><linearGradient id="lake" x2=".2" y2="1"><stop stop-color="#ffcaad"/><stop offset="1" stop-color="#d58a91"/></linearGradient></defs>
<path fill="url(#sky)" d="M0 0h400v206H0z"/><circle fill="#fff2ce" cx="248" cy="80" r="41"/>
<path fill="#fff1d7" opacity=".65" d="M0 47h38q8-16 22-9 24-29 43-1 13-3 24 9l44 3H0M300 31h23q8-12 19-7 18-19 32-1 12-2 22 7h4v3H300"/>
<path fill="#ee9a81" d="M0 83 74 56l40 22 52-13 74 49 79-44 24 4 57-25v99H0"/>
<path fill="#cc7780" d="M0 56q60 17 113 39l39-9 67 30 45-8 36-22 44-5 56-21v83H0"/>
<path fill="#a9657b" d="M0 81q70 2 126 31l53 14 58-1 65-18 98-29v65H0"/>
<path fill="url(#lake)" d="M0 125h400v81H0z"/><path stroke="#fff1c7" stroke-width="2" stroke-linecap="round" d="M207 129h75m-64 5h51m-29 6h42m-72 8h55m-25 8h42m-69 9h46m-20 8h39"/>
<path fill="#754b69" d="M0 97q51 9 117 30l64 7-100 10L0 148M400 90l-44 18-21 16-52 16 117 2"/>
<path fill="#483959" d="M0 119q81 33 129 29l61 14-105 12-85 31M400 132q-18 0-51 15l-39 10 21 5-73 13 142 27"/>
<g fill="#302d48"><path d="M0 154q73 2 128 33t110 19H0M400 144q-62 23-101 50l-88 12h189"/>
<path id="pine" d="M24 170V87l-12 31 7-2-12 20 8-2-14 22 20-5v19zM24 170V87l12 31-7-2 12 20-8-2 14 22-20-5v19z"/><use href="#pine" transform="translate(39 61) scale(.65)"/><use href="#pine" transform="translate(74 100) scale(.48)"/><use href="#pine" transform="translate(362 29) scale(.85)"/><use href="#pine" transform="translate(339 82) scale(.58)"/></g>
<path stroke="#694358" stroke-width="1.6" fill="none" d="M138 48q5 0 8 4 4-6 10-6m6-12q4 1 6 4 3-4 8-4m-58 1q4 1 6 4 3-4 8-4"/></svg><span>Media placeholder</span></div>`
let drafts=[],editing='',reviewTargets=[]
try{drafts=JSON.parse(localStorage.getItem('postroom.drafts')||'[]')}catch{}
function storeDrafts(next){
 localStorage.setItem('postroom.drafts',JSON.stringify(next));drafts=next;drawDrafts()
}
function empty(k,h,t){return '<div class="empty"><i>'+svg(k)+'</i><h2>'+h+'</h2>'+t+'</div>'}
function drawDrafts(){
 $('draftCount').textContent=drafts.length||''
 $('draftList').innerHTML=drafts.map(d=>'<article class="panel job">'+(d.files.length?fileView(d.files[0]):'')+'<div><b>'+esc(d.names.join(' · ')||'No accounts chosen')+'</b><div class="copy">'+esc(d.base.title||d.base.caption||d.targets.find(([id,x])=>x.caption)?.[1]?.caption||'Untitled draft')+'</div><small>Saved '+fmt(d.saved)+' · '+d.files.length+' attachments</small><div class="line">'+btn('open',d.id,'Edit draft')+btn('discard',d.id,'Remove')+'</div></div></article>').join('')||empty('file','No drafts yet','Choose Save draft in the composer to keep a post for later.')
}
function saveDraft(){
 if(busy||posting)return
 if(!selected.size&&!files.length&&!base.title&&!base.caption&&!base.hashtags)return taskError($('draft'),'Add content or choose an account before saving.')
 const id=editing||crypto.randomUUID()
 const d=structuredClone({id,batch,base,files,date:$('date').value,targets:[...selected].map(([k,v])=>[k,{...v,info:undefined,consent:false}]),names:[...selected.keys()].map(k=>acc(k).label),saved:Date.now()/1000})
 storeDrafts([d,...drafts.filter(x=>x.id!==id)]);editing=id
 taskFeedback($('draft'))('Draft saved in this browser. Open Drafts to edit it later.')
}
function clearEditor(){
 selected.clear();base={};files=[];tab=peek=editing='';batch=crypto.randomUUID();$('date').value=local(new Date(Date.now()+3600000));$('emojis').hidden=true;render()
}
async function openDraft(id){
 if(busy||posting)return
 const d=structuredClone(drafts.find(x=>x.id===id))
 if((selected.size||base.title||base.caption||base.hashtags||files.length)&&!confirm('Replace the current editor with this saved draft? Unsaved edits will be lost.'))return
 const next=new Map()
 for(const [k,v] of d.targets){
 const a=acc(k);if(!a||a.problem)continue
 if(a.platform==='tiktok'&&a.via==='direct')v.info=await api('/creator/'+encodeURIComponent(k))
 next.set(k,v)
 }
 selected=next;editing=id;base=d.base;batch=d.batch;files=d.files;tab=peek='';$('date').value=d.date;render();go('compose')
 if(next.size!==d.targets.length)taskError($('channels'),'Some accounts are unavailable. Review your destinations before posting.')
}
function message(t){return [t.caption.trim(),t.hashtags.split(/[\s,]+/).map(x=>x.replace(/^#+/,'')).filter(Boolean).map(x=>'#'+x).join(' ')].filter(Boolean).join('\n\n')}
function issue(t,source=files){
 const a=acc(t.account),p=a.platform,items=source.filter(f=>t.files.includes(f.id)),kind=items[0]?.kind
 if(t.when!=='now'&&(!Number.isFinite(t.when)||t.when<=Date.now()/1000))return 'Choose a future time'
 if(!kind&&(!message(t)||['instagram','youtube','tiktok'].includes(p)))return 'Add '+(p==='instagram'?'a photo or video':['youtube','tiktok'].includes(p)?'an MP4':'content')
 if(items.some(f=>f.kind!==kind)||kind!=='image'&&items.length>1)return 'Choose one file type'
 if(kind==='document'&&p!=='linkedin')return 'Remove PDF for this account'
 if((p==='youtube'||p==='tiktok')&&kind!=='video')return 'Select one video'
 if(kind==='image'&&items.length>(p==='twitter'?4:p==='facebook'&&a.via==='composio'?1:10))return 'Too many photos'
 if((p==='youtube'||kind==='document')&&!t.title.trim())return 'Add a title'
 if(['youtube','tiktok'].includes(p)&&!t.privacy)return 'Choose visibility'
 if(p==='tiktok'&&!t.consent)return 'Review and consent'
 if([...message(t)].length>a.limit)return 'Shorten your caption'
 return ''
}
function review(immediate=false){
 const action=immediate ? $('postNow') : $('save')
 taskFeedback(action)
 if(!selected.size)return taskError(action,'Choose at least one account.')
 reviewTargets=[...selected.keys()].map(id=>{
   const target=payload(id)
   if(immediate)target.when='now'
   return target
 })
 $('reviewTitle').textContent=immediate?'Review before posting now':'Review schedule'
 $('reviewTiming').textContent=immediate
   ?'Confirming starts uploads to all accounts shown above. Scheduled and custom times are ignored.'
   :'Times are local. Posts more than 15 minutes late are held for review.'
 const blocked=reviewTargets.some(t=>issue(t))
 $('reviewList').innerHTML=reviewTargets.map(t=>{
 const a=acc(t.account),problem=issue(t)
 return '<article><div class="line">'+icon(a.platform)+'<b>'+esc(a.label+' · '+a.name)+'</b><small>'+esc(a.via)+'</small></div><div class="copy">'+esc([t.title,message(t),t.first_comment?"First comment · "+t.first_comment:"",t.reuse?"Intentional reuse":""].filter(Boolean).join('\n'))+'</div><div>'+esc(files.filter(f=>t.files.includes(f.id)).map(f=>f.name).join(' · '))+'</div><small>'+(immediate?'Now':fmt(t.when))+' '+esc(t.privacy)+'</small>'+ (problem?btn('fix',t.account,problem+' →','bad'):'')+'</article>'
 }).join('')
 $('confirmPost').textContent=blocked?'Resolve issues first':immediate?'Post now · '+selected.size+' account'+(selected.size===1?'':'s'):'Schedule '+selected.size+' post'+(selected.size===1?'':'s')
 $('confirmPost').disabled=blocked;warn('','warning');$('review').showModal()
}
function jump(k){$('review').close();tab=peek=k;render();$('fields').scrollIntoView({block:'center'})}
function controls(){
 $('heading').textContent=editing?'Edit draft':'Create post'
 $('mediaCount').textContent=files.length?files.length+' attached':'Shared across accounts'
 $('all').textContent=selected.size&&selected.size===accounts.filter(a=>inBrand(a.id)&&!a.problem).length?'Clear selection':'Select all'
 for(let el of document.querySelectorAll('[data-select]'))el.setAttribute('aria-pressed',selected.has(el.dataset.select))
}


const acc = (id) => accounts.find((a) => a.id === id);
const btn = (act, id, text, cls = "") =>
  '<button class="' +
  cls +
  '" data-' +
  act +
  '="' +
  esc(id) +
  '">' +
  text +
  "</button>";
// Each action owns its live region. A late response cannot replace a newer
// request's feedback or follow the user to another panel.
const taskMessages = new WeakMap();
function taskFeedback(control) {
  const row = control.closest(".line,.row,.imports,.chips,.intake,label") || control;
  const anchor = row.parentElement?.matches(".row") ? row.parentElement : row;
  taskMessages.get(control)?.remove();
  const node = document.createElement("div");
  node.className = "taskMessage";
  taskMessages.set(control, node);
  const owner = control.closest("section,dialog");
  return (message, kind = "success", download = null) => {
    if (taskMessages.get(control) !== node || !anchor.isConnected) return;
    if (!message) return node.remove();
    if (owner?.hidden) return;
    if (!node.isConnected) anchor.after(node);
    node.dataset.kind = kind;
    node.setAttribute("role", kind === "error" ? "alert" : "status");
    node.textContent = message;
    if (download) node.append(download.cloneNode(true));
  };
}
function taskError(control, message) {
  taskFeedback(control)(message, "error");
}
function warn(msg, id) {
  $(id).hidden = !msg;
  $(id).textContent = msg;
}
async function api(path, options = {}) {
  const r = await fetch(path, { headers: { "X-Manager": "1" }, ...options });
  if (!r.ok) {
    let data = await r.json().catch(() => ({}));
    throw Error(
      typeof data.detail === "string"
        ? data.detail
        : "Check your input or local server (" + r.status + ").",
    );
  }
  return r.json();
}
function go(p) {
  page = p;
  for (let id of ["studio","compose", "queue", "connections","drafts","preferences"]) $(id).hidden = id !== p;
  document
    .querySelectorAll("nav button")
    .forEach((x) => x.classList.toggle("on", x.dataset.page === p));
  $("heading").textContent = {
    studio:"Studio",compose: editing?"Edit draft":"Create post",drafts:"Drafts",
    queue: "Schedule",
    connections: "Accounts",preferences:"Settings",
  }[p];
  document.querySelectorAll(".taskMessage").forEach(node=>node.remove());
  $("actions").hidden=p!=="compose"
 if(p==="preferences"){loadSettings();loadArt()}else{$("aiKey").value="";$("artKey").value=""}
 if(p==="compose")controls()
 if(p==="studio")openStudio()
 if(p==="drafts")drawDrafts()
 if (p === "queue") refresh(true);
  window.scrollTo(0, 0);
}
async function load() {
  let r = await api("/accounts");
  accounts = r.accounts;
  window.loadBrands?.();
  if(page==="studio")openStudio()
  for (let id of selected.keys())
    if (!acc(id) || acc(id).problem) selected.delete(id);
  directConfig=await api('/settings')
  directView()
  $('cpState').textContent=r.composio?'Key saved':'Needs key'
  $('zState').textContent=r.zernio?'Key saved':'Needs key'
  $('cpDetails').open=!r.composio
  $('zState').classList.toggle('off',!r.zernio)
  $('cpState').classList.toggle('off',!r.composio)
  $('sideAccounts').innerHTML=accounts.filter(a=>inBrand(a.id)&&!a.problem).map(a=>'<div class="account">'+icon(a.platform)+'<b>'+esc(a.name)+'</b></div>').join('')
  $('accounts').innerHTML=Object.entries(platforms).map(([p,label])=>{
   const list=accounts.filter(a=>a.platform===p)
   return (list.length?list:[null]).map(a=>'<div class="account">'+icon(p)+'<div><b>'+label+'</b><small>'+ (a?esc(a.name+' · '+a.via):'Not connected')+'</small></div>'+(a&&!a.problem?'<span class="status">Connected</span>':btn('connect',p,'Connect'))+'</div>').join('')
  }).join('')
  render();
}
function fileView(f) {
  const url = "/media/" + encodeURIComponent(f.id);
  return f.kind === "image"
    ? '<img alt="' + esc(f.name) + '" src="' + url + '">'
    : f.kind === "video"
      ? '<video controls preload="metadata" src="' + url + '"></video>'
      : '<div><a href="' + url + '">PDF · ' + esc(f.name) + "</a></div>";
}
function payload(id) {
  const d = selected.get(id) || {};
  const variant=id&&!d.skip?.length?base.platformCopy?.[acc(id)?.platform]:null
  const caption=variant?.caption??base.caption??""
  const title=variant?.title??base.title??""
  return {
    cover:d.cover||"",frame:d.frame??null,account: id, destination:acc(id)?.destination||"", first_comment:d.first_comment||"",reuse:!!d.reuse,
    caption: d.caption ?? (variant?.title && !hasTitle(id) ? [variant.title,caption].filter(Boolean).join('\n\n') : caption),
    hashtags: d.hashtags ?? (id && !d.skip?.length ? base.platformTags?.[acc(id)?.platform] : undefined) ?? base.hashtags ?? "",
    title: hasTitle(id) ? (d.title ?? title) : "",
    privacy: d.privacy || "",
    when: Date.parse(d.date || $("date").value) / 1000,
    files: files.filter((f) => !d.skip?.includes(f.id)).map((f) => f.id),
    ...Object.fromEntries(
      ["consent", "comment", "duet", "stitch"].map((k) => [k, !!d[k]]),
    ),
  };
}
function preview() {
  const id = peek || "",
    a = acc(id),
    d = payload(id);
  const text=message(d);
  const media = files.filter((f) => d.files.includes(f.id));
  const key = JSON.stringify([id,d.files,!!text,a?.name]);
  if ($("preview").dataset.key !== key) {
    $("preview").dataset.key = key;
    $("preview").innerHTML='<div class="profile">'+(a?icon(a.platform):'<span class="icon" style="background:#f0eff4;color:#858697"><i>'+svg('users')+'</i></span>')+'<div><b>'+esc(a?.name||'Your account')+'</b><small>'+esc(a?.label||'Select a channel')+'</small></div><i>'+svg('more')+'</i></div>'+(media.length?media.map(fileView).join(''):!text?scene:'')+'<div class="copy" id="copy"></div>'
  }
  $('copy').textContent=[d.title,text].filter(Boolean).join('\n')||'Your caption will appear here.'
  $('copy').classList.toggle('placeholder',!text&&!d.title)
  $('summary').innerHTML=[...selected.keys()].map(k=>{
    const t=payload(k),problem=issue(t)
    return btn('fix',k,esc(acc(k).label)+'<small class="'+(problem?'bad':'')+'">'+esc(problem||fmt(t.when))+' ›</small>')
  }).join('')
  $('postNow').disabled=posting||!!busy
  $('save').disabled=posting||!!busy
  $('draft').disabled=posting||!!busy
  $('example').hidden=!!a
  if($('length')){
    const max=tab?acc(tab).limit:Math.min(5000,...[...selected.keys()].map(k=>acc(k).limit))
    const length=[...message(payload(tab))].length
    $('length').textContent=length+' / '+max
    $('length').classList.toggle('bad',length>max)
  }

}
function render() {
  window.drawCoverTargets?.();
  $("splitFiles").hidden=files.length<2;
  if (!selected.has(tab)) tab = "";
  if (!selected.has(peek)) peek = selected.keys().next().value || "";
  $("channels").innerHTML =
    accounts
      .filter((a) => !a.problem && inBrand(a.id))
      .map((a) =>
        btn(
          "select",
          a.id,
          icon(a.platform)+'<div><b>'+esc(a.label)+'</b><small>'+esc(a.name)+(accounts.some(x=>x.id!==a.id&&x.name===a.name&&x.platform===a.platform)?' · '+esc(a.via):'')+'</small></div>',
          "chip " + (selected.has(a.id) ? "chosen" : ""),
        ),
      )
      .join("") || "Connect an account to begin.";
  $("media").innerHTML = files
    .map(
      (f, i) =>
        '<div class="tile">' +
        fileView(f) +
        "<small>" +
        esc(f.name) +
        "</small>" +
        (i ? btn("left", i, "←") : "") +
        btn("remove", i, "×") +
        "</div>",
    )
    .join("");
  $("tabs").innerHTML = !selected.size?"":
    btn("tab", "", "Shared", !tab ? "on" : "") +
    [...selected.keys()]
      .map((k) =>
        btn(
          "tab",
          k,
          icon(acc(k).platform)+esc(acc(k).label)+([...selected.keys()].filter(id=>acc(id).platform===acc(k).platform).length>1?" · "+esc(acc(k).name)+" · "+esc(acc(k).via):""),
          k === tab ? "on" : "",
        ),
      )
      .join("");
  $("which").innerHTML = [...selected.keys()]
    .map(
      (k) =>
        '<option value="' +
        esc(k) +
        '">' +
        esc(acc(k).label) +
        " · " +
        esc(acc(k).name) +
        "</option>",
    )
    .join("");
  $("which").value = peek;
  $("which").hidden = !selected.size;
  const a = acc(tab),
    p = a?.platform,
    d = selected.get(tab) || base,
    x = payload(tab);
  const check = (k, label, off = false) =>
    '<label><input type="checkbox" data-field="' +
    k +
    '" ' +
    (d[k] ? "checked " : "") +
    (off ? "disabled" : "") +
    "> " +
    label +
    "</label>";
  const pick = (levels) =>
    '<label>Visibility<select data-field="privacy"><option value="">Choose visibility</option>' +
    levels
      .map(
        (v) =>
          "<option " +
          (d.privacy === v ? "selected" : "") +
          ' value="' +
          esc(v) +
          '">' +
          esc(v.replaceAll("_", " ")) +
          "</option>",
      )
      .join("") +
    "</select></label>";
  $("fields").innerHTML =
    (a
      ? '<div class="row"><small>Edits apply only to this account.</small>' +
        btn("reset", tab, "Use shared details") +
        "</div>"
      : selected.size?"<small>Shared across accounts. Choose a tab to customize.</small>":"") +
    (hasTitle(tab)
      ? "<label>Title · " +
        {
          undefined: "optional · for supported destinations",youtube: "required",
          linkedin: "required for PDF",
          facebook: "video only",
         }[p] + 
        '<input data-field="title"  maxlength="100" value="' +
        esc(x.title) +
        '"></label>'
      : "") +
    '<div class="row"><label for="caption">Caption</label><small id="length"></small></div><textarea id="caption" data-field="caption" placeholder="What would you like to share?">' +
    esc(x.caption) +
    '</textarea><label>Hashtags<input data-field="hashtags" value="' +
    esc(x.hashtags) +
    '" placeholder="#gaming  #highlights"></label>' +
    (a && a.via==="composio" && ["instagram","facebook"].includes(p)?'<label>First comment<input maxlength="500" data-field="first_comment" value="'+esc(d.first_comment)+'"></label>':"")+
    (a?check("reuse","Allow intentional reuse after 15 minutes"):"")+
    (a
      ? '<label>Custom time · optional<input type="datetime-local" data-field="date" value="' +
        esc(d.date) +
        '"></label><div class="muted">' +
        {
          instagram: "Photos in order or one MP4 Reel.",
          facebook:
            a.via === "composio"
              ? "Text, one photo or one video per Page post."
              : "Text, photos or video.",
          linkedin:
            "Text, photos, a video or one multi-page PDF for a document carousel." + (a.via==="composio"?" PDF posts require Composio proxy access.":""),
          twitter: "Text, up to four photos or a video.",
          youtube: "One MP4 and a title. Set visibility below.",
          tiktok: "One MP4. Review the video before consenting.",
          threads: "Text, photos or video.",
        }[p] +
        files
          .map(
            (f) =>
              '<label><input type="checkbox" data-file="' +
              esc(f.id) +
              '" ' +
              (x.files.includes(f.id) ? "checked" : "") +
              "> " +
              esc(f.name) +
              "</label>",
          )
          .join("") +
        "</div>"
      : "") +
    (p === "youtube" ? pick(["private", "unlisted", "public"]) : "") +
    (p === "tiktok"
      ? pick(
          d.info?.privacy ||
            (a.via === "zernio"
              ? ["PUBLIC_TO_EVERYONE", "MUTUAL_FOLLOW_FRIENDS", "SELF_ONLY"]
              : []),
        ) +
        ["comment", "duet", "stitch"]
          .map((k) => check(k, "Allow " + k, d.info?.[k + "_off"]))
          .join("") +
        check(
          "consent",
          'I reviewed this video, consent to posting it, and agree to TikTok’s <a target="_blank" rel="noopener" href="https://www.tiktok.com/legal/page/global/music-usage-confirmation/en">Music Usage Confirmation</a>.',
        )
      : "");
  if(page==="compose")controls();preview();
}
async function upload(list) {
  busy++;
  $("uploadLabel").textContent = "Importing…";
  taskFeedback($("drop"));
  preview();
  try {
    for (const f of list) {
      const body = new FormData();
      body.append("file", f);
      files.push(await uploadProgress(body,$("uploadLabel")));
      invalidate();
      render();
    }
  } finally {
    busy--;
    $("uploadLabel").textContent = "Drop files here or browse";
    preview();
  }
}
function invalidate() {
  for (const d of selected.values()) d.consent = false;
  const box = document.querySelector("[data-field=consent]");
  if (box) box.checked = false;
}
$("fields").oninput = (e) => {
  const el = e.target,
    d = selected.get(tab) || base,
    k = el.dataset.field;
  if (k !== "consent") invalidate();
  if(!tab&&['caption','title'].includes(k))clearVariants(k)
  if(k==="hashtags"&&!tab)delete base.platformTags
  if (k) d[k] = el.type === "checkbox" ? el.checked : el.value;
  if (el.dataset.file) {
    d.skip = files
      .filter(
        (f) =>
          !Array.from(document.querySelectorAll("[data-file]:checked")).some(
            (x) => x.dataset.file === f.id,
          ),
      )
      .map((f) => f.id);
    render();return;
  }
  preview();
};
$("which").onchange = (e) => {
  peek = e.target.value;
  preview();
};
$("date").oninput = preview;
$("date").value = local(new Date(Date.now() + 3600000));
$("zone").textContent =
  Intl.DateTimeFormat().resolvedOptions().timeZone.replaceAll("_", " ") +
  " · Local time";
$("timeZone").textContent=Intl.DateTimeFormat().resolvedOptions().timeZone.split("/").pop().replaceAll("_"," ");
$("files").onchange = (e) => {
  upload([...e.target.files]).catch((e) => taskError($("drop"),e.message));
  e.target.value = "";
};
$("drop").ondragover = (e) => {
  e.preventDefault();
  $("drop").classList.add("over");
};
$("drop").ondragleave = () => $("drop").classList.remove("over");
$("drop").ondrop = (e) => {
  e.preventDefault();
  $("drop").classList.remove("over");
  upload([...e.dataTransfer.files]).catch((e) => taskError($("drop"),e.message));
};
async function refresh(force = false) {
  try {
    const next = await api("/jobs");
    window.postroomEvents?.(next);
    taskMessages.get($("calendar"))?.remove();
    $("online").textContent = "● Local workspace";
    $("count").textContent =
      next.filter((j) => j.state === "scheduled").length || "";
    if (
      page === "queue" &&
      (force || JSON.stringify(next) !== JSON.stringify(rows)) &&
      !document.activeElement.closest(".job")
    ) {
      rows = next;
      draw();
    }
  } catch (e) {
    $("online").textContent = "Server offline";
    if (force) taskError($("calendar"),e.message);
  }
}
// Local calendar arithmetic preserves dates across daylight saving changes.
function shiftDay(date, distance) {
  return new Date(date.getFullYear(), date.getMonth(), date.getDate()+distance, 12)
}
function dayKey(date) {
  return local(date).slice(0,10)
}
function weekStart(date) {
  return shiftDay(date, -((date.getDay()+6)%7))
}
let monday = weekStart(new Date()), focusDay = ''
function weekAgenda(matches) {
  const days = Array.from({length:7}, (_,i) => shiftDay(monday,i))
  const groups = new Map(days.map(date => [dayKey(date), []]))
  for (const job of matches) groups.get(dayKey(new Date(job.due*1000)))?.push(job)
  const format = new Intl.DateTimeFormat(undefined,{month:'short',day:'numeric',year:'numeric'})
  $('range').textContent = format.formatRange(monday,days[6])
  const today = dayKey(new Date())
  const focused = document.activeElement.closest('[data-day]')?.dataset.day
  $('days').replaceChildren(...days.map(date => {
    const key = dayKey(date), jobs = groups.get(key)
    const issues = jobs.filter(j=>['missed','failed','check'].includes(j.state)).length
    const button = document.createElement('button')
    button.dataset.day = key
    button.setAttribute('aria-pressed',String(focusDay===key))
    if (today===key) button.setAttribute('aria-current','date')
    const label = date.toLocaleDateString(undefined,{weekday:'short'})
    const summary = jobs.length+' '+(jobs.length===1?'post':'posts')+(issues?' · '+issues+' need attention':'')
    button.setAttribute('aria-label',label+' '+format.format(date)+', '+summary)
    button.title = summary
    button.innerHTML = '<span>'+esc(label)+'</span><strong>'+date.getDate()+'</strong><small>'+jobs.length+'</small>'
    if(key>=today&&!rows.some(j=>inBrand(j.data.account)&&['scheduled','posted','sending','waiting'].includes(j.state)&&dayKey(new Date(j.due*1000))===key)) button.querySelector('small').textContent='Gap'
    if (issues) button.classList.add('hasIssues')
    return button
  }))
  if(focused) $('days').querySelector('[data-day="'+focused+'"]')?.focus({preventScroll:true})
  const agenda = focusDay ? groups.get(focusDay) : [...groups.values()].flat()
  $('weekSummary').textContent = (focusDay ? format.format(new Date(focusDay+'T12:00')) : 'Full week')+
    ' · '+agenda.length+(agenda.length===1?' post':' posts')+' · '+Intl.DateTimeFormat().resolvedOptions().timeZone
  $('wholeWeek').hidden = !focusDay
  return agenda.sort((a,b)=>a.due-b.due)
}
function scheduleView(weekly){
  $('calendar').hidden = !weekly
  $('weekView').setAttribute('aria-pressed',String(weekly))
  $('listView').setAttribute('aria-pressed',String(!weekly))
  draw()
}
$('weekView').onclick = ()=>scheduleView(true)
$('listView').onclick = ()=>scheduleView(false)
function changeWeek(step) {
  monday = step ? shiftDay(monday,step*7) : weekStart(new Date())
  focusDay = ''
  draw()
}
$('earlier').onclick = ()=>changeWeek(-1)
$('later').onclick = ()=>changeWeek(1)
$('thisWeek').onclick = ()=>changeWeek(0)
$('wholeWeek').onclick = ()=>{focusDay='';draw()}
$('days').onclick = e=>{
  const key = e.target.closest('[data-day]')?.dataset.day
  if (!key) return
  focusDay = focusDay===key ? '' : key
  draw()
}

function draw() {
  const group = $("filter").value;
  const matches = rows.filter(j=>inBrand(j.data.account)).filter(j=>[j.label,j.data.title,j.data.text].join(" ").toLowerCase().includes($("search").value.toLowerCase()))
      .filter(
        (j) =>
          group === "all" ||
          {
            active: ["scheduled", "waiting", "sending"],
            issues: ["check", "failed", "missed"],
            past: ["cancelled", "posted"],
          }[group].includes(j.state),
      )
  const weekly = !$('calendar').hidden
  const visible = weekly ? weekAgenda(matches) : matches
  if(weekly&&!visible.length){
    $('jobs').innerHTML = empty('calendar',focusDay?'No posts on this day':'No posts this week',
      group!=='all'||$('search').value?'Try a different filter or search.':'Choose another date or create a post.')
    return
  }
  $("jobs").innerHTML = visible
      .map(
        (j) =>
          '<article class="panel job" draggable="'+(j.state==='scheduled')+'" data-move="'+esc(j.id)+'">' +
          (j.data.files[0] ? fileView(j.data.files[0]) : "") +
          '<div><div class="row"><b>' +
          esc(j.label) + ' <button data-recycle="'+esc(j.id)+'">Reuse</button>' +
          '</b><span class="badge ' +
          j.state +
          '">' +
          j.state +
          "</span></div><small>" +
          fmt(j.due) +
          " · " +
          esc(j.via) +
          " · " +
          j.data.files.length +
          ' files</small><div class="copy">' +
          esc([j.data.title, j.data.text].filter(Boolean).join("\n")) +
          "</div>" +
          esc(j.note) +
          (typeof j.link === "string" && /^https:\/\//i.test(j.link)
            ? '<a rel="noopener" target="_blank" href="' +
              esc(j.link) +
              '">View post ↗</a>'
            : "") +
          (["scheduled", "missed"].includes(j.state)
            ? '<div class="line"><input aria-label="New date" type="datetime-local" id="time' +
              j.id +
              '" value="' +
              local(new Date(j.due * 1000)) +
              '">' +
              btn("move", j.id, "Reschedule") +
              btn("cancel", j.id, "Cancel") +
              "</div>"
            : "") +
          "</div></article>",
      )
      .join("") || empty('calendar',rows.length?'No matches':'Nothing scheduled yet',rows.length?'Try another search or filter.':'Create a post and choose when it should go out.');
}
$("filter").onchange = draw;
document.onclick = async (e) => {
  const el = e.target.closest("button");
  if (!el) return;
  const k = el.dataset;

  try {
    if(k.recycle)return await recyclePost(rows.find(j=>j.id===k.recycle))
    if(k.short)return studioShortcut(k.short)
    if(k.page)return go(k.page)
    if(k.close){$('review').close();return}
    if(k.fix)return jump(k.fix)
    if(el.id==='draft')return saveDraft()
    if(k.open)return await openDraft(k.open)
    if(k.discard){
      if(confirm('Remove this saved draft from this browser?')){storeDrafts(drafts.filter(d=>d.id!==k.discard));if(editing===k.discard)editing=''}
      return
    }
    if(k.new){
      if(busy||posting)return
      if((selected.size||files.length||base.title||base.caption||base.hashtags)&&!confirm('Start a new post? Unsaved edits will be lost.'))return
      clearEditor();go('compose');return
    }
    if(k.connect){
     const sel={instagram:'instagram',facebook:'facebook',linkedin:'composio-linkedin',twitter:'composio-twitter'}[k.connect]
     if(sel){
      const target=document.querySelector('[data-setup="'+sel+'"]')
      target.scrollIntoView({block:'center'});target.focus();target.animate([{background:'#ffcfbb'},{background:'white'}],1400)
     }else if(k.connect==='threads')$('zkey').focus()
     else{$('direct').closest('details').open=true;$('direct').value=k.connect;directView();$('direct').focus()}
     return
    }
    if(k.time){
      const d=new Date()
      if(k.time==='60')d.setTime(Date.now()+3600000)
      else {if(k.time==='morning')d.setDate(d.getDate()+1);d.setHours(k.time==='morning'?9:20,0,0)}
      $('date').value=local(d);preview();return
    }
    if(el.id==='all'){
      if(selected.size&&selected.size===accounts.filter(a=>inBrand(a.id)&&!a.problem).length){selected.clear();tab=peek=''}
      else for(const a of accounts.filter(a=>inBrand(a.id)&&!a.problem&&!selected.has(a.id))){
       const info=a.platform==='tiktok'&&a.via==='direct'?await api('/creator/'+encodeURIComponent(a.id)):undefined
       selected.set(a.id,{info})
      }
      render();return
    }
    if(el.id==='emoji'){$('emojis').hidden=!$('emojis').hidden;return}
    if(k.emoji){const c=$('caption');c.setRangeText(k.emoji,c.selectionStart,c.selectionEnd,'end');c.dispatchEvent(new Event('input',{bubbles:true}));$('emojis').hidden=true;c.focus();return}
    if(el.id==='save'||el.id==='postNow')return review(el.id==='postNow')

    if(k.setup)return await configure(el);
    if (el.id === "reload") {
      taskFeedback(el);
      return await load();
    }
    if (k.select) {
      let id = k.select;
      if (selected.has(id)) {
        selected.delete(id);
        tab = "";
        render();
        return;
      }
      let a = acc(id),
        d = {};
      if (a.platform === "tiktok" && a.via === "direct")
        d.info = await api("/creator/" + encodeURIComponent(id));
      selected.set(id, d);
      peek = id;
      tab = ["youtube", "tiktok"].includes(a.platform) ? id : "";
    } else if ("tab" in k) {
      tab = k.tab;
      if (tab) peek = tab;
    } else if (k.reset) {
      let d = selected.get(tab);
      selected.set(tab, { info: d.info });
    } else if (k.remove != null) {
      files.splice(+k.remove, 1);
      invalidate();
    } else if (k.left) {
      let i = +k.left;
      files.splice(i - 1, 0, files.splice(i, 1)[0]);
      invalidate();
    } else if (k.move || k.cancel) {
      let id = k.move || k.cancel;
      if (k.cancel && !confirm("Cancel this destination’s scheduled post?"))
        return;
      await api(
        "/jobs/" +
          id +
          (k.move ? "?when=" + Date.parse($("time" + id).value) / 1000 : ""),
        { method: "POST" },
      );
      el.blur();
      await refresh(true);
      return;
    } else if (el.id === "confirmPost") {
      if(posting)return
      const targets=reviewTargets
      if(targets.some(t=>issue(t)))return warn('Check the time and post details again.','warning')
      el.disabled=true
      posting = true;
      preview();
      try {
        await api("/jobs", {
          method: "POST",
          headers: { "X-Manager": "1", "Content-Type": "application/json" },
          body: JSON.stringify({ batch, targets }),
        });
        $('review').close()
        if(editing){try{storeDrafts(drafts.filter(d=>d.id!==editing))}catch{}}
        clearEditor()
        $('filter').value='all';$('search').value=''
        go("queue");
      } catch (err) {
        warn(err.message, "warning");
        return;
      } finally {
        el.disabled=false;posting = false;
        preview();
      }
    } else return;
    render();
  } catch (err) {
    taskError(el,err.message);
  }
};
$('emojis').innerHTML=Array.from('😀😂😍🥳😎🤯🔥🚀🎉✨💡💬✅🎯📸🎬👏🙌').map(x=>btn('emoji',x,x)).join('')
$('search').oninput=draw
$('drop').onkeydown=e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();$('files').click()}}
document.querySelector('[data-time=evening]').disabled=new Date().getHours()>=20
for(const el of document.querySelectorAll('.imports button'))el.innerHTML=icon(el.dataset.setup.replace('composio-',''))+el.innerHTML
drawDrafts()
load().catch((err) => taskError($("channels"),err.message));
refresh();
setInterval(refresh, 7000);

let directConfig={}
function directView(){
 const c=directConfig[$('direct').value]
 if(!c)return
 $('callback').textContent=(c.ready?'Credentials saved':'Credentials required')+' · Callback URL '+c.redirect
 $('secret').value='';$('client').value=''
}
$('direct').onchange=directView
async function configure(el){
 const p=el.dataset.setup
 const field={composio:'cpkey',zernio:'zkey',direct:'secret'}[p]
 const key=field?$(field).value.trim():''
 if(p==='composio'&&!key)return taskError(el,'Enter your project key before saving.')
 if((p==='instagram'||p==='facebook'||p.startsWith('composio-'))&&$('cpkey').value.trim())return taskError(el,'Save your new project key before importing accounts.')
 if(p==='direct'&&(selected.size||files.length||base.title||base.caption||base.hashtags)&&!confirm('Signing in leaves this page and discards unscheduled edits. Continue?'))return
 el.disabled=true
 const report=taskFeedback(el)
 report('Connecting…','progress')
 try{
 const result=await api('/settings/'+(p==='direct'?$('direct').value:p),{method:'POST',headers:{'X-Manager':'1','Content-Type':'application/json'},body:JSON.stringify({key,client:p==='direct'?$('client').value:''})})
 if(field)$(field).value=''
 if(result.url){location.assign(result.url);return}
 await load()
 report(result.message)
 }finally{el.disabled=false}
}
if(['#connected','#failed'].includes(location.hash)){
 go('connections')
 const connected=location.hash==='#connected'
 taskFeedback($('reload'))(connected?'Account connected.':'Sign-in did not finish. Check your app settings and try again.',connected?'success':'error')
 history.replaceState(null,'','/')
}

// Suggestions stay separate from the composer until the author applies them.
const writer=$('writer')
let attempt=0
function writerError(msg=''){warn(msg,'writerError')}
function hasTitle(k){
 if(!k)return true
 const p=acc(k)?.platform
 const active=files.filter(f=>!selected.get(k)?.skip?.includes(f.id))
 return p==='youtube'||(p==='facebook'&&active[0]?.kind==='video')||(p==='linkedin'&&['video','document'].includes(active[0]?.kind))
}
async function aiPost(path,body){
 return api(path,{method:'POST',headers:{'X-Manager':'1','Content-Type':'application/json'},body:JSON.stringify(body)})
}
let preferences,writerConfig,settingsVersion=0
function providerView(){
 const cfg=preferences.providers.find(x=>x.id===$('aiProvider').value)
 $('aiModel').value=cfg.model
 $('aiKey').value=''
 $('keyEntry').hidden=!cfg.needs_key
 $('keyLink').href=cfg.key_url
 $('aiKey').placeholder=cfg.saved?'Saved · leave blank to keep':'Paste your '+cfg.label+' key'
 $('modelState').textContent=$('saveState').textContent=''
 $('suggestedModels').replaceChildren()
}
function populate(cfg){
 preferences=cfg
 $('aiProvider').replaceChildren(...cfg.providers.map(x=>new Option(x.label+(x.saved?' · saved':''),x.id)))
 $('region').replaceChildren(...Object.entries(cfg.regions).map(([id,name])=>new Option(name,id)))
 $('aiProvider').value=cfg.provider
 $('region').value=cfg.region
 $('useTrends').checked=cfg.live
 $('activeService').textContent=cfg.ready?cfg.providers.find(x=>x.id===cfg.provider).label+' active':'Setup needed'
 providerView()
}
async function loadSettings(){
 const version=++settingsVersion
 $('storeAI').disabled=$('findModels').disabled=true
 try{
  const cfg=await api('/writer')
  if(version===settingsVersion){
   populate(cfg)
   $('storeAI').disabled=$('findModels').disabled=false
  }
 }catch(e){taskError($("activeService"),e.message)}
}
$('aiProvider').onchange=providerView
async function configureAI(save){
 const version=settingsVersion
 const body={provider:$('aiProvider').value,key:$('aiKey').value.trim()}
 const status=$(save?'saveState':'modelState')
 const controls=$('activeService').closest('.panel').querySelectorAll('input,select,button:not([data-page])')
 controls.forEach(x=>x.disabled=true)
 status.textContent=save?'Saving…':'Loading…'
 try{
  if(save){
   const cfg=await aiPost('/writer/settings',{...body,model:$('aiModel').value.trim(),live:$('useTrends').checked,region:$('region').value})
   if(version!==settingsVersion)return
   populate(cfg)
   if(!$('artKey').value)loadArt()
   status.textContent='Saved locally. Open Write with AI in the composer.'
  }else{
   const ids=await aiPost('/writer/models',body)
   if(version!==settingsVersion)return
   $('suggestedModels').replaceChildren(...ids.map(x=>new Option(x,x)))
   status.textContent=ids.length+' models · clear or type in Model IDs to filter'
  }
 }catch(e){status.textContent=e.message}
 finally{controls.forEach(x=>x.disabled=false)}
}
$('findModels').onclick=()=>configureAI(false)
$('storeAI').onclick=()=>configureAI(true)
$('editService').onclick=()=>{
 const d=selected.get(tab)||base
 d.brief=$('brief').value;d.creator=$('creatorName').value
 writer.close();go('preferences')
}
function showSettings(cfg){
 writerConfig=cfg
 const service=cfg.providers.find(x=>x.id===cfg.provider)
 $('serviceInfo').textContent=cfg.ready?'Generate sends notes, post text, selected photos or PDF, and for video the sampled frames and enabled transcript to '+service.label+' ('+cfg.model.split(',')[0]+'). Audio stays local. Model charges may apply.':'Add a provider in Settings to start writing.'
 $('checkLive').checked=cfg.live
 $('liveLabel').textContent='Check live trends · '+cfg.regions[cfg.region]
 $('generate').disabled=!cfg.ready
}
let variants,activeVariant='',videoId=''
function clearVariants(field){
 for(const variant of Object.values(base.platformCopy||{}))delete variant[field]
}
$('useMedia').onchange=()=>{$('speechOptions').hidden=!videoId||!$('useMedia').checked}
async function previewSpeech(n){
 $('speechState').textContent='Transcribing locally…'
 try{
  const data=await aiPost('/writer/transcript',{files:[videoId],language:$("writerLang").value||"en"})
  if(n!==attempt)return
  $('spokenText').textContent=data.text
  $('spokenPreview').hidden=!data.text
  $('speechState').textContent=data.count?data.count+' words · processed locally':(data.audio?'No speech detected':'No audio track')+' · using frames only'
 }catch(e){
  if(n===attempt)$('speechState').textContent='Transcription unavailable'
  throw e
 }
}
$('hearVideo').onclick=async()=>{
 const n=attempt
 $('hearVideo').disabled=$('generate').disabled=true
 writerError()
 try{
  await previewSpeech(n)
  if(n===attempt)$('spokenPreview').open=true
 }catch(e){if(n===attempt)$('speechState').textContent=e.message}
 finally{if(n===attempt){$('hearVideo').disabled=false;$('generate').disabled=!writerConfig?.ready}}
}
const styledPlatforms = new Set(['linkedin','facebook','instagram'])
function styleLetters(text,style){
 return text.replace(/[A-Za-z0-9]/g,ch=>{
  const n=ch.charCodeAt(0)
  if(n<=57)return style==='italic'?ch:String.fromCodePoint(0x1d7ec+n-48)
  return String.fromCodePoint((style==='italic'?0x1d608:0x1d5d4)+(n>=97?26+n-97:n-65))
 })
}
function plainLetters(text){
 return text.replace(/[\u{1D5D4}-\u{1D63B}\u{1D7EC}-\u{1D7F5}]/gu,ch=>ch.normalize('NFKC'))
}
function styleBody(text,ranges){
 // Python offsets count Unicode code points, including emoji.
 const chars=Array.from(text)
 for(const [style,[start,end]] of Object.entries(ranges||{})){
  for(let i=start;i<end&&i<chars.length;i++)chars[i]=styleLetters(chars[i],style)
 }
 return chars.join('')
}
function titleFieldFor(id){
 if(tab)return hasTitle(tab)
 const kind=files[0]?.kind
 return id==='youtube'||(id==='facebook'&&kind==='video')||(id==='linkedin'&&['document','video'].includes(kind))
}
function prepareStyles(result,hasSeparateTitle){
 for(const [id,row] of Object.entries(result.destinations||{})){
  if(!styledPlatforms.has(id))continue
  row.styledTitle=(hasSeparateTitle??titleFieldFor(id))?row.title:styleLetters(row.title,'bold')
  row.styledBody=styleBody(row.description,row.emphasis)
  if($('autoStyle').checked){
   row.title=row.styledTitle
   row.description=row.styledBody
  }
 }
}
function changeStyles(){
 const enabled=$('autoStyle').checked
 try{localStorage.setItem('postroom.autoStyle',String(enabled))}catch{}
 if(!variants||$('writerResult').hidden)return
 saveVariant()
 for(const row of Object.values(variants)){
  if(row.styledTitle===undefined)continue
  if(!enabled){
   row.styledTitle=row.title
   row.styledBody=row.description
  }
  row.title=enabled&&row.title===plainLetters(row.styledTitle)?row.styledTitle:plainLetters(row.title)
  row.description=enabled&&row.description===plainLetters(row.styledBody)?row.styledBody:plainLetters(row.description)
 }
 editVariant(activeVariant)
}
try{$('autoStyle').checked=localStorage.getItem('postroom.autoStyle')!=='false'}catch{}
$('autoStyle').onchange=changeStyles

function saveVariant(){
 const row=variants[activeVariant]
 row.title=$('aiTitle').value.trim()
 row.description=$('aiDescription').value.trim()
 row.tagText=$('aiTags').value.trim()
}
function editVariant(id){
 activeVariant=id
 const row=variants[id]
 $('aiTitle').value=row.title
 $('aiDescription').value=row.description
 $('aiTitle').maxLength=titleFieldFor(id)?70:140
 $('aiTags').value=row.tagText
 $('titleHint').textContent=!id?'Shared fallback for other destinations.':(tab?hasTitle(tab):['youtube','facebook','linkedin'].includes(id))?'Uses a dedicated title where supported, otherwise the first caption line.':'The title becomes the first caption line.'
 const groups=$('tagGroups')
 groups.replaceChildren()
 for(const feed of row.checked||[]){
  const line=document.createElement('small')
  line.textContent=feed.source+' · '+fmt(feed.at)+' · '+(!feed.available?'Unavailable':feed.matched.length?'Matched '+feed.matched.map(t=>'#'+t).join(' '):'No match')
  groups.append(line)
 }
}
function showVariants(result){
 prepareStyles(result)
 variants=tab?{}:{'':{...result,tags:result.hashtags}}
 Object.assign(variants,result.destinations)
 for(const row of Object.values(variants))row.tagText=row.tags.map(t=>'#'+t).join(' ')
 const ids=Object.keys(variants)
 $('variant').replaceChildren(...ids.map(id=>new Option(platforms[id]||'Shared fallback',id)))
 $('variant').value=ids.find(id=>id)||''

 editVariant($('variant').value)
}
$('variant').onchange=()=>{saveVariant();editVariant($('variant').value)}

$('openWriter').onclick=async()=>{
 taskMessages.get($('openWriter'))?.remove()
 if(busy||posting)return taskError($('openWriter'),'Wait for the current upload to finish.')
 $('editService').disabled=$('applyAI').disabled=false
 const n=++attempt
 const item=selected.get(tab)||base
 const active=files.filter(f=>!item.skip?.includes(f.id))
 $('writerScope').textContent=tab?'For '+acc(tab).label+' · '+acc(tab).name:'For the shared post. Individual edits are preserved.'
 $('writerResult').hidden=$('applyAI').hidden=true
 $('generate').textContent='Generate suggestions'
 $('generate').className='primary'
 $('generate').disabled=true
 $('brief').value=item.brief??base.brief??''
 $('creatorName').value=item.creator??base.creator??''
 $('mediaOpt').hidden=!active.length
 $('useMedia').checked=!!active.length
 videoId=active.length===1&&active[0].kind==='video'?active[0].id:''
 $('useSpeech').checked=true
 writerConfig=null
 $('speechOptions').hidden=!videoId
 $('speechState').textContent=$('spokenText').textContent=''
 $('spokenPreview').hidden=true
 $('hearVideo').disabled=false
 $('useMedia').disabled=$('useSpeech').disabled=false
 variants=null
 activeVariant=''
 $('mediaInfo').textContent=active.length>1&&active.some(f=>f.kind!=='image')?'Mixed media. Choose one video, one PDF or photos in a destination tab.':active[0]?.kind==='video'?'Analyze five frames sampled across the video':active[0]?.kind==='document'?'Analyze this PDF (entire file, up to 8 MB)':'Analyze '+active.length+' resized photo(s)'
 if(active.length>1&&active.some(f=>f.kind!=='image'))$('useMedia').checked=false
 $('titleHint').textContent=''
 writerError()
 writer.showModal();writer.scrollTop=0
 try{const cfg=await api('/writer');if(n===attempt)showSettings(cfg)}catch(e){writerError(e.message)}
}
$('closeWriter').onclick=()=>writer.close()
writer.onclose=()=>{attempt++}
$('generate').onclick=async()=>{
 const n=++attempt
 const item=payload(tab)
 const button=$('generate')
 const brief=$('brief').value.trim(), creator=$('creatorName').value.trim()
 button.disabled=$('editService').disabled=$('applyAI').disabled=true
 button.textContent='Writing…'
 writerError()
 const transcribe=!!videoId&&$('useMedia').checked&&$('useSpeech').checked
 $('hearVideo').disabled=$('useMedia').disabled=$('useSpeech').disabled=true
 try{
 if(transcribe){
   button.textContent='Transcribing…'
   await previewSpeech(n)
   if(n!==attempt)return
   button.textContent='Writing…'
 }
 const result=await aiPost('/writer',{accounts:tab?[tab]:[...selected.keys()],language:$('writerLang').value||'en',platform_copy:true,transcribe,provider:writerConfig.provider,live:$('checkLive').checked,platforms:!selected.size?Object.keys(platforms):[...new Set((tab?[tab]:[...selected.keys()]).map(k=>acc(k).platform))],caption:item.caption,title:item.title,hashtags:item.hashtags,platform:tab?acc(tab).label:'Shared',creator,context:brief,files:$('useMedia').checked?item.files:[],previous:$('writerResult').hidden?'':$('aiTitle').value})
 if(n!==attempt)return
 showVariants(result)
 if($('writerResult').hidden)for(const name of ['pickTitle','pickCaption','pickTags'])$(name).checked=true
 $('writerResult').hidden=$('applyAI').hidden=false
 button.className=''
 $('writerResult').scrollIntoView({block:'nearest'})
 }catch(e){if(n===attempt)writerError(e.message)}
 finally{
 if(n===attempt){$('hearVideo').disabled=$('useMedia').disabled=$('useSpeech').disabled=false;button.disabled=$('editService').disabled=$('applyAI').disabled=false;button.textContent=$('writerResult').hidden?'Generate suggestions':'Write again'}
 }
}
$('applyAI').onclick=()=>{
 const d=selected.get(tab)||base
 if(!['pickTitle','pickCaption','pickTags'].some(id=>$(id).checked))return writerError('Select at least one field.')
 saveVariant()
 const title=$('pickTitle').checked, caption=$('pickCaption').checked, tags=$('pickTags').checked
 if(tab){
  const row=variants[acc(tab).platform]
  const current=payload(tab)
  if(caption)d.caption=row.description
  if(title){
   if(hasTitle(tab))d.title=row.title
   else d.caption=[row.title,caption?row.description:current.caption].filter(Boolean).join('\n\n')
  }
  if(tags)d.hashtags=row.tagText
 }else{
  const fallback=variants['']
  if(title){base.title=fallback.title;clearVariants('title')}
  if(caption){base.caption=fallback.description;clearVariants('caption')}
  if(tags){base.hashtags=fallback.tagText;base.platformTags={}}
  base.platformCopy??={}
  for(const [id,row] of Object.entries(variants)){
   if(!id)continue
   const copy=base.platformCopy[id]??={}
   if(title)copy.title=row.title
   if(caption)copy.caption=row.description
   if(tags)base.platformTags[id]=row.tagText
  }
 }

 d.creator=$('creatorName').value.trim()
 d.brief=$('brief').value.trim()
 invalidate();writer.close();render()
}

const templateKey = 'postroom.templates.v1'
const templateDialog = $('templates')
function readTemplates(){
  const records = JSON.parse(localStorage.getItem(templateKey)||'[]')
  if(!Array.isArray(records)||!records.every(t=>t&&['name','id','caption','hashtags'].every(k=>typeof t[k]==='string')))
    throw Error('Invalid template data')
  return records
}
function templateError(message='', action='applyTemplate'){
  if(message)$(action).closest('.line,.row').after($('templateError'))
  warn(message,'templateError')
}
function listTemplates(id){
  const records = readTemplates()
  $('templateMenu').replaceChildren(...records.map(t=>new Option(t.name,t.id)))
  if(id) $('templateMenu').value = id
  $('templateLibrary').hidden = !records.length
  $('noTemplates').hidden = !!records.length
  previewTemplate()
}
function previewTemplate(){
  templateError()
  const record = readTemplates().find(t=>t.id===$('templateMenu').value)
  if(!record)return
  for(const field of ['caption','hashtags']){
    $('sample_'+field).textContent = record[field]
    $('use_'+field).checked = !!record[field]
    $('use_'+field).disabled = !record[field]
    $('row_'+field).hidden = !record[field]
  }
}
$('openTemplates').onclick = ()=>{
  taskMessages.get($('openTemplates'))?.remove()
  if(busy||posting)return taskError($('openTemplates'),'Wait for the current upload to finish.')
  $('templateScope').textContent = tab ? 'Editing '+acc(tab).label+' · '+acc(tab).name :
    'Editing the shared post. Custom destination fields stay as written.'
  $('templateName').value=''
  $('appendTemplate').checked=false
  try{listTemplates()}catch{return taskError($('openTemplates'),'Cannot read templates in this browser.')}
  templateDialog.showModal()
}
$('closeTemplates').onclick = ()=>templateDialog.close()
$('templateMenu').onchange = previewTemplate
$('saveTemplate').onclick = ()=>{
  $('templateFeedback').textContent=''
  const name = $('templateName').value.trim()
  const {caption,hashtags} = payload(tab)
  if(!name)return templateError('Enter a template name.','saveTemplate')
  if(!caption.trim()&&!hashtags.trim())return templateError('Add a caption or hashtags in the composer first.','saveTemplate')
  try{
    const records = readTemplates()
    const prior = records.find(t=>t.name.toLowerCase()===name.toLowerCase())
    if(prior&&!confirm('Replace “'+prior.name+'” with the current caption and hashtags?'))return
    const id = prior?.id||crypto.randomUUID()
    localStorage.setItem(templateKey,JSON.stringify([{id,name,caption,hashtags},...records.filter(t=>t.id!==id)]))
    $('templateName').value=''
    listTemplates(id)
    $('templateFeedback').textContent='Saved in this browser.'
  }catch{templateError('Could not save this template. Check browser storage.','saveTemplate')}
}
$('removeTemplate').onclick = ()=>{
  try{
    const records = readTemplates()
    const record = records.find(t=>t.id===$('templateMenu').value)
    if(!record||!confirm('Remove “'+record.name+'” from this browser?'))return
    localStorage.setItem(templateKey,JSON.stringify(records.filter(t=>t!==record)))
    listTemplates()
  }catch{templateError('Could not remove the template.','removeTemplate')}
}
function appendTags(existing,extra){
  const tags = new Map()
  for(const word of (existing+' '+extra).split(/[\s,]+/)){
    const tag = word.replace(/^#+/,'')
    if(tag&&!tags.has(tag.toLowerCase()))tags.set(tag.toLowerCase(),'#'+tag)
  }
  return [...tags.values()].join(' ')
}
$('applyTemplate').onclick = ()=>{
  const caption=$('use_caption').checked, tags=$('use_hashtags').checked
  if(!caption&&!tags)return templateError('Choose a caption or hashtags to apply.')
  const target=selected.get(tab)||base, current=payload(tab)
  const append=$('appendTemplate').checked
  const nextCaption=$('sample_caption').textContent, nextTags=$('sample_hashtags').textContent
  if(!append&&((caption&&current.caption&&current.caption!==nextCaption)||
      (tags&&(current.hashtags||(!tab&&base.platformTags))))&&
      !confirm('Replace the selected fields? Shared hashtag changes also replace AI-generated platform sets.'))return
  if(caption&&!tab){
    if(append){
      for(const row of Object.values(base.platformCopy||{})){
        if(row.caption!=null)row.caption=[row.caption,nextCaption].filter(Boolean).join('\n\n')
      }
    }else clearVariants('caption')
  }
  if(caption)target.caption=append?[current.caption,nextCaption].filter(Boolean).join('\n\n'):nextCaption
  if(tags){
    target.hashtags=append?appendTags(current.hashtags,nextTags):nextTags
    if(!tab&&base.platformTags){
      if(append)for(const id in base.platformTags)base.platformTags[id]=appendTags(base.platformTags[id],nextTags)
      else delete base.platformTags
    }
  }
  invalidate()
  templateDialog.close()
  render()
}
templateDialog.onclose=()=>{$('templateFeedback').textContent='';templateError()}
