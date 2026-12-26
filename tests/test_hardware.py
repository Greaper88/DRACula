# Copyright 2026 DRACula contributors
# SPDX-License-Identifier: Apache-2.0
"""Synthetic management data only. No IPMI helper or device needed."""
from dataclasses import asdict
import json
import unittest
from unittest.mock import Mock, patch

from dracula.hardware import SensorHistory, inventory, parse_sdr, parse_sensors
from dracula.ipmi import IpmiAdapter, IpmiError, SDR, SENSORS, TRANSPORTS
from dracula.management import ManagementSession

HOST = '192.0.2.17'
SDR_TEXT = """Inlet | 04h | ok | 7.1 | 24 degrees C
Cooling | 05h | lnr | 7.1 | 400 RPM
Cooling | 06h | ns | 7.2 | No Reading
Power | 07h | unc | 7.1 | 120 Watts
Battery | 08h | ok | 7.1 | Present
Locator | 09h | ns | 3.1 | Logical FRU @08h
"""
DETAILS = """Inlet|24.000|degrees C|ok|na|na|0|60|70|80
Cooling|400|RPM|nr|450|550|700|na|na|na
Cooling|na|RPM|na|200|300|400|na|na|na
Power|120|Watts|nc|na|na|na|110|150|180
Battery|0x0|discrete|0x0180|na|na|na|na|na|na
"""
FRU = """FRU Device Description : Slot A (ID 0)
 Board Product : Example
 Board Serial : TEST-1
 Password : do-not-emit
FRU Device Description : Empty slot (ID 1)
 Device not present
FRU Device Description : Slot B (ID 2)
 Product Serial : TEST-2
"""
CHASSIS = 'System Power : on\nPower Overload : false\nSession ID : do-not-emit'


def adapter(commands):
    a = IpmiAdapter(HOST, 'user', 'synthetic')
    a.transport = TRANSPORTS[0]
    a.privilege = 'USER'
    def read(cmd, *args):
        if cmd not in commands:
            raise IpmiError('do-not-emit')
        return commands[cmd]
    a._run = Mock(side_effect=read)
    return a


class HardwareTests(unittest.TestCase):
    def test_read_only_limits_states_and_distinct_duplicate_headers(self):
        a = adapter({SDR: SDR_TEXT, SENSORS: DETAILS})
        rows, errors = a.page('hardware')
        self.assertFalse(errors)
        self.assertEqual(len(rows), 5)
        self.assertEqual([r.sensor['level'] for r in rows], ['critical','warning','ok','ok','unavailable'])
        self.assertTrue(all(r.changeability=='read-only' and not r.edit for r in rows))
        self.assertNotEqual(rows[0].field, rows[-1].field)
        self.assertEqual(rows[0].sensor['limits'][0], 'Lower non-recoverable 450 RPM')
        self.assertEqual(rows[-1].sensor['limits'][0], 'Lower non-recoverable 200 RPM')
        self.assertEqual(rows[-1].sensor['history'], [])
        self.assertIn('24 °C', [r.value for r in rows])
        self.assertIn('Present', [r.value for r in rows])
        self.assertFalse(any('PWM' in str(r) for r in rows))

    def test_no_cross_matching_incomplete_duplicate_limits(self):
        a = adapter({SDR: SDR_TEXT, SENSORS: DETAILS.replace('Cooling|400', 'Spare|400')})
        rows, _ = a.page('hardware')
        self.assertFalse(any(r.sensor['limits'] for r in rows if 'Cooling' in r.field))

    def test_threshold_cache_and_bounded_per_connection_history(self):
        commands = {SDR: SDR_TEXT, SENSORS: DETAILS}
        a = adapter(commands)
        for i in range(33):
            commands[SDR] = SDR_TEXT.replace('400 RPM',f'{i} RPM')
            rows, _ = a.page('hardware')
        self.assertEqual(rows[0].sensor['history'],list(range(3,33)))
        self.assertEqual([c.args[0] for c in a._run.call_args_list].count(SENSORS),1)
        commands[SDR] = SDR_TEXT.replace('400 RPM','No Reading')
        a.page('hardware')
        commands[SDR] = SDR_TEXT
        self.assertEqual(a.page('hardware')[0][0].sensor['history'],[400])
        commands[SDR] = SDR_TEXT.replace('400 RPM','7 Volts')
        row = a.page('hardware')[0][0]
        self.assertEqual(row.sensor['history'],[7])
        self.assertFalse(row.sensor['limits'])
        commands[SDR] = SDR_TEXT.replace('05h','21h')
        self.assertEqual(a.page('hardware')[0][0].sensor['history'],[400])
        self.assertEqual([c.args[0] for c in a._run.call_args_list].count(SENSORS),2)
        a.close()
        self.assertFalse(a.sensors.history)
        self.assertFalse(a.sensors.limits)

    def test_discrete_fallback_faults_and_no_stale_rows(self):
        commands = {SENSORS: DETAILS}
        a = adapter(commands)
        rows, errors = a.page('hardware')
        self.assertTrue(errors)
        self.assertEqual(rows[0].sensor['label'],'Non-recoverable')
        battery = next(r for r in rows if r.field=='Battery')
        self.assertEqual(battery.sensor['level'],'unknown')
        self.assertIsNone(battery.sensor['value'])
        commands.clear()
        rows, errors = a.page('hardware')
        self.assertFalse(rows)
        self.assertTrue(errors)
        self.assertNotIn('do-not-emit',str(errors))
        self.assertFalse(a.sensors.history)

    def test_reject_invalid_nonfinite_and_oversized_sensor_lists(self):
        self.assertFalse(parse_sdr('Token|01h|ok|7.1|test\nInvalid|no|ok|7.2|test'))
        samples = parse_sensors('Bad|NaN|Volts|na|inf|nan|na|na|na|na\n'*1200)
        self.assertEqual(len(samples),1024)
        row = SensorHistory().rows(samples[:1])[0]
        self.assertIsNone(row.sensor['value'])
        json.dumps(asdict(row),allow_nan=False)

    def test_only_reported_inventory_and_chassis_fields(self):
        self.assertEqual([r.value for r in inventory(FRU,fru=True)],['Example','TEST-1','TEST-2'])
        self.assertIn('Slot B',inventory(FRU,fru=True)[-1].group)
        self.assertEqual([r.value for r in inventory(CHASSIS)],['On','False'])
        self.assertFalse(inventory('FRU Device Description : empty\nUnknown FRU header',fru=True))

    def test_sparse_ipmi_only_does_not_warn_or_offer_drac_pages(self):
        a = adapter({('chassis','status'): CHASSIS, ('mc','info'): 'IPMI Version : 2.0',
                     ('chassis','power','status'):'Chassis Power is on'})
        device = Mock(host=HOST)
        with patch('dracula.management.IpmiAdapter',return_value=a):
            m = ManagementSession(device,'reader','synthetic',ipmi_only=True)
            caps = m.capabilities()
            self.assertEqual(set(caps['pages']),{'power','overview','chassis','rac'})
            self.assertFalse(caps['kvm'] or caps['settings'])
            self.assertFalse(caps['power_control'])
            self.assertFalse(m.page('overview')[1])
            device.login.assert_not_called()
            m.close()

    def test_mix_http_and_ipmi_without_losing_vendor_features(self):
        a = adapter({('sdr','info'):'Record Count : 12',('fru','print'):FRU,SDR:SDR_TEXT,SENSORS:DETAILS})
        device = Mock(host=HOST)
        with patch('dracula.management.IpmiAdapter',return_value=a):
            m = ManagementSession(device,'reader','synthetic')
            caps = m.capabilities()
            self.assertIn('hardware',caps['pages'])
            self.assertIn('fru',caps['pages'])
            self.assertNotIn('chassis',caps['pages'])
            self.assertNotIn(SDR,[call.args[0] for call in a._run.call_args_list])
            self.assertTrue(m.page('hardware')[0])
            self.assertEqual(m.source,'IPMI')
            self.assertTrue(m.http_ready)
            self.assertTrue(m.capabilities()['kvm'] and m.capabilities()['settings'])
            self.assertEqual([c.args[0] for c in a._run.call_args_list].count(('fru','print')),1)
            self.assertEqual(len(m.page('fru')[0]),3)
            self.assertEqual(m.capabilities()['source'],'DRAC HTTP')
            m.close()

    def test_no_ipmi_preserves_http_only_features(self):
        with patch('dracula.ipmi.shutil.which',return_value=None):
            m = ManagementSession(Mock(host=HOST),'reader','synthetic')
            caps = m.capabilities()
            self.assertFalse({'fru','hardware','chassis'}.intersection(caps['pages']))
            self.assertTrue(caps['settings'] and caps['kvm'])
            m.close()

    def test_discovery_without_repository_statistics_and_empty_fru(self):
        a = adapter({SENSORS:DETAILS, ('fru','print'):'FRU Device Description : Empty'})
        self.assertEqual(a.discover_hardware(),{'hardware'})
        self.assertEqual(a.sensors.history, {})
        self.assertFalse(a.page('hardware')[0][0].edit)

    def test_partial_and_recovered_threshold_reads(self):
        commands = {SDR:SDR_TEXT}
        a = adapter(commands)
        rows, errors = a.page('hardware')
        self.assertTrue(errors)
        self.assertFalse(rows[0].sensor['limits'])
        commands[SENSORS] = DETAILS
        rows, errors = a.page('hardware')
        self.assertFalse(errors)
        self.assertEqual(len(rows[0].sensor['limits']),3)
        self.assertEqual(rows[0].sensor['history'],[400,400])
