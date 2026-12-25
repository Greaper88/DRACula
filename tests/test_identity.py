# Copyright 2026 DRACula contributors
# SPDX-License-Identifier: Apache-2.0
import hashlib
import io
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

from dracula.identity import Identity, IdentityError, service_tag
from dracula.ipmi import IpmiAdapter, IpmiError, TRANSPORTS
from dracula.kvm_runtime import viewer_environment
from dracula.management import ManagementSession
from dracula.manager_bridge import desktop_login
from dracula.stdlib_http import PinnedConnection


PIN = hashlib.sha256(b'certificate').hexdigest()
PROFILE = {'fingerprint': PIN, 'tag': 'TEST100'}
HOST = '192.0.2.70'


def sysinfo(tag):
    return ('<drac><object name="managedsystem"><object name="system">'
            '<property name="ServiceTag"><value>'+tag+'</value></property>'
            '</object></object></drac>').encode()


class IdentityTests(unittest.TestCase):
    def test_tls_socket_checks_before_headers_cookie_or_password(self):
        for saved in (None, PROFILE):
            conn = PinnedConnection(HOST)
            conn.identity = Identity(saved)
            sock = Mock()
            sock.getpeercert.return_value = b'replacement'
            with patch('http.client.HTTPSConnection.connect', lambda client: setattr(client, 'sock', sock)):
                with self.assertRaises(IdentityError):
                    conn.request('POST', '/login', b'password=synthetic', {'Cookie': 'synthetic'})
            sock.getpeercert.assert_called_once_with(binary_form=True)
            sock.sendall.assert_not_called()
            sock.close.assert_called_once()

    def test_continuity_and_tag_normalization(self):
        identity = Identity(PROFILE)
        identity.check_peer(b'certificate')
        identity.observe(sysinfo(' test100 '))
        self.assertEqual(identity.record(), PROFILE)
        for value in (b'<drac><LOGIN/></drac>', b'<drac/>', sysinfo(''),
                      sysinfo('BAD TAG'), sysinfo('NEW123'), sysinfo('TEST100').replace(
                          b'</property>', b'</property><ServiceTag>OTHER</ServiceTag>')):
            identity = Identity(PROFILE)
            with self.assertRaises(IdentityError):
                identity.observe(value)
            with self.assertRaises(IdentityError):
                identity.check_peer(b'certificate')
        self.assertEqual(service_tag(b'<drac><other><ServiceTag>FAKE</ServiceTag></other></drac>'),'')

    def test_reauthentication_cannot_replace_first_observation(self):
        identity = Identity(approved=PROFILE)
        identity.observe(sysinfo('TEST100'))
        with self.assertRaises(IdentityError):
            identity.observe(sysinfo('OTHER'))

    def test_desktop_review_requires_both_decisions_and_blocks_fallback(self):
        attempts=[]
        def exchange(device,path,data=None):
            device.identity.check_peer(b'renewed')
            if path.endswith('login'):attempts.append(path)
            return sysinfo('NEW123')
        with tempfile.TemporaryDirectory() as directory, patch('dracula.stdlib_http.exchange',exchange), \
                patch('dracula.manager_bridge.emit') as emit, patch('dracula.management.IpmiAdapter') as ipmi, \
                patch('sys.stdin',io.StringIO('TRUST\nTRUST\n')):
            device,session=desktop_login(HOST,'user','synthetic',PROFILE,Path(directory))
            try:
                reviews=[c.args for c in emit.call_args_list if c.args[0]=='TRUST']
                self.assertEqual([r[1] for r in reviews],['certificate','service-tag'])
                self.assertEqual(len(attempts),2)
                self.assertEqual(device.identity.record()['tag'],'NEW123')
                self.assertEqual(PROFILE['tag'],'TEST100')
                self.assertNotIn('synthetic',(Path(directory)/'activity.jsonl').read_text())
                ipmi.return_value.probe.assert_not_called()
            finally:session.close()

    def test_desktop_cancel_sends_nothing(self):
        with tempfile.TemporaryDirectory() as directory, patch('dracula.stdlib_http.exchange',
                side_effect=lambda d,*args:d.identity.check_peer(b'other')) as exchange, \
                patch('dracula.manager_bridge.emit'),patch('sys.stdin',io.StringIO('CANCEL\n')), \
                patch('dracula.management.IpmiAdapter') as ipmi:
            with self.assertRaisesRegex(RuntimeError,'cancelled'):
                desktop_login(HOST,'user','synthetic',PROFILE,Path(directory))
            self.assertEqual(exchange.call_count,1)
            ipmi.return_value.probe.assert_not_called()

    def test_page_and_power_fail_closed_on_mismatch(self):
        device=Mock(host=HOST)
        device.request.side_effect=IdentityError('certificate')
        with patch('dracula.management.IpmiAdapter') as ipmi:
            session=ManagementSession(device,'user','synthetic')
            try:
                for key in ('overview','power','services'):
                    with self.assertRaises(IdentityError):session.page(key)
                ipmi.return_value.page.assert_not_called()
                ipmi.return_value.power_status.assert_not_called()
            finally:session.close()

    def test_ipmi_only_never_attempts_drac_login(self):
        device=Mock(host=HOST)
        with patch('dracula.management.IpmiAdapter') as ipmi:
            session=ManagementSession(device,'user','synthetic',policy='strict',ipmi_only=True)
            device.login.assert_not_called()
            ipmi.assert_called_once_with(HOST,'user','synthetic','strict')
            ipmi.return_value.probe.assert_called_once()
            session.close()

    def test_transport_policy_limits_probe_sol_and_execution(self):
        for policy,count in [('strict',1),('encrypted',2),('legacy',3)]:
            adapter=IpmiAdapter(HOST,'user','synthetic',policy)
            with patch('dracula.ipmi.shutil.which',return_value='/synthetic/ipmitool'), \
                    patch.object(adapter,'_run',side_effect=IpmiError()) as run:
                with self.assertRaises(IpmiError):adapter.probe()
                self.assertEqual(set(c.args[1] for c in run.call_args_list),set(TRANSPORTS[:count]))
                run.reset_mock()
                self.assertIsNone(adapter.sol_access())
                self.assertEqual(set(c.args[1] for c in run.call_args_list),set(TRANSPORTS[:min(count,2)]))
                if policy!='legacy':
                    with self.assertRaises(IpmiError):adapter.command([],TRANSPORTS[-1])

    def test_worker_denies_other_private_files_and_environment(self):
        from dracula.viewer_sandbox import require_landlock
        try:require_landlock()
        except RuntimeError:self.skipTest('Landlock ABI 3 unavailable')
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp)
            work=root/'work'
            work.mkdir()
            (root/'key').write_bytes(b'test')
            (root/'other').write_bytes(b'test')
            script="""
from dracula.viewer_sandbox import restrict
from pathlib import Path
import sys
root=Path(sys.argv[1])
restrict([], [root/'work'], sys.executable)
(root/'work/session').write_bytes(b'test')
for path in [root/'key',root/'other']:
    try:path.read_bytes()
    except PermissionError:continue
    raise AssertionError('Private file accessible')
"""
            subprocess.run([sys.executable,'-c',script,temp],check=True)
            self.assertEqual((work/'session').read_bytes(),b'test')
            self.assertNotIn('SECRET',viewer_environment({'SECRET':'hidden'},root))

    def test_different_tag_stops_power_even_after_confirmation(self):
        from dracula.power import Drac5Power, PowerController
        device=Mock(host=HOST)
        device.request.return_value=b'<drac><privilege servercontrol="1"/><PowerStatus>OFF</PowerStatus></drac>'
        ipmi=Mock()
        ipmi.power_status.return_value=('OFF',True)
        power=PowerController(HOST,Drac5Power(device),ipmi)
        plan=power.review('on',power.status()['revision'],'owner')
        device.verify_identity.side_effect=IdentityError('service-tag',PIN,'DIFFERENT')
        with self.assertRaises(IdentityError):power.confirm(plan['token'],'owner',True)
        device._exchange.assert_not_called()
        ipmi.submit_power.assert_not_called()
