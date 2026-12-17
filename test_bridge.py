import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import bridge
import bridge_runner


def event(mid, text='你好', who='owner'):
    return dict(message_id=mid, from_user_id=who, context_token='ctx'+str(mid),
                message_type=1, item_list=[dict(type=1, text_item=dict(text=text))])


class DriverTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name)
        self.b = bridge.Bridge(self.path)
        self.addCleanup(lambda: self.b.db.close())
        with self.b.db:
            self.b.put(owner='owner',token='fake')
        mock = patch('bridge.request', return_value={})
        self.api = mock.start()
        self.addCleanup(mock.stop)

    def test_login_pair(self):
        with self.b.db:
            self.b.put(token='',owner='')
        self.api.return_value = dict(qrcode='ticket',qrcode_img_content='https://example.com')
        self.assertTrue(Path(self.b.login()['image']).read_bytes().startswith(b'\x89PNG'))
        self.api.return_value = dict(status='confirmed',bot_token='fake')
        pin = self.b.confirm()['send']
        self.b.ingest(dict(msgs=[event(1,'wrong','other'),event(2,pin)]))
        self.assertEqual(self.b.get('owner'),'owner')
        self.assertEqual(self.b.wait()['status'],'SENT')

    def test_restart_dedupe_filter_and_chunk(self):
        batch=dict(msgs=[event(1,who='other'),dict(event(2),message_type=2),event(3),event(3),event(4)],get_updates_buf='next')
        self.b.ingest(batch)
        self.b.db.close()
        self.b=bridge.Bridge(self.path)
        self.assertEqual(self.b.get('cursor'),'next')
        job = self.b.wait()
        self.assertEqual(self.b.wait()['status'],'BUSY')
        self.assertEqual(self.b.reply(job['lease'],'好'*901)['status'],'MORE')
        self.assertEqual(self.b.wait()['status'],'SENT')
        self.assertEqual(self.api.call_args.kwargs['msg']['context_token'],'ctx3')
        self.assertEqual(self.b.status()['queue'],{'new':1})
        with self.assertRaises(bridge.Fault):
            self.b.reply(job['lease'],'重复')

    def test_uncertain(self):
        self.b.ingest(dict(msgs=[event(1)]))
        self.api.side_effect=TimeoutError()
        self.assertEqual(self.b.reply(self.b.wait()['lease'],'ok')['status'],'SEND_UNCERTAIN')
        self.assertEqual(self.b.wait()['status'],'WAIT_TIMEOUT')
        self.assertEqual(self.b.status()['queue'],{'uncertain':1})
        self.assertEqual(self.api.call_count,2)

    def test_watchdog_stop(self):
        self.assertEqual(self.b.watchdog()['status'],'TAKEOVER')
        self.assertEqual(self.b.watchdog()['status'],'RECENT')
        self.api.return_value=dict(msgs=[event(1,'/stop')])
        self.assertEqual(self.b.wait()['status'],'MORE')
        self.assertEqual(self.b.wait()['status'],'STOPPED')
        self.assertEqual(self.b.watchdog()['status'],'INACTIVE')
        self.assertFalse(self.b.resume()['stopped'])

    def test_recovery(self):
        self.b.ingest(dict(msgs=[event(1)]))
        old=self.b.wait()
        with patch('bridge.time.time',return_value=10**10):
            self.assertTrue(self.b.wait()['recovered'])
        with self.assertRaises(bridge.Fault):
            self.b.reply(old['lease'],'late')

    def test_day_of_idle_polls(self):
        self.b.db.execute('PRAGMA synchronous=OFF')  # disposable simulation only
        with patch('bridge.time.sleep'), patch('bridge.time.time',side_effect=[1700000000+i*35 for i in range(2469)]):
            for _ in range(2469):
                self.assertEqual(self.b.wait()['status'],'WAIT_TIMEOUT')
        self.assertEqual(self.api.call_count,2469)

    def test_fixed_runner_invokes_only_one_wait_and_rejects_arguments(self):
        with patch('bridge_runner.sys.argv', ['bridge_runner.py']), \
             patch('bridge_runner.subprocess.run') as run:
            run.return_value.returncode = 0
            self.assertEqual(bridge_runner.main(), 0)
            args, kwargs = run.call_args
            self.assertEqual(args[0][-2:], [str(Path(bridge_runner.__file__).resolve().parent / 'bridge.py'), 'wait'])
            self.assertEqual(kwargs['cwd'], Path(bridge_runner.__file__).resolve().parent)

        with patch('bridge_runner.sys.argv', ['bridge_runner.py', 'arbitrary']), \
             patch('bridge_runner.subprocess.run') as run:
            self.assertEqual(bridge_runner.main(), 2)
            run.assert_not_called()


if __name__=='__main__':
    unittest.main()
