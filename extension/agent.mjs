// Executed in the isolated world of the tab explicitly selected with activeTab.
export async function agent(action, key, text) {
  if (location.origin !== 'https://gemini.google.com' || !/^\/(u\/\d+\/)?agent(\/|$)/.test(location.pathname))
    return {error:'请在 Edge 打开 Gemini 的 Agent 页面，再点击扩展图标。'}
  const visible = el => el.getClientRects().length && getComputedStyle(el).visibility !== 'hidden'
  const buttons = () => [...document.querySelectorAll('button,[role="button"]')].filter(visible)
  const label = el => (el.getAttribute('aria-label') || el.title || el.innerText || '').trim()
  const busy = () => buttons().some(b => /^(停止(生成|回答|回复|响应|任务)?|stop( generating| response| task)?)$/i.test(label(b)))
  if (action === 'read') {
    if (busy()) return {answer:''}
    // Never return the transcript. The request mentions the delimiters in reverse order.
    const lines = document.body.innerText.split(/\r?\n/).map(line => line.trimEnd())
    const begin = `WXBEGIN${key}`, end = `WXEND${key}`
    const i = lines.lastIndexOf(begin), j = lines.indexOf(end, i + 1)
    return {answer:i >= 0 && j > i ? lines.slice(i + 1, j).join('\n').trim() : ''}
  }
  const inputs = [...document.querySelectorAll('[contenteditable="true"],textarea')].filter(visible)
  const preferred = inputs.filter(el => el.closest('rich-textarea') || /Gemini/i.test(el.getAttribute('aria-label') || el.placeholder || ''))
  const candidates = preferred.length ? preferred : inputs
  if (candidates.length !== 1) return {error:'未能唯一定位 Agent 输入框，请确认登录并关闭弹窗。'}
  const box = candidates[0]
  const value = () => (box.value ?? box.innerText).trim()
  if (value() || busy()) return {error:'Agent 有草稿或正在运行，请处理后再试。'}
  if (action === 'check') return {ok:true}
  const prompt = `请为微信返回纯文本。最终回复末尾单独一行写 WXEND${key}，开头单独一行写 WXBEGIN${key}。中间写完整答复，不要在进度消息使用这两个标记。用户消息：\n${text}`
  box.focus()
  if (!document.execCommand('insertText', false, prompt)) return {error:'无法写入 Agent 输入框。'}
  for (let i=0; i<12; i++) {
    await new Promise(r => setTimeout(r, 250))
    if (value().replace(/\s/g,'') !== prompt.replace(/\s/g,'')) return {error:'输入内容发生变化，未点击发送。'}
    const send = buttons().filter(b => !b.disabled && b.getAttribute('aria-disabled') !== 'true' && /^(发送(消息|提示|提示词|请求)?|提交|send( message| prompt)?|submit)(\s*[（(].*)?$/i.test(label(b)))
    if (send.length === 1 && !busy()) {
      send[0].click()
      return {ok:true}
    }
  }
  return {error:'找不到唯一发送按钮，请检查 Agent 页面并清理草稿。'}
}
