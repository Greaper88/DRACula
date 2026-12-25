# Copyright 2026 DRACula contributors
# SPDX-License-Identifier: Apache-2.0
"""Install a filesystem allowlist in a fresh Linux process, then exec the private JVM."""
import ctypes
import os
from pathlib import Path
import sys

# linux/landlock.h, filesystem ABI 3. Handle TRUNCATE as well as file writes.
EXECUTE, WRITE, READ, LIST = 1, 2, 4, 8
READ_TREE = READ | LIST
HANDLED = (1 << 15) - 1
WORK = READ_TREE | WRITE | (1 << 4) | (1 << 5) | (1 << 7) | (1 << 8) | (1 << 14)


class PathBeneath(ctypes.Structure):
    _layout_ = "ms"
    _pack_ = 1
    _fields_ = [('access', ctypes.c_uint64), ('parent', ctypes.c_int32)]


def syscall(lib, number, *args):
    result = lib.syscall(number, *args)
    if result < 0:
        code = ctypes.get_errno()
        raise OSError(code, os.strerror(code))
    return result


def require_landlock():
    if sys.platform != 'linux' or os.uname().machine != 'x86_64':
        raise RuntimeError('KVM requires Linux x86-64 with Landlock filesystem support.')
    lib = ctypes.CDLL(None, use_errno=True)
    try:
        if syscall(lib, 444, 0, 0, 1) >= 3:
            return lib
    except OSError:
        pass
    raise RuntimeError('KVM requires Linux Landlock ABI 3 or later. Check the host kernel and container policy.')


def restrict(read_only, writable, executable):
    lib = require_landlock()
    rules = ctypes.c_uint64(HANDLED)
    fd = syscall(lib, 444, ctypes.byref(rules), ctypes.sizeof(rules), 0)
    try:
        def allow(path, rights):
            path = Path(path)
            if not path.exists():
                return
            if not path.is_dir():
                rights &= READ | WRITE | EXECUTE | (1 << 14)
            parent = os.open(path, os.O_PATH | os.O_CLOEXEC)
            try:
                rule = PathBeneath(rights, parent)
                syscall(lib, 445, fd, 1, ctypes.byref(rule), 0)
            finally:
                os.close(parent)
        for path in ('/usr/lib', '/usr/lib32', '/usr/lib64', '/lib', '/lib64', '/lib32'):
            allow(path, READ_TREE | EXECUTE)
        for path in ('/usr/share', '/etc/fonts', '/etc/ld.so.cache', '/etc/localtime',
                     '/etc/nsswitch.conf', '/etc/hosts', '/etc/resolv.conf', '/etc/passwd',
                     '/var/cache/fontconfig', '/sys/devices/system/cpu', '/proc/cpuinfo',
                     '/proc/meminfo', '/dev/urandom', '/dev/random', *read_only):
            allow(path, READ_TREE)
        allow('/dev/null', READ | WRITE)
        allow(executable, READ | EXECUTE)
        for path in writable:
            allow(path, WORK)
        if lib.prctl(38, 1, 0, 0, 0) != 0:  # PR_SET_NO_NEW_PRIVS
            raise OSError('Could not restrict child privileges')
        syscall(lib, 446, fd, 0)
    finally:
        os.close(fd)


def command(java, classes, jar, policy, work, main):
    """Only the private JVM receives display, control and session paths."""
    return [sys.executable, '-I', '-S', str(Path(__file__).resolve()), str(java),
            str(classes), str(jar), str(policy), str(work), main]


def main():
    java, classes, jar, policy, work, entry = sys.argv[1:]
    readable = [Path(java).parent.parent, classes, jar, policy]
    for key in ('XAUTHORITY', 'LD_LIBRARY_PATH'):
        if os.environ.get(key):
            readable.append(os.environ[key])
    writable = [work]
    if os.environ.get('DRACULA_VIEWER_STATE'):
        writable.append(Path(os.environ['DRACULA_VIEWER_STATE']).parent)
    restrict(readable, writable, java)
    headless = ['-Djava.awt.headless=true'] if entry.endswith('SelfTest') else []
    os.execv(java, [java, *headless, '-XX:-UsePerfData', '-Duser.home='+work, '-Djava.io.tmpdir='+work,
                    '-Djava.security.properties='+policy, '-cp', classes+os.pathsep+jar, entry])


if __name__ == '__main__':
    main()
