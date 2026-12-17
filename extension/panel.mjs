import {api, incoming, reply} from './ilink.mjs'
import {agent} from './agent.mjs'

const el = id => document.getElementById(id)
const show = msg => el('state').textContent = msg
const sleep = ms => new Promise(r => setTimeout(r,ms))
const tabId = Number(location.hash.slice(1))
const storage = chrome.storage.local
const save = state => storage.set({state})
const nonce = () => crypto.randomUUID().replaceAll('-','').slice(0,12)

async function page(...args) {
  const [frame] = await chrome.scripting.executeScript({target:{tabId},func:agent,args})
    .catch(() => {throw Error('无法连接 Agent。请在原 Agent 标签页重新点击扩展。')})
  if (!frame?.result || frame.result.error) throw Error(frame?.result?.error || 'Agent 页面未响应。')
  return frame.result
}

async function ask(text) {
  const key = nonce()
  await page('send',key,text)
  const until = Date.now()+15*60*1000
  let last = ''
  while (Date.now()<until) {
    await sleep(1800)
    const {answer} = await page('read',key)
    if (answer && answer === last) return answer
    last = answer
  }
  throw Error('15 分钟内未取得完整回复，请查看 Agent 页。任务可能仍在运行。')
}

async function login() {
  show('正在申请微信登录码…')
  const {qrcode:ticket,qrcode_img_content:src} = await api('get_bot_qrcode?bot_type=3')
  if (!ticket || !src) throw Error('微信没有返回登录二维码。')
  if (/^data:image\/(png|jpeg|gif);base64,/.test(src)) el('qr').src = src
  else {
    const qr = globalThis.qrcode(0,'M')
    qr.addData(src); qr.make(); el('qr').src = qr.createDataURL(5)
  }
  show('请用手机微信扫码，并在手机上确认连接 ClawBot。')
  for (;;) {
    await sleep(1200)
    const data = await api('get_qrcode_status?qrcode='+encodeURIComponent(ticket))
    if (data.bot_token && ['confirmed','binded'].includes(data.status)) {
      el('qr').removeAttribute('src')
      const state = {token:data.bot_token,buf:'',seen:[],owner:'',paused:false}
      await save(state)
      return state
    }
    if (data.status === 'expired') throw Error('二维码过期，请重新开始连接。')
    if (data.status === 'scaned' || data.status === 'scanned') show('已扫码，请在手机上确认。')
    else if (data.status !== 'wait') throw Error('微信要求额外验证或绑定未完成，请在手机上检查后重试。')
  }
}

async function run(lock) {
  if (!lock) throw Error('另一个桥接页正在运行，请先在该页停止。')
  await page('check')
  const state = (await storage.get('state')).state || await login()
  const pin = '绑定 '+nonce()
  const expires = Date.now()+300000
  let failures = 0, count = 0
  while (true) {
    if (!state.owner && Date.now()>expires) throw Error('配对码过期，请重新开始连接。')
    el('pair').textContent = state.owner ? '' : pin
    show(!state.owner ? '请在 5 分钟内向微信 ClawBot 发送下方完整文字（不要分享）：' :
      `${state.paused ? '已暂停转发' : '正在监听微信'} · 本次已回复 ${count} 条`)
    let batch
    try {
      batch = await api('getupdates',state.token,{get_updates_buf:state.buf})
      failures = 0
    } catch (e) {
      if (++failures>5 || e.message.includes('失效')) throw e
      show('微信连接中断，稍后重试…'); await sleep(2000*failures); continue
    }
    for (const m of batch.msgs || []) {
      const item = incoming(m,state,Date.now()<expires ? pin : '')
      if (!item) continue
      const binding = !state.owner
      state.owner = item.from
      state.seen = [...state.seen.slice(-511),item.id]
      const cmd = item.text.toLowerCase()
      if (cmd === '/pause') state.paused = true
      if (cmd === '/resume') state.paused = false
      // Record before side effects: never automatically replay a possibly executed Agent task.
      await save(state)
      let result
      if (binding) result = '已绑定 Gemini Agent。发送 /ping 检查连接，或直接发送文字。'
      else if (cmd === '/pause' || cmd === '/resume') result = state.paused ? '已暂停' : '已恢复'
      else if (cmd === '/ping') {
        try {await page('check'); result='Gemini Agent 输入框就绪'} catch(e) {result=e.message}
      } else if (state.paused) result = '已暂停，发送 /resume 恢复。'
      else if (!item.text) result = '目前只支持文字。'
      else {
        show('等待 Gemini Agent 回复…')
        try {result = await ask(item.text)} catch(e) {
          await reply(state.token,item,'桥接已停止：'+e.message)
          throw e
        }
      }
      await reply(state.token,item,result)
      count++
    }
    state.buf = batch.get_updates_buf || state.buf
    await save(state)
    if (!batch.msgs?.length) await sleep(800)
  }
}

el('stop').onclick = () => location.reload()
el('reset').onclick = () => navigator.locks.request('bridge',{ifAvailable:true},async lock => {
  if (!lock) return show('请先停止正在运行的桥接，再解除绑定。')
  if (confirm('清除本地微信登录、配对和消息游标？')) {await storage.clear(); location.reload()}
})
el('start').onclick = async () => {
  el('start').disabled = true
  try {await navigator.locks.request('bridge',{ifAvailable:true},run)}
  catch(e) {show('未运行 · '+e.message)}
  finally {el('start').disabled=false; el('qr').removeAttribute('src'); el('pair').textContent=''}
}
await storage.setAccessLevel({accessLevel:'TRUSTED_CONTEXTS'})
try {
  await page('check')
  show('已找到 Agent 输入框。点击开始连接后才会接收微信消息。')
  el('start').disabled=false
} catch(e) {show(e.message)}
