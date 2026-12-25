# Copyright 2026 DRACula contributors
# SPDX-License-Identifier: Apache-2.0
"""Controller HTTPS continuity. The tag is an authenticated observation, not a credential."""
from datetime import datetime, timezone
import hashlib
import re
from xml.etree import ElementTree as ET


class IdentityError(RuntimeError):
    """Never route this failure through normal transport fallback or retry."""

    def __init__(self, kind, fingerprint='', tag=''):
        self.kind = kind
        self.candidate = {'fingerprint': fingerprint, 'tag': tag}
        super().__init__('Device identity check stopped. Reconnect to review the certificate and service tag.'
                         if kind != 'unavailable' else
                         'Cannot verify the controller service tag. Check the device before reconnecting.')


def service_tag(data):
    if len(data) > 8_000_000 or b'<!DOCTYPE' in data.upper() or b'<!ENTITY' in data.upper():
        raise IdentityError('unavailable')
    try:
        root = ET.fromstring(data)
    except ET.ParseError:
        raise IdentityError('unavailable') from None
    if root.tag != 'drac' or root.find('LOGIN') is not None:
        raise IdentityError('unavailable')
    values = []
    for node in root.iter():
        if node.get('name', node.tag).lower() != 'system':
            continue
        for child in node:
            key = re.sub(r'[-_ ]', '', child.get('name', child.tag)).lower()
            if key != 'servicetag':
                continue
            if child.tag == 'property' and len(child.findall('value')) != 1:
                raise IdentityError('unavailable')
            raw = child.findtext('value') if child.tag == 'property' else child.text
            tag = (raw or '').strip()
            if tag and not re.fullmatch('[A-Za-z0-9-]{1,32}', tag):
                raise IdentityError('unavailable')
            values.append(tag.upper())
    if len(values) > 1:
        raise IdentityError('unavailable')
    return values[0] if values else ''


class Identity:
    def __init__(self, saved=None, approved=None):
        self.saved = saved or {}
        self.expected = approved or self.saved
        self.fingerprint = self.expected.get('fingerprint', '')
        self.tag = self.expected.get('tag', '')
        self.checked = False
        self.failure = None

    def require_valid(self):
        if self.failure:
            raise self.failure

    def check_peer(self, der):
        self.require_valid()
        if not der:
            self.failure = IdentityError('unavailable')
        else:
            actual = hashlib.sha256(der).hexdigest()
            if actual != self.fingerprint:
                # A certificate approval alone never authorizes replacing a known tag.
                self.failure = IdentityError('certificate', actual, self.saved.get('tag', ''))
        self.require_valid()

    def observe(self, data):
        self.require_valid()
        try:
            tag = service_tag(data)
            if not self.fingerprint or (self.tag and not tag):
                raise IdentityError('unavailable')
            if tag != self.tag and (self.saved or self.checked):
                raise IdentityError('service-tag', self.fingerprint, tag)
            self.tag = tag
            self.checked = True
        except IdentityError as error:
            self.failure = error
            raise

    def record(self):
        self.require_valid()
        if not self.checked:
            raise IdentityError('unavailable')
        if self.fingerprint == self.saved.get('fingerprint') and self.tag == self.saved.get('tag'):
            return self.saved
        return {'fingerprint': self.fingerprint, 'tag': self.tag,
                'accepted': datetime.now(timezone.utc).isoformat(timespec='seconds')}
