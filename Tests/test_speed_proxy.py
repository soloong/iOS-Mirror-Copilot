import socket
import unittest

import speed_proxy as speed


class SpeedTests(unittest.TestCase):
    def test_scope_and_shutdown(self):
        ip = '127.0.0.1'
        options = dict(down_kbps=512, up_kbps=1024, seconds=20, delay_ms=0)
        with socket.socket() as first:
            first.bind((ip, 0))
            port = first.getsockname()[1]
        proxy = speed.Speed(port)
        allowed = True
        with self.assertRaises(ValueError):
            proxy.start('0.0.0.0', ip, options, lambda: allowed)
        with self.assertRaises(PermissionError):
            proxy.start(ip, ip, options, lambda: False)
        with self.assertRaises(PermissionError):
            proxy.call('speed_set',options)
        start = proxy.start(ip, ip, options, lambda: allowed)
        key = dict(run_id=start['run_id'])
        try:
            with self.assertRaises(PermissionError):
                proxy.call('speed_release',dict(run_id='stale'))
            with self.assertRaises(ValueError):
                proxy.call('speed_set',dict(options,**key,seconds=901))
            self.assertEqual(proxy.call('speed_release',key)['up_kbps'],0)
            self.assertEqual(proxy.call('speed_set',dict(options,**key))['up_kbps'],1024)
            with socket.create_connection((ip,port),timeout=2) as client:
                allowed = False
                self.assertFalse(proxy.call('speed_status',{})['active'])
                self.assertEqual(client.recv(1),b'')
        finally:
            allowed = False
            proxy.thread.join(2)
        self.assertFalse(proxy.thread.is_alive())
        self.assertFalse(proxy.valid())

    def test_limits(self):
        for key, value in [('up_kbps',False),('down_kbps',-1),('seconds',0),('delay_ms',5001)]:
            args = dict(down_kbps=512,up_kbps=512,seconds=120,delay_ms=0)
            args[key] = value
            with self.assertRaises(ValueError):
                speed.settings(args)
