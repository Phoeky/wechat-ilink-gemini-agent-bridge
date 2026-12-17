// Wire format adapted from gfydfhcf/wechat-ilink-muse-bridge, ilink.py (MIT).
export async function api(path, token, body) {
  const headers = {'Content-Type':'application/json', AuthorizationType:'ilink_bot_token',
    'X-WECHAT-UIN': btoa(String(crypto.getRandomValues(new Uint32Array(1))[0]))}
  if (token) headers.Authorization = `Bearer ${token}`
  const res = await fetch('https://ilinkai.weixin.qq.com/ilink/bot/' + path, {
    method:body ? 'POST' : 'GET', headers, credentials:'omit', redirect:'error', cache:'no-store',
    signal:AbortSignal.timeout(45000),
    body:body && JSON.stringify({...body,base_info:{channel_version:'2.4.10'}})
  })
  if (!res.ok) throw Error(`微信 HTTP ${res.status}`)
  const data = JSON.parse(await res.text(), (key,value,ctx) =>
    key === 'message_id' && typeof value === 'number' ? ctx?.source ?? String(value) : value)
  for (const code of [data.code,data.ret,data.errcode]) {
    if (Number(code)) throw Error(Number(code) === -14 ? '微信登录已失效，请解除本地绑定并重新扫码。' : `微信接口错误 ${Number(code)}`)
  }
  return data
}

export function incoming(m, state, pin) {
  if (m.message_type !== 1 || !m.from_user_id || !m.context_token || m.group_id || m.room_id) return
  if (state.owner && m.from_user_id !== state.owner) return
  const text = (m.item_list || []).filter(i => i.type === 1).map(i => i.text_item?.text).join('\n').trim()
  if (!state.owner && (!pin || text !== pin)) return
  const id = String(m.message_id || m.client_id || m.context_token)
  if (state.seen.includes(id)) return
  return {id,text,from:m.from_user_id,context:m.context_token}
}

export function chunks(text) {
  const chars = Array.from(text), parts = []
  for (let i=0;i<chars.length;i+=900) parts.push(chars.slice(i,i+900).join(''))
  return parts
}

export async function reply(token, item, text) {
  for (const part of chunks(text)) {
    await api('sendmessage',token,{msg:{from_user_id:'',to_user_id:item.from,
      context_token:item.context,client_id:`gemini-${crypto.randomUUID()}`,
      message_type:2,message_state:2,item_list:[{type:1,text_item:{text:part}}]}})
  }
}
