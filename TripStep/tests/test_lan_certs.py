import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import run


@unittest.skipUnless(shutil.which('openssl'), 'needs openssl')
class LanCertTest(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.dir)
        patcher = patch.object(run, 'CERTS', self.dir)
        patcher.start()
        self.addCleanup(patcher.stop)

    def sans(self):
        out = subprocess.run(['openssl', 'x509', '-in', str(self.dir / 'server.crt'), '-noout', '-ext', 'subjectAltName'],
                             capture_output=True, text=True, check=True).stdout
        return out

    def verify(self):
        return subprocess.run(['openssl', 'verify', '-CAfile', str(self.dir / 'ca.crt'), str(self.dir / 'server.crt')],
                              capture_output=True, text=True).returncode == 0

    def test_cert_signed_by_ca_and_covers_ip(self):
        run.ensure_certs(['192.168.1.20'])
        self.assertTrue(self.verify())
        self.assertIn('192.168.1.20', self.sans())
        self.assertIn('127.0.0.1', self.sans())

    def test_new_ip_reissues_server_cert_but_keeps_ca(self):
        run.ensure_certs(['192.168.1.20'])
        ca = (self.dir / 'ca.crt').read_bytes()
        run.ensure_certs(['10.0.0.7'])
        self.assertEqual((self.dir / 'ca.crt').read_bytes(), ca)
        self.assertIn('10.0.0.7', self.sans())
        self.assertNotIn('192.168.1.20', self.sans())
        self.assertTrue(self.verify())

    def test_same_ip_reuses_cert(self):
        run.ensure_certs(['192.168.1.20'])
        before = (self.dir / 'server.crt').read_bytes()
        run.ensure_certs(['192.168.1.20'])
        self.assertEqual((self.dir / 'server.crt').read_bytes(), before)


class LanIpTest(unittest.TestCase):
    def test_skips_loopback_and_proxy_tun(self):
        fake = 'inet 127.0.0.1/8\ninet 10.223.28.46/17\ninet 198.18.0.1/30\ninet 169.254.3.4/16\n'
        with patch.object(run.shutil, 'which', lambda c: c == 'ip'), \
             patch.object(run.subprocess, 'run', return_value=subprocess.CompletedProcess([], 0, fake, '')), \
             patch.object(run.socket, 'socket', side_effect=OSError):
            self.assertEqual(run.lan_ips(), ['10.223.28.46'])


if __name__ == '__main__':
    unittest.main()
