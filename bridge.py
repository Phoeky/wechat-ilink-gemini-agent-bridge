"""Foreground Gemini driver. iLink wire format adapted from gfydfhcf/ilink.py (MIT)."""
import argparse
import base64
import contextlib
import json
import os
from pathlib import Path
import secrets
import sqlite3
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

ROOT = Path(os.environ.get('GEMINI_WECHAT_HOME', Path.home() / '.gemini-wechat'))
API = 'https://ilinkai.weixin.qq.com/ilink/bot/'


class Fault(Exception):
    pass


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def request(path, token=None, **body):
    headers = {'Content-Type': 'application/json', 'AuthorizationType': 'ilink_bot_token',
               'X-WECHAT-UIN': base64.b64encode(str(secrets.randbits(32)).encode()).decode()}
    payload = None
    if token:
        headers['Authorization'] = 'Bearer ' + token
        payload = json.dumps(dict(body, base_info={'channel_version': '2.4.10'})).encode()
    req = urllib.request.Request(API + path, payload, headers)
    try:
        with urllib.request.build_opener(NoRedirect).open(req, timeout=42) as response:
            data = json.load(response)
    except urllib.error.HTTPError as exc:
        if exc.code in (401, 403):
            raise Fault('AUTH_REQUIRED') from None
        raise Fault('NETWORK_RETRY' if exc.code >= 500 or exc.code == 429 else f'HTTP_{exc.code}') from None
    for name in ('code', 'ret', 'errcode'):
        code = int(data.get(name) or 0)
        if code:
            raise Fault('AUTH_REQUIRED' if code == -14 else f'ILINK_ERROR_{code}')
    return data


def render(src, path):
    if src.startswith('data:image/png;base64,'):
        path.write_bytes(base64.b64decode(src.split(',', 1)[1], validate=True))
    elif src.startswith(('http://', 'https://')):
        sys.path.insert(0, str(Path(__file__).resolve().parent / '.deps'))
        import qrcode
        from qrcode.image.pure import PyPNGImage
        with path.open('wb') as output:
            qrcode.make(src, image_factory=PyPNGImage).save(output)
    else:
        raise Fault('INVALID_QR')


class Bridge:
    def __init__(self, root):
        self.qr = root / 'login.png'
        self.db = sqlite3.connect(root / 'bridge.db', timeout=2)
        self.db.executescript('''
            CREATE TABLE IF NOT EXISTS settings(k TEXT PRIMARY KEY, v TEXT);
            CREATE TABLE IF NOT EXISTS inbox(
                id TEXT PRIMARY KEY, ctx TEXT, text TEXT, state TEXT DEFAULT 'new',
                lease TEXT, until INTEGER, answer TEXT, offset INTEGER DEFAULT 0);
        ''')

    def get(self, key, default=''):
        row = self.db.execute('SELECT v FROM settings WHERE k=?', (key,)).fetchone()
        return row[0] if row else default

    def put(self, **values):
        self.db.executemany('INSERT OR REPLACE INTO settings VALUES (?,?)', values.items())

    def reauth(self):
        return self.login(replace=True)

    def login(self, replace=False):
        if self.get('token') and not replace:
            raise Fault('ALREADY_LOGGED_IN')
        data = request('get_bot_qrcode?bot_type=3')
        render(data['qrcode_img_content'], self.qr)
        with self.db:
            self.put(ticket=data['qrcode'])
        return dict(status='SCAN', image=str(self.qr))

    def confirm(self):
        ticket = self.get('ticket')
        if not ticket:
            raise Fault('LOGIN_REQUIRED')
        data = request('get_qrcode_status?' + urllib.parse.urlencode({'qrcode': ticket}))
        if data.get('status') == 'expired':
            self.qr.unlink(missing_ok=True)
            raise Fault('QR_EXPIRED')
        if data.get('status') in ('wait', 'scaned', 'scanned'):
            time.sleep(1)
            return dict(status='WAIT_SCAN')
        if not data.get('bot_token') or data.get('status') not in ('confirmed', 'binded'):
            raise Fault('PHONE_VERIFICATION_REQUIRED')
        with self.db:
            self.db.execute('DELETE FROM inbox')
            self.put(token=data['bot_token'], ticket='', owner='', cursor='', paused='0', pin='', expires='0')
        self.qr.unlink(missing_ok=True)
        return self.pair()

    def pair(self):
        if not self.get('token') or self.get('owner'):
            raise Fault('CHECK_BINDING')
        pin = '绑定 ' + secrets.token_hex(6)
        with self.db:
            self.put(pin=pin, expires=str(time.time()+300))
        return dict(status='PAIR', send=pin, seconds=300)

    def ingest(self, batch):
        # Persist cursor and all accepted messages together, including multi-message batches.
        with self.db:
            for m in batch.get('msgs') or []:
                sender, ctx = m.get('from_user_id'), m.get('context_token')
                if (m.get('message_type') != 1 or not sender or not ctx or m.get('group_id')
                        or m.get('room_id') or m.get('message_id') is None):
                    continue
                text = '\n'.join(i.get('text_item', {}).get('text', '') for i in m.get('item_list') or []
                                 if i.get('type') == 1).strip()
                if not self.get('owner'):
                    if not text or text != self.get('pin') or time.time() >= float(self.get('expires','0')):
                        continue
                    self.put(owner=sender, pin='', expires='0')
                    text = '/ping'
                if sender == self.get('owner'):
                    self.db.execute('INSERT OR IGNORE INTO inbox(id,ctx,text) VALUES(?,?,?)',
                                    (str(m['message_id']), ctx, text))
            self.put(cursor=batch.get('get_updates_buf') or self.get('cursor'))

    def next(self, after_poll=False):
        row = self.db.execute("SELECT id,text,state,until FROM inbox WHERE state IN ('new','claimed','ready') ORDER BY rowid LIMIT 1").fetchone()
        if not row:
            return None
        mid, text, state, until = row
        if state == 'ready':
            return dict(status='MORE') if after_poll else self.send(mid)
        if state == 'claimed' and until > time.time():
            return dict(status='BUSY', retry_after=int(until-time.time())+1)
        lease = secrets.token_hex(12)
        with self.db:
            self.db.execute("UPDATE inbox SET state='claimed',lease=?,until=? WHERE id=?",
                            (lease, time.time()+600, mid))
        if text.lower() in ('/ping','/stop') or not text:
            answer = {'/ping':'Gemini 微信值守已连接。', '/stop':'已停止值守，请从 Gemini 主对话恢复。'}.get(text.lower(),'目前只支持文字。')
            self.stage(lease, answer)
            return dict(status='MORE') if after_poll else self.send(mid)
        return dict(status='MESSAGE', lease=lease, text=text, recovered=state=='claimed')

    def wait(self):
        if not self.get('token'):
            raise Fault('LOGIN_REQUIRED')
        if self.get('paused') == '1':
            return dict(status='STOPPED')
        if not self.get('owner') and time.time() >= float(self.get('expires','0')):
            raise Fault('PAIR_EXPIRED')
        with self.db:
            self.put(heartbeat=str(int(time.time())))
        result = self.next()
        if result:
            return result
        started = time.monotonic()
        try:
            batch = request('getupdates', self.get('token'), get_updates_buf=self.get('cursor'))
        except TimeoutError:
            return dict(status='WAIT_TIMEOUT')
        self.ingest(batch)
        result = self.next(after_poll=True)
        if result:
            return result
        time.sleep(max(0, 2 - (time.monotonic() - started)))
        return dict(status='WAIT_TIMEOUT')

    def reply(self, lease, answer):
        return self.send(self.stage(lease, answer))

    def stage(self, lease, answer):
        row = self.db.execute("SELECT id FROM inbox WHERE state='claimed' AND lease=?", (lease,)).fetchone()
        if not row or not answer.strip():
            raise Fault('INVALID_LEASE_OR_EMPTY')
        with self.db:
            self.db.execute("UPDATE inbox SET state='ready',answer=?,lease=NULL WHERE id=?", (answer,row[0]))
        return row[0]

    def send(self, mid):
        ctx, answer, offset, text = self.db.execute("SELECT ctx,answer,offset,text FROM inbox WHERE id=? AND state='ready'", (mid,)).fetchone()
        part = answer[offset:offset+900]
        stop = text.lower() == '/stop'
        # Mark uncertain BEFORE network I/O. Never automatically repeat an ambiguous send.
        with self.db:
            self.db.execute("UPDATE inbox SET state='uncertain' WHERE id=?", (mid,))
            if stop:
                self.put(paused='1')
        msg = dict(from_user_id='', to_user_id=self.get('owner'), context_token=ctx,
                   message_type=2, message_state=2, client_id='gemini-'+secrets.token_hex(16),
                   item_list=[dict(type=1,text_item=dict(text=part))])
        try:
            request('sendmessage',self.get('token'),msg=msg)
        except (OSError, ValueError, Fault):
            return dict(status='SEND_UNCERTAIN', id=mid)
        offset += len(part)
        with self.db:
            if offset < len(answer):
                self.db.execute("UPDATE inbox SET state='ready',offset=? WHERE id=?",(offset,mid))
                return dict(status='MORE')
            self.db.execute("UPDATE inbox SET state='done',text=NULL,ctx=NULL,answer=NULL WHERE id=?", (mid,))
        return dict(status='STOPPED' if stop else 'SENT')

    def status(self):
        return dict(status='STATUS', logged_in=bool(self.get('token')), bound=bool(self.get('owner')),
                    stopped=self.get('paused')=='1', last_wait=int(self.get('heartbeat','0')),
                    queue=dict(self.db.execute("SELECT state,count(*) FROM inbox WHERE state!='done' GROUP BY state")))

    def watchdog(self):
        info = self.status()
        if info['stopped'] or not info['bound'] or not info['logged_in']:
            return dict(status='INACTIVE')
        if time.time() - info['last_wait'] < 180:
            return dict(status='RECENT')
        with self.db:
            self.put(heartbeat=str(int(time.time())))
        return dict(status='TAKEOVER')

    def stop(self):
        with self.db:
            self.put(paused='1')
        return dict(status='STOPPED')

    def resume(self):
        with self.db:
            self.put(paused='0')
        return self.status()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('command',choices=['login','reauth','watchdog','confirm','pair','wait','reply','status','stop','resume'])
    args = parser.parse_args()
    os.umask(0o077)
    ROOT.mkdir(mode=0o700, parents=True, exist_ok=True)
    with (ROOT/'driver.lock').open('a') as lock:
        if os.name == 'posix':
            import fcntl
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        bridge = Bridge(ROOT)
        with contextlib.closing(bridge.db):
            if args.command == 'reply':
                obj = json.load(sys.stdin)
                return bridge.reply(obj['lease'],obj['text'])
            return getattr(bridge,args.command)()


if __name__ == '__main__':
    try:
        result = main()
    except BlockingIOError:
        result = dict(status='BUSY')
    except Fault as exc:
        result = dict(status=str(exc))
    except (urllib.error.URLError, TimeoutError, ConnectionError):
        result = dict(status='NETWORK_RETRY')
    except Exception as exc:
        result = dict(status='ERROR',kind=type(exc).__name__)
    print(json.dumps(result,ensure_ascii=False))
