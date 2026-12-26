# Copyright 2026 DRACula contributors
# SPDX-License-Identifier: Apache-2.0
"""Read-only IPMI hardware inventory and connection-local sensor snapshots."""
from collections import Counter
from dataclasses import dataclass
import math
import re

from .status import FieldRow, SECRET

UNITS = {'degrees c': '°C', 'degrees f': '°F', 'volts': 'V', 'amps': 'A',
         'watts': 'W', 'rpm': 'RPM', 'percent': '%'}
GROUPS = {'°C': 'Temperature', '°F': 'Temperature', 'RPM': 'Fans', 'V': 'Voltage',
          'W': 'Power', 'A': 'Current', 'Hz': 'Frequency'}
GROUP_HINTS = (
    ('fan', 'Fans'), ('temp', 'Temperature'), (r'volt|vcore|\dV\b', 'Voltage'),
    ('battery|batt', 'Batteries'), ('intrus|security', 'Intrusion'),
    (r'supply|psu|power|^ps |\bpg$', 'Power'), (r'\bmem\b|memory|dimm|ecc', 'Memory'),
    ('cpu|processor', 'Processors'), ('drive|disk|sas', 'Storage'),
    ('presence', 'Presence'), ('watchdog|log|^sel$', 'Monitoring'),
    ('pci|usb|i/o', 'I/O'), ('cable|cbl', 'Cables'),
)
STATES = {
    'lnr': ('critical', 'Lower non-recoverable'), 'unr': ('critical', 'Upper non-recoverable'),
    'nr': ('critical', 'Non-recoverable'), 'cr': ('critical', 'Critical'),
    'lcr': ('critical', 'Lower critical'), 'ucr': ('critical', 'Upper critical'),
    'nc': ('warning', 'Warning'), 'lnc': ('warning', 'Lower warning'),
    'unc': ('warning', 'Upper warning'), 'ok': ('ok', 'OK'),
    'ns': ('unavailable', 'Unavailable'), 'na': ('unavailable', 'Unavailable'),
}
ORDER = ('critical', 'warning', 'unknown', 'ok', 'unavailable')
LIMITS = ('lnr', 'lcr', 'lnc', 'unc', 'ucr', 'unr')
MAX_SENSORS = 1024


def clean(text):
    # Both Swing's HTML labels and line-oriented output need plain text.
    return re.sub(r'[\x00-\x1f\x7f<>]', '', text).strip()[:160]


def number(text):
    try:
        value = float(text)
        if math.isfinite(value) and abs(value) <= 1e30:
            return value
    except ValueError:
        pass
    return None


def unit_label(unit):
    return UNITS.get(unit.lower(), unit)


def category(name, unit):
    if unit in GROUPS:
        return GROUPS[unit]
    for pattern, group in GROUP_HINTS:
        if re.search(pattern, name, re.I):
            return group
    return 'Other'


@dataclass(frozen=True)
class Sample:
    name: str
    code: str
    reading: str
    value: float | None
    unit: str
    address: str = ''
    limits: tuple = ()


def records(output, columns):
    count = 0
    for line in output.splitlines():
        if line.count('|') != columns - 1:
            continue
        fields = [clean(item) for item in line.split('|')]
        if not fields[0] or SECRET.search(fields[0]):
            continue
        yield fields
        count += 1
        if count >= MAX_SENSORS:
            return


def parse_sdr(output):
    """Decode sdr elist. Skip locator records and keep entity and sensor number."""
    samples = []
    for name, address, code, entity, reading in records(output, 5):
        if not re.fullmatch(r'[0-9a-f]{1,2}h', address, re.I) or re.search(r'(FRU|MC)\s*@', reading):
            continue
        code = code.lower()
        value, unit = None, ''
        if code in ('ns', 'na') or reading.lower() in ('no reading', 'disabled', 'not available'):
            code = 'ns'
        else:
            parts = reading.split(maxsplit=1)
            if len(parts) == 2 and (value := number(parts[0])) is not None:
                unit = unit_label(parts[1])
                reading = f'{value:g} {unit}'
        samples.append(Sample(name, code, reading or 'No state reported', value, unit, f'{address} · {entity}'))
    return samples


def parse_sensors(output):
    """sensor list gives threshold values in engineering units, plus raw states."""
    samples = []
    for name, raw, unit, code, *limits in records(output, 10):
        code = code.lower()
        unit = unit_label(unit)
        value = number(raw) if unit != 'discrete' else None
        if code in ('na', 'ns') or raw.lower() == 'na':
            code, reading, value = 'ns', 'No reading', None
        elif value is None:
            reading = raw or 'No state reported'
        else:
            reading = f'{value:g} {unit}'.strip()
        thresholds = tuple((STATES[key][1], n) for key, raw_limit in zip(LIMITS, limits)
                           if (n := number(raw_limit)) is not None)
        samples.append(Sample(name, code, reading, value, unit, limits=thresholds))
    return samples


class SensorHistory:
    """Keep only thresholds and the last 30 consecutive numeric samples per input."""
    def __init__(self):
        self.roster = None
        self.limits = {}
        self.history = {}

    @staticmethod
    def signature(samples):
        return tuple((s.name, s.address) for s in samples)

    def set_limits(self, samples, details):
        # sensor list has no sensor IDs. Match equal-length runs in SDR order,
        # never assigning a threshold to a different duplicate after a partial read.
        counts = Counter(s.name for s in samples)
        detail_counts = Counter(s.name for s in details)
        occurrence = Counter()
        self.limits = {}
        for s in details:
            occurrence[s.name] += 1
            if counts[s.name] == detail_counts[s.name]:
                self.limits[s.name, occurrence[s.name]] = (s.unit, s.limits)
        self.roster = self.signature(samples)

    def rows(self, samples):
        counts = Counter(s.name for s in samples)
        occurrence = Counter()
        history = {}
        rows = []
        for sample in samples:
            name = sample.name
            occurrence[name] += 1
            ordinal = occurrence[name]
            unit, limits = self.limits.get((name, ordinal), ('', ()))
            if sample.unit and unit != sample.unit:
                limits = ()
            unit = sample.unit or unit
            identity = (name, sample.address or ordinal, unit)
            values = []
            if sample.value is not None:
                values = self.history.get(identity, [])[-29:] + [sample.value]
                history[identity] = values
            level, label = STATES.get(sample.code, ('unknown', sample.code or 'Unknown'))
            if counts[name] > 1:
                name += ' · ' + (sample.address or f'#{ordinal}')
            sensor = dict(level=level, label=label, unit=unit, value=sample.value,
                          limits=[f'{key} {n:g} {unit}'.strip() for key, n in limits],
                          history=values, address=sample.address)
            rows.append(FieldRow('IPMI / ' + category(sample.name, unit), name, sample.reading,
                                 changeability='read-only', evidence='Reported by BMC via IPMI', sensor=sensor))
        self.history = history
        return sorted(rows, key=lambda r: (ORDER.index(r.sensor['level']), r.group, r.field))


FRU_FIELDS = {'Chassis Type', 'Chassis Part Number', 'Chassis Serial', 'Board Mfg Date',
              'Board Mfg', 'Board Product', 'Board Serial', 'Board Part Number',
              'Product Manufacturer', 'Product Name', 'Product Part Number',
              'Product Version', 'Product Serial', 'Product Asset Tag'}
CHASSIS_FIELDS = {'System Power', 'Power Overload', 'Main Power Fault', 'Power Control Fault',
                  'Power Interlock', 'Power Restore Policy', 'Last Power Event',
                  'Chassis Intrusion', 'Front-Panel Lockout', 'Drive Fault', 'Cooling/Fan Fault',
                  'System Power Fault', 'Chassis Identify State'}


def inventory(output, *, fru=False):
    group = '' if fru else 'Chassis'
    rows = []
    for line in output.splitlines():
        name, sep, value = line.partition(':')
        name, value = clean(name), clean(value)
        if not sep:
            continue
        if fru and name == 'FRU Device Description':
            group = value
        elif group and value and name in (FRU_FIELDS if fru else CHASSIS_FIELDS):
            if not fru and value.lower() in ('true', 'false', 'on', 'off', 'yes', 'no'):
                value = value.capitalize()
            rows.append(FieldRow('IPMI / ' + group, name, value, changeability='read-only',
                                 evidence='Reported by BMC via IPMI'))
        if len(rows) >= 1024:
            break
    return rows
