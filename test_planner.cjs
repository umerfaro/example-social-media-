// Run with node --test test_planner.cjs and jsdom 26 available for development.
const {test}=require('node:test')
const assert=require('node:assert/strict')
const fs=require('node:fs')
const {JSDOM}=require('jsdom')

async function setup(t){
  const {window:w}=new JSDOM(fs.readFileSync('index.html','utf8'),{url:'http://localhost/',runScripts:'outside-only'})
  t.after(()=>w.close())
  w.scrollTo=()=>{}
  w.HTMLDialogElement.prototype.showModal=function(){this.open=true}
  w.HTMLDialogElement.prototype.close=function(){this.open=false}
  w.confirm=()=>true
  const now=new Date()
  const jobs=['Mountain','Coffee','Ocean'].map((title,i)=>({
    id:String(i),label:'Demo',via:'test',state:i===1?'failed':'scheduled',
    due:new Date(now.getFullYear(),now.getMonth(),now.getDate()-(now.getDay()+6)%7+[0,2,7][i],12)/1000,
    data:{title,files:[],text:'example'}
  }))
  const accounts=[{platform:'facebook',label:'Facebook',name:'Example',id:'demo',limit:5000,via:'test'}]
  w.fetch=async(path,opts)=>{
    assert.equal(opts.method,undefined)
    return {ok:true,json:async()=>({'/jobs':jobs,'/accounts':{accounts},'/settings':{}})[path]}
  }
  w.XMLHttpRequest=class {
    upload={}
    open(method,path){this.path=path}
    setRequestHeader(){}
    async send(body){
      this.upload.onprogress?.({loaded:1,total:2,lengthComputable:true})
      const res=await w.fetch(this.path,{method:'POST',body})
      this.status=res.ok?200:400; this.response=await res.json();this.onload()
    }
  }
  w.eval(fs.readFileSync('app.js','utf8')+'\n;'+fs.readFileSync('studio.js','utf8')+'\n;'+fs.readFileSync('workflow.js','utf8'))
  await new Promise(resolve=>setImmediate(resolve))
  const q=selector=>w.document.querySelector(selector)
  const enter=(selector,value)=>{
    q(selector).value=value
    q(selector).dispatchEvent(new w.Event('input',{bubbles:true}))
  }
  return {w,q,enter}
}

test('weekly groups, day selection, search, status, navigation and list',async t=>{
  const {q,enter}=await setup(t)
  q('[data-page=queue]').click()
  await new Promise(resolve=>setImmediate(resolve))
  q('#weekView').click()
  const results=()=>q('#jobs').textContent
  assert.equal(q('#days').children.length,7)
  assert.match(results(),/Mountain.*Coffee/s)
  assert.doesNotMatch(results(),/Ocean/)
  q('#days .hasIssues').click()
  assert.doesNotMatch(results(),/Mountain/)
  q('#wholeWeek').click()
  enter('#search','mountain')
  assert.doesNotMatch(results(),/Coffee/)
  enter('#search','')
  q('#filter').value='issues'
  q('#filter').onchange()
  assert.doesNotMatch(results(),/Mountain/)
  q('#filter').value='all'
  q('#later').click()
  assert.match(results(),/Ocean/)
  q('#listView').click()
  assert.match(results(),/Coffee/)
})

test('templates preserve manual overrides and append tags once',async t=>{
  const {q,enter,w}=await setup(t)
  q('[data-select=demo]').click()
  enter('#caption','My caption')
  enter('[data-field=hashtags]','#Photos #Life')
  q('#openTemplates').click()
  enter('#templateName','My template')
  q('#saveTemplate').click()
  assert.equal(q('#sample_caption').textContent,'My caption')
  assert.deepEqual(Object.keys(JSON.parse(w.localStorage.getItem('postroom.templates.v1'))[0]).sort(),['caption','hashtags','id','name'])
  q('#closeTemplates').click()
  q('[data-tab=demo]').click()
  enter('#caption','Manual edit')
  enter('[data-field=hashtags]','#photos')
  q('#openTemplates').click()
  q('#use_caption').click()
  q('#appendTemplate').click()
  q('#applyTemplate').click()
  assert.equal(q('#caption').value,'Manual edit')
  assert.equal(q('[data-field=hashtags]').value,'#photos #Life')
  q('[data-tab=""]').click()
  enter('#caption','Changed')
  q('#openTemplates').click()
  q('#applyTemplate').click()
  assert.equal(q('#caption').value,'My caption')
  q('[data-tab=demo]').click()
  assert.equal(q('#caption').value,'Manual edit')
})
test('writer keeps platform-specific copies and uses dedicated video titles',async t=>{
 const {q,w}=await setup(t)
 w.HTMLElement.prototype.scrollIntoView=()=>{}
 const destinations={
  youtube:{title:'Video title',description:'Watch the replay',tags:['watch']},
  facebook:{title:'New record',description:'Who can beat this?',tags:['record']}
 }
 const calls=[]
 w.fetch=async(path,opts)=>{
  calls.push(path)
  const response=path==='/writer/transcript'?{text:'[03:02] The last line',count:3,audio:true}:
   opts.method==='POST'?{title:'shared',description:'shared text',hashtags:['generic'],destinations}:
   {provider:'gemini',model:'vision',ready:true,providers:[{id:'gemini',label:'Gemini'}],regions:{PK:'Pakistan'},region:'PK'}
  return {ok:true,json:async()=>response}
 }
 // Use a video in the file picker via the existing mocked upload route.
 const fetch=w.fetch
 w.fetch=async(path,opts)=>path==='/media'?{ok:true,json:async()=>({kind:'video',id:'test.mp4',name:'example.mp4',size:1})}:fetch(path,opts)
 Object.defineProperty(q('#files'),'files',{value:[new w.File(['test'],'example.mp4',{type:'video/mp4'})]})
 q('#files').dispatchEvent(new w.Event('change'))
 await new Promise(resolve=>setImmediate(resolve))
 await q('#openWriter').onclick()
 await q('#generate').onclick()
 assert.deepEqual(calls,['/writer','/writer/transcript','/writer'])
 assert.match(q('#spokenText').textContent,/last line/)
 assert.equal(q('#aiTitle').value,'Video title')
 q('#variant').value='facebook'
 q('#variant').onchange()
 assert.equal(q('#aiTitle').value,'New record')
 q('#aiDescription').value='My edit'
 q('#applyAI').click()
 q('[data-select=demo]').click()
 q('[data-tab=demo]').click()
 assert.equal(q('[data-field=title]').value,'New record')
 assert.equal(q('#caption').value,'My edit')
 assert.equal(q('[data-field=hashtags]').value,'#record')
})

test('AI hook and emphasis survive preview and plain mode without altering hashtags',async t=>{
 const {w,q}=await setup(t)
 w.HTMLElement.prototype.scrollIntoView=()=>{}
 const description='🚀 Save time.\n\n• Edit once\n• Review twice'
 const result={title:'Shared',description:'Shared text',hashtags:['test'],destinations:{
  facebook:{title:'Ready 2 go',description,tags:['Creators'],emphasis:{bold:[2,6],italic:[7,11]}},
  twitter:{title:'Plain',description:'Quick update',tags:['News']}}}
 w.fetch=async(path,opts)=>({ok:true,json:async()=>opts.method==='POST'?result:
  {provider:'gemini',model:'vision',ready:true,providers:[{id:'gemini',label:'Gemini'}],regions:{PK:'Pakistan'},region:'PK'}})
 await q('#openWriter').onclick()
 await q('#generate').onclick()
 assert.equal(q('#aiTitle').value,'𝗥𝗲𝗮𝗱𝘆 𝟮 𝗴𝗼')
 assert.match(q('#aiDescription').value,/🚀 𝗦𝗮𝘃𝗲 𝘵𝘪𝘮𝘦/)
 q('#autoStyle').click()
 assert.equal(q('#aiTitle').value,'Ready 2 go')
 assert.equal(q('#aiDescription').value,description)
 q('#autoStyle').click()
 q('#variant').value='twitter'
 q('#variant').onchange()
 assert.equal(q('#aiTitle').value,'Plain')
 q('#applyAI').click()
 q('[data-select=demo]').click()
 q('[data-tab=demo]').click()
 assert.equal(q('#caption').value,'𝗥𝗲𝗮𝗱𝘆 𝟮 𝗴𝗼\n\n🚀 𝗦𝗮𝘃𝗲 𝘵𝘪𝘮𝘦.\n\n• Edit once\n• Review twice')
 assert.equal(q('#copy').textContent,q('#caption').value+'\n\n#Creators')
})

test('Studio batch generates multiple posts, skips occupied slots and waits for approval',async t=>{
 const {q,w,enter}=await setup(t)
 q('[data-page=studio]').click()
 assert.equal(q('#studio').hidden,false)
 q('#bulkAccounts input').checked=true
 const start=new Date(Date.now()+3600000);start.setSeconds(0,0)
 q('#firstSlot').value=w.local? w.local(start):new Date(+start-start.getTimezoneOffset()*60000).toISOString().slice(0,16)
 const uploads=[1,2].map(n=>new w.File(['video'+n],n+'.mp4',{type:'video/mp4'}))
 Object.defineProperty(q('#bulkInput'),'files',{value:uploads})
 const requests=[]
 w.fetch=async(path,opts)=>{
  const body=typeof opts.body==='string'?JSON.parse(opts.body):null
  requests.push({path,body})
  const responses={
   '/jobs':[{state:'scheduled',data:{account:'demo'},due:+start/1000}],
   '/writer':{destinations:{facebook:{title:'Hook',description:'Caption',tags:['context']}}},
   '/media':{kind:'video',id:requests.length+'.mp4',name:'Video'},
   '/bulk?preview=true':{valid:true},'/bulk':{saved:true}
  }
  return {ok:true,json:async()=>responses[path]}
 }
 await q('#build').onclick({currentTarget:q('#build')})
 assert.equal(q('#entries').querySelectorAll('article').length,2,q('#planSetup .taskMessage')?.textContent)
 assert.equal(requests.filter(r=>r.path==='/writer'&&r.body.transcribe).length,2)
 assert.equal(requests.some(r=>r.path==='/bulk'),false)
 assert.ok(requests.at(-1).body.plans[0].targets[0].when>start/1000)
 enter('[data-edit=caption]','Revised')
 await q('#approve').onclick({currentTarget:q('#approve')})
 const submitted=requests.filter(r=>r.path==='/bulk')
 assert.equal(submitted.length,1,q('#reviewStatus').textContent)
 assert.equal(submitted[0].body.plans[0].targets[0].caption,'Revised')
 assert.equal(submitted[0].body.plans[0].targets[0].hashtags,'#context')
})
test('Studio calculates weighted engagement and monthly follower changes with missing data',async t=>{
 const {q,w}=await setup(t)
 assert.equal(w.rate([{metrics:{views:50,likes:5}},{metrics:{views:100,likes:7,comments:1,shares:2}}]).value,10)
 assert.equal(w.growthPoints([{day:'2026-01-01',total:1},{day:'2026-01-30',total:15},{day:'2026-02-02',total:27}],true)[1].delta,12)
 w.fetch=async()=>({ok:true,json:async()=>({posts:[{title:'<b>Test</b>',id:'1',due:1,tags:['Example'],metrics:{views:100,likes:1,comments:0,shares:3}}],followers:[]})})
 q('[data-page=studio]').click()
 q('[data-short=reports]').click()
 await new Promise(resolve=>setImmediate(resolve))
 assert.match(q('#ranking').textContent,/#example · 4.00%/)
 assert.equal(q('#performance td').textContent,'<b>Test</b>')
})
test('Studio opens creative outputs and applies a variation to the chosen account',async t=>{
 const {w,q}=await setup(t)
 w.fetch=async path=>({ok:true,json:async()=>({'/voices':{demo:'Calm'},'/library':[],'/creative':{versions:['First #sample','Second','Third'],hook:75,engagement:82,advice:'Try it'}})[path]})
 q('[data-page=studio]').click()
 q('[data-short=createTools]').click()
 await new Promise(resolve=>setImmediate(resolve))
 assert.equal(q('#voiceText').value,'Calm')
 q('#idea').value='Suggest something'
 await q('[data-make=variations]').onclick()
 assert.equal(q('#outputs').querySelectorAll('article').length,3)
 await q('#outputs article button').onclick()
 assert.equal(q('#caption').value,'First')
 assert.equal(q('[data-field=hashtags]').value,'#sample')
})


test('Planner catches unsupported combinations, duplicates and scheduling boundaries', async t=>{
 const {w,q}=await setup(t)
 q('[data-short=planner]').click()
 q('#pickAll').click()
 assert.equal(q('#bulkAccounts input').checked,true)
 const file={name:'test.mp4',size:12}
 assert.throws(()=>w.validateSources([file,file],['demo']),/Repeated/)
 assert.throws(()=>w.validateSources([{name:'slides.pdf',size:300}],['demo']),/cannot use/)
 assert.throws(()=>w.validateSources([{name:'empty.mp4',size:0}],['demo']),/oversized/)
 const start=new Date(Date.now()+86400000)
 start.setDate(1);start.setMonth(start.getMonth()+1)
 while(new Date(start.getFullYear(),start.getMonth()+1,0).getDate()!==31)start.setMonth(start.getMonth()+1)
 start.setDate(31)
 const next=new Date(w.nextSlot(start,1,'months',1,false,[]).time*1000)
 assert.equal(next.getDate(),new Date(start.getFullYear(),start.getMonth()+2,0).getDate())
 assert.throws(()=>w.nextSlot(start,1,'days',367,false,[]),/year/)
 const monday=new Date(start);while(monday.getDay()!==1)monday.setDate(monday.getDate()+1)
 const after=new Date(w.nextSlot(monday,4,'days',1,true,[(+monday+4*86400000)/1000]).time*1000)
 assert.equal(after.getDay(),1)
})
test('Replacing a saved plan survives a failed upload and invalid dates',async t=>{
 const {q,w,enter}=await setup(t)
 q('[data-short=planner]').click();q('#pickAll').click()
 Object.defineProperty(q('#bulkInput'),'files',{value:[new w.File(['x'],'one.mp4')]})
 let fail=false
 w.fetch=async path=>({ok:!(fail&&path==='/media'),status:400,json:async()=>path==='/jobs'?[]:path==='/media'?{id:'1.mp4',kind:'video',name:'one.mp4',size:1}:{} })
 const plan=()=>q('#manualPlan').onclick({currentTarget:q('#manualPlan')})
 await plan()
 enter('[data-edit=caption]','Keep this caption')
 fail=true
 await plan()
 assert.equal(q('[data-edit=caption]').value,'Keep this caption')
 enter('[data-edit=when]','')
 assert.equal(q('#fixNext').hidden,false)
 q('#fixNext').click()
 assert.ok(q('.invalid.highlight'))
 assert.match(q('.problem').textContent,/future/)
 assert.match(w.localStorage.getItem('postroom.series'),/Keep this caption/)
})
test('Library selection survives refresh and filters, direct composer shortcut attaches once',async t=>{
 const {q,w,enter}=await setup(t)
 const items=['Lake','Beach'].map(name=>({name:name+'.jpg',id:name+'.jpg',kind:'image',size:2,folder:''}))
 w.fetch=async path=>({ok:true,json:async()=>items})
 q('[data-short=assets]').click()
 await new Promise(resolve=>setImmediate(resolve))
 enter('#findAsset','Lake')
 q('#allAssets').click()
 assert.equal(q('#assetCount').textContent,'1 selected')
 items.reverse()
 q('#reloadAssets').click()
 await new Promise(resolve=>setImmediate(resolve))
 assert.equal(q('[data-asset]:checked').dataset.fid,'Lake.jpg')
 q('#useAssets').click()
 assert.equal(q('#compose').hidden,false)
 assert.equal(q('#mediaCount').textContent,'1 attached')
})
test('Slow library responses cannot overwrite a later tab selection',async t=>{
 const {q,w}=await setup(t)
 let resolve
 w.fetch=async path=>({ok:true,json:()=>new Promise(r=>{resolve=r})})
 q('[data-short=assets]').click()
 await new Promise(r=>setImmediate(r))
 q('[data-short=planner]').click()
 resolve([{id:"1",name:"one.jpg",kind:'image'}])
 await new Promise(r=>setImmediate(r))
 assert.equal(q('#planner').hidden,false)
 assert.equal(q('#assetList').children.length,0)
})
test('Image settings switch providers without carrying keys and Composer opens thumbnails',async t=>{
 const {q,w}=await setup(t)
 const cfg={writer:'openrouter',writers:{openrouter:'OpenRouter',anthropic:'Claude'},routes:{},services:{openrouter:{model:'sample',label:'OpenRouter',writerKey:true},gemini:{model:'sample2',label:'Gemini'}}}
 w.fetch=async path=>({ok:true,json:async()=>({'/artwork':cfg,'/library':[{kind:'video',name:'Test',id:'movie.mp4'}],'/voices':{}})[path]})
 await w.loadArt()
 q('#artKey').value='sample'
 q('#artProvider').value='gemini'
 q('#artProvider').onchange()
 assert.equal(q('#artKey').value,'')
 assert.equal(q('#artModel').value,'sample2')
 assert.equal(q('#reuseArt').disabled,true)
 q('#coverShortcut').click()
 await new Promise(resolve=>setImmediate(resolve))
 assert.equal(q('#createTools').hidden,false)
 assert.equal(q('#videoSource').options.length,2)
 assert.ok(q('[data-make=ai_cover]'))
})

test('Growth, inbox safety and recovery use the selected account',async t=>{
 const {q,w}=await setup(t)
 const calls=[]
 w.fetch=async(path,opts)=>{
 calls.push([path,opts.body])
 return {ok:true,json:async()=>({
 '/analytics?account=demo':{posts:[],followers:[]},
 '/growth/demo':{profile:{brand:'Demo',goal:20},posts:[],reports:[],pairs:[],rivals:[],followers:[{total:25}],baseline:null},
 '/inbox':[{id:'abc',author:'<script>',kind:'mention',status:'new',body:'Hi',account:'demo',linked:true}],
 '/respond/abc/draft':{reply:'Thanks!'},
 '/jobs':[{id:'j',label:'Test',state:'check',data:{account:'demo',title:'Check this'}}]
 })[path]}
 }
 const wait=()=>new Promise(resolve=>setImmediate(resolve))
 const save=q('#saveBook')
 q('[data-short=reports]').click();await wait()
 assert.match(q('#growthChart').textContent,/Add follower counts/)
 q('[data-short=growth]').click();await wait()
 assert.equal(q('#saveBook'),save)
 assert.equal(save.disabled,false)
 assert.equal(q('#brandName').value,'Demo')
 assert.match(q('#signals').textContent,/Goal reached/)
 q('[data-short=community]').click();await wait()
 assert.equal(q('#messages script'),null)
 q('[data-msg=draft]').click();await wait()
 assert.equal(q('#messages textarea').value,'Thanks!')
 w.confirm=()=>false;q('[data-msg=send]').click();await wait()
 assert.ok(!calls.some(([url])=>url.endsWith('/send')))
 q('[data-short=rescue]').click();await wait()
 assert.match(q('#failedList').textContent,/Delivery is uncertain/)
})
test('Smart folder planner previews optimized videos and covers without posting',async t=>{
 const {q,w}=await setup(t)
 q('[data-short=planner]').click();q('#bulkAccounts input').checked=true
 const requests=[]
 Object.defineProperty(q('#bulkInput'),'files',{value:[new w.File(['video'],'v.mp4')]})
 q('#makeCover').checked=true
 w.fetch=async(path,opts)=>{
 requests.push(path)
 return {ok:true,json:async()=>path.startsWith('/slots/')?{times:[Math.round(Date.now()/1000)+86400]}:({
 '/jobs':[],'/media':{id:'v.mp4',kind:'video',name:'Video'},
 '/optimize/v.mp4?platform=facebook':{id:'better.mp4',kind:'video',name:'Ready'},
 '/writer':{destinations:{facebook:{title:'Story',description:'Caption',tags:['travel']}}},
 '/creative':{files:[{id:'poster.jpg',name:'Poster',size:500,kind:'image'}]},
 '/bulk?preview=true':{valid:true}
 })[path]}
 }
 await q('#pilot').onclick({currentTarget:q('#pilot')})
 assert.ok(q('#entries video').src.endsWith('/better.mp4'))
 assert.match(q('.flowCopy').textContent,/Caption/)
 assert.ok(q('#entries a[download]').href.endsWith('/poster.jpg'))
 assert.ok(!requests.includes('/bulk'))
})

test('Post now reviews before sending and keeps custom times for ordinary scheduling', async t=>{
  const {q,enter,w}=await setup(t)
  q('[data-select=demo]').click()
  q('#postNow').click()
  assert.ok(q('#confirmPost').disabled)
  q('#review [data-close]').click()
  enter('#caption','Ready to share')
  q('[data-tab=demo]').click()
  const custom='2035-12-31T12:30'
  enter('[data-field=date]',custom)
  const requests=[]
  const fetch=w.fetch
  w.fetch=async(path,opts)=>{
    if(path!='/jobs'||opts.method!=='POST')return fetch(path,opts)
    requests.push(JSON.parse(opts.body))
    return {ok:true,json:async()=>({saved:true})}
  }
  q('#postNow').click()
  assert.match(q('#reviewList').textContent,/Now/)
  assert.equal(requests.length,0)
  q('#review [data-close]').click()
  assert.equal(q('[data-field=date]').value,custom)
  q('#save').click()
  assert.match(q('#confirmPost').textContent,/Schedule/)
  assert.doesNotMatch(q('#reviewList').textContent,/Now/)
  q('#review [data-close]').click()
  q('#postNow').click()
  q('#confirmPost').click()
  q('#confirmPost').click()
  await new Promise(resolve=>setImmediate(resolve))
  assert.equal(requests.length,1)
  assert.equal(requests[0].targets[0].when,'now')
  assert.equal(requests[0].targets[0].caption,'Ready to share')
})

test('AI feedback stays beside the triggering row across concurrent requests and retries',async t=>{
  const {q,w}=await setup(t)
  let finish
  w.fetch=async path=>{
    if(path==='/creative')return new Promise(resolve=>{finish=resolve})
    return {ok:true,json:async()=>path==='/library'?[]:{}}
  }
  q('[data-short=createTools]').click()
  await new Promise(resolve=>setImmediate(resolve))
  const cover=q('[data-make=ai_cover]'), carousel=q('[data-make=carousel]')
  const after=button=>button.closest('.line').nextElementSibling
  const request=cover.onclick()
  const done=finish
  assert.equal(after(cover).dataset.kind,'progress')
  const failed=carousel.onclick()
  finish({ok:false,json:async()=>({detail:'Check the carousel topic'})})
  await failed
  assert.equal(after(carousel).getAttribute('role'),'alert')
  done({ok:true,json:async()=>({files:[{id:'abc.jpg',name:'Cover.jpg',kind:'image'}]})})
  await request
  assert.equal(after(cover).dataset.kind,'success')
  assert.equal(after(cover).querySelector('a').getAttribute('href'),'/media/abc.jpg')
  assert.match(after(carousel).textContent,/Check the carousel/)
  const retry=cover.onclick()
  finish({ok:false,json:async()=>({detail:'Image service returned 402'})})
  await retry
  assert.equal(after(cover).dataset.kind,'error')
  assert.equal(after(cover).querySelector('a'),null)
  assert.equal(q('#activity, #notice'),null)
})

test('Composer and account errors appear beside their own controls',async t=>{
  const {q}=await setup(t)
  q('#bestSlot').click()
  assert.match(q('#bestSlot').closest('.line').nextElementSibling.textContent,/Choose accounts/)
  q('#scoreText').click()
  assert.match(q('#scoreText').closest('.row').nextElementSibling.textContent,/caption first/)
  q('[data-page=connections]').click()
  q('[data-setup=composio]').click()
  assert.match(q('#cpDetails .taskMessage').textContent,/project key/)
  assert.equal(q('#compose .taskMessage'),null)
})

for(const [platform,via] of [['youtube','direct'],['instagram','composio']]){
  test('Library cover for '+platform+' keeps the image out of post attachments',async t=>{
    const {w,q,enter}=await setup(t)
    const calls=[]
    const video={id:'a.mp4',kind:'video',name:'Video.mp4'}
    const image={id:'cover.jpg',kind:'image',name:'thumbnail.jpg',size:50000}
    w.fetch=async(path,opts)=>{
      if(opts.method==='POST') calls.push(path)
      return {ok:true,json:async()=>({
        '/accounts':{accounts:[{id:'demo',name:'Studio',label:platform,platform,via,limit:5000}]},
        '/jobs':[], '/library':[video,image],
        '/cover-copy/a.mp4?image=cover.jpg':{...video,id:'copy.mp4'}
      })[path]||{}}
    }
    await w.load()
    q('nav [data-short=createTools]').click()
    await new Promise(resolve=>setImmediate(resolve))
    q('#browseCovers').click()
    enter('#coverQuery','missing')
    assert.equal(q('[data-pick-cover]'),null)
    enter('#coverQuery','thumb')
    q('#videoSource').value=video.id
    if(platform==='instagram'){
      w.confirm=()=>false
      q('[data-pick-cover]').click()
      assert.equal(calls.length,0)
      w.confirm=()=>true
    }
    q('[data-pick-cover]').click()
    await new Promise(resolve=>setImmediate(resolve))
    assert.equal(q('#coverResult .taskMessage').dataset.kind,'success',q('#coverResult').textContent)
    const post=w.payload('demo')
    const result=q('#coverResult')
    q('#scopeAccount').onchange()
    assert.equal(q('#coverResult'),result)
    assert.equal(result.hidden,true)
    q('#videoSource').value=''
    q('[data-pick-cover]').click()
    assert.equal(q('#coverResult .taskMessage').dataset.kind,'error')
    w.go('compose')
    q('nav [data-short=createTools]').click()
    await new Promise(resolve=>setImmediate(resolve))
    assert.equal(q('#coverResult'),result)
    assert.equal(result.hidden,true)
    assert.equal(q('#coverPanel .taskMessage[data-kind=error]'),null)
    assert.equal(post.files.join(),platform==='youtube'?video.id:'copy.mp4')
    assert.equal(post.cover,platform==='youtube'?image.id:'')
    assert.equal(post.frame,platform==='youtube'?null:0)
    assert.deepEqual(calls,platform==='youtube'?[]:['/cover-copy/a.mp4?image=cover.jpg'])
  })
}
