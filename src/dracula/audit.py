# Copyright 2026 DRACula contributors
# SPDX-License-Identifier: Apache-2.0
"""Local, bounded activity records. No arbitrary messages, payloads or session IDs."""
from datetime import datetime, timezone
from ipaddress import IPv4Address
import json
import logging
import os
import threading

_LOCK = threading.Lock()
EVENTS = {'sign-in', 'sign-out', 'connect', 'disconnect', 'profile-add', 'profile-edit',
          'profile-remove', 'certificate', 'service-tag', 'identity', 'settings', 'power',
          'kvm', 'sol'}
OUTCOMES = {'success', 'failed', 'blocked', 'accepted', 'cancelled', 'review', 'confirmed',
            'submitted', 'verified', 'unknown', 'partial', 'stopped', 'closed', 'opened', 'changed'}


def audit(directory, event, outcome, host=None):
    if event not in EVENTS:
        raise ValueError('Unsupported audit event')
    row = {'time': datetime.now(timezone.utc).isoformat(timespec='seconds'), 'event': event,
           'outcome': outcome if outcome in OUTCOMES else 'unknown',
           'target': str(IPv4Address(host)) if host else 'dashboard'}
    try:
        with _LOCK:
            directory.mkdir(mode=0o700, parents=True, exist_ok=True)
            path = directory/'activity.jsonl'
            if path.exists() and path.stat().st_size >= 512_000:
                path.replace(directory/'activity.previous.jsonl')
            fd = os.open(path, os.O_WRONLY | os.O_APPEND | os.O_CREAT | getattr(os, 'O_NOFOLLOW', 0), 0o600)
            with os.fdopen(fd, 'a', encoding='ascii') as out:
                out.write(json.dumps(row)+'\n')
    except OSError:
        logging.warning('Could not append local activity record')


def recent(directory):
    """Re-project only validated fields. Never serve a raw file or an arbitrary path."""
    rows = []
    for name in ('activity.jsonl', 'activity.previous.jsonl'):
        try:
            with (directory/name).open('rb') as file:
                file.seek(max(0, file.seek(0, os.SEEK_END)-32768))
                lines = file.read(32768).splitlines()
        except OSError:
            continue
        for line in reversed(lines):
            try:
                row = json.loads(line)
                stamp = datetime.fromisoformat(row['time']).isoformat(timespec='seconds')
                target = row['target']
                if target != 'dashboard':
                    target = str(IPv4Address(target))
                if row['event'] not in EVENTS or row['outcome'] not in OUTCOMES:
                    continue
                rows.append({'time':stamp, 'target':target, 'event':row['event'], 'outcome':row['outcome']})
                if len(rows) == 100:
                    return rows
            except (ValueError, KeyError, TypeError, RecursionError):
                continue
    return rows
