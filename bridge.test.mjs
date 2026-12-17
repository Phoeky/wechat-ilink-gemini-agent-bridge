import test from 'node:test'
import assert from 'node:assert/strict'
import {agent} from './extension/agent.mjs'
import {api,incoming,reply,chunks} from './extension/ilink.mjs'
import qrcode from './extension/qrcode.js'

const msg = {message_type:1,from_user_id:'a',context_token:'ctx',message_id:'1',item_list:[{type:1,text_item:{text:'绑定 abc'}}]}
test('require PIN before binding, owner after binding; ignore groups, echoes and duplicates',()=>{
  const s={seen:[]}
  assert.equal(incoming(msg,s,'wrong'),undefined)
  assert.equal(incoming(msg,s,'绑定 abc').from,'a')
  s.owner='a'
  for (const change of [{group_id:'g'},{message_type:2},{from_user_id:'b'},{context_token:''}]) assert.equal(incoming({...msg,...change},s),undefined)
  s.seen.push('1')
  assert.equal(incoming(msg,s),undefined)
})
test('Unicode chunks preserve emoji',()=>{
  const text='字'.repeat(899)+'😀🏠'
  assert.deepEqual(chunks(text),['字'.repeat(899)+'😀','🏠'])
})
test('iLink poll → owner → Agent draft → delimited answer → same context',async t=>{
  globalThis.location=new URL('https://gemini.google.com/agent')
  globalThis.getComputedStyle=()=>({visibility:'visible'})
  const visible={getClientRects:()=>[1]}
  const box={...visible,closest:()=>true,focus(){},innerText:''}
  const body={innerText:'历史私聊'}
  const button={...visible,getAttribute:()=>'发送',click(){body.innerText+='\n'+box.innerText;box.innerText=''}}
  globalThis.document={body,querySelectorAll:s=>s.startsWith('button')?[button]:[box],execCommand:(_,__,text)=>{box.innerText=text;return true}}
  const sent=[]
  t.mock.method(globalThis,'fetch',async (url,options)=>{
    if(url.endsWith('getupdates')) return new Response('{"msgs":[{"message_id":9223372036854775806}]}')
    assert.equal(options.headers.Authorization,'Bearer fake')
    sent.push(JSON.parse(options.body).msg);return new Response('{"ret":0}')
  })
  const poll=await api('getupdates','fake',{get_updates_buf:''})
  assert.equal(poll.msgs[0].message_id,'9223372036854775806')
  const item=incoming({...msg,...poll.msgs[0]},{owner:'a',seen:[]})
  assert.ok((await agent('send','abc',item.text)).ok)
  body.innerText+='\nWXENDabc'
  assert.equal((await agent('read','abc')).answer,'')
  body.innerText+='\nWXBEGINabc\n新回复\nWXENDabc'
  await reply('fake',item,(await agent('read','abc')).answer)
  assert.equal(sent[0].item_list[0].text_item.text,'新回复')
  assert.equal(sent[0].context_token,'ctx')
  assert.equal(sent[0].to_user_id,'a')
  box.innerText='草稿'; assert.ok((await agent('check')).error)
  location.pathname='/app';assert.ok((await agent('read','abc')).error)
})
test('QR code renders offline',()=>{
  const qr=qrcode(0,'M');qr.addData('https://example.org');qr.make();assert.match(qr.createDataURL(5),/^data:image\/gif/)
})
