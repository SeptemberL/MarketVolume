"""Build an app ZIP with bundled CPython, AppKit bindings and CA certificates."""
import hashlib
import plistlib
from pathlib import Path
import sys
import tarfile
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED

ROOT = Path(__file__).resolve().parent
HASHES = {
    'aarch64': '608715a9847420a9928bdf8d2fb8138b85fdd688880a5f957c25513160597255',
    'x86_64': 'c6383b7e07bfda82bde259e716b1a66b57e794601bc883c4a60a14d5685fa995',
}
PREFIX = 'MarketVolume.app/Contents/'
LAUNCH = """#!/bin/sh
set -eu
here="$(cd "$(dirname "$0")" && pwd)"
res="$here/../Resources"
case "$(/usr/bin/uname -m)" in
    arm64) arch=aarch64 ;;
    x86_64) arch=x86_64 ;;
    *) exit 1 ;;
esac
export PYTHONHOME="$res/$arch"
export PYTHONPATH="$res/packages"
export SSL_CERT_FILE="$res/packages/certifi/cacert.pem"
exec "$here/python-$arch" -B -s -S "$res/app/volume_menu.py"
"""


def put(out, name, data, executable=False):
    item = ZipInfo(PREFIX + name)
    item.create_system = 3
    item.external_attr = (0o100755 if executable else 0o100644) << 16
    out.writestr(item, data, compress_type=ZIP_DEFLATED)


def build(inputs):
    output = ROOT / 'dist' / 'MarketVolume-macOS.zip'
    output.parent.mkdir(exist_ok=True)
    tmp = output.with_suffix('.tmp')
    with ZipFile(tmp, 'w') as out:
        put(out, 'Info.plist', plistlib.dumps(dict(
            CFBundleName='MarketVolume', CFBundleDisplayName='量能监控',
            CFBundleIdentifier='cn.septemberl.marketvolume',
            CFBundleExecutable='MarketVolume', CFBundlePackageType='APPL',
            CFBundleShortVersionString='1.0.0', CFBundleVersion='1',
            NSHighResolutionCapable=True, LSUIElement=True, LSMinimumSystemVersion='11.0')))
        put(out, 'MacOS/MarketVolume', LAUNCH.encode(), True)
        for mod in ('volume_menu', 'volume_core', 'volume_background', 'settings_mac',
                    'volume_pulse', 'pulse_plot', 'pulse_mac'):
            source = (ROOT / (mod + '.py')).read_bytes()
            compile(source, mod, 'exec')
            put(out, 'Resources/app/' + mod + '.py', source)
        for arch, expected in HASHES.items():
            archive = inputs / (arch + '.tar.gz')
            if hashlib.sha256(archive.read_bytes()).hexdigest() != expected:
                raise ValueError('Unexpected CPython archive: ' + arch)
            with tarfile.open(archive) as tar:
                for member in tar:
                    if not member.isfile():
                        continue
                    name = member.name
                    if name == 'python/bin/python3.12':
                        put(out, 'MacOS/python-' + arch, tar.extractfile(member).read(), True)
                    elif name.startswith('python/lib/python3.12/') and not any(
                            part in name for part in ('/site-packages/', '/__pycache__/',
                                                      '/tkinter/', '/idlelib/', '/_tkinter.', '/config-')):
                        put(out, 'Resources/' + arch + '/' + name[7:],
                            tar.extractfile(member).read(), name.endswith('.so'))
        for pkg in ('pyobjc_core', 'pyobjc_framework_cocoa', 'rumps', 'certifi'):
            wheel, = (inputs / 'mac').glob(pkg + '-*.whl')
            with ZipFile(wheel) as z:
                for name in z.namelist():
                    if not name.endswith('/'):
                        put(out, 'Resources/packages/' + name, z.read(name), name.endswith('.so'))
    with ZipFile(tmp) as z:
        if z.testzip():
            raise ValueError('Archive verification failed')
        for name in ('certifi/cacert.pem', 'AppKit/__init__.py', 'Foundation/__init__.py',
                     'PyObjCTools/AppHelper.py', 'objc/__init__.py', 'rumps/__init__.py'):
            z.getinfo(PREFIX + 'Resources/packages/' + name)
        for arch in HASHES:
            exe = z.read(PREFIX + 'MacOS/python-' + arch)
            if exe[:4] != b'\xcf\xfa\xed\xfe' or exe[4] != (12 if arch == 'aarch64' else 7):
                raise ValueError('Unexpected Mach-O architecture: ' + arch)
            base = PREFIX + 'Resources/' + arch + '/lib/python3.12/'
            if b'PyInit__ssl' not in exe:
                raise ValueError('Missing built-in TLS module: ' + arch)
            for name in ('encodings/__init__.py', 'ssl.py', 'lib-dynload/_socket.cpython-312-darwin.so'):
                z.getinfo(base + name)
        for name in ('MarketVolume', 'python-x86_64', 'python-aarch64'):
            if not (z.getinfo(PREFIX + 'MacOS/' + name).external_attr >> 16) & 0o111:
                raise ValueError('Missing executable flag: ' + name)
    tmp.replace(output)
    print(output)


if __name__ == '__main__':
    build(Path(sys.argv[1]))
