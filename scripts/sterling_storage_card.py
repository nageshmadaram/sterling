#!/usr/bin/env python3
"""Mount/verify the explicitly provisioned Sterling card, never format or fall back.

The small bootstrap and protected key remain on the machine. Application code,
Python runtime and mutable state live inside the card's encrypted Linux volume.
Run with the system Python (PyGObject/Gio), before starting the Sterling units.
"""
from __future__ import annotations

import argparse
import fcntl
import json
import os
from pathlib import Path
import stat
import subprocess
import uuid
import shutil

SERVICE = 'org.freedesktop.UDisks2'
BASE = '/org/freedesktop/UDisks2'


class StorageError(ValueError):
    """Fixed operator messages that never contain a secret or DBus payload."""



def private_file(path: Path) -> bytes:
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
    try:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or stat.S_IMODE(info.st_mode) & 0o077:
            raise StorageError('storage configuration/key must be an owner-only regular file')
        with os.fdopen(fd, 'rb', closefd=False) as stream:
            return stream.read(65537)
    finally:
        os.close(fd)


def load_config(path: Path) -> dict:
    raw = private_file(path)
    if len(raw) > 65536:
        raise StorageError('storage configuration is too large')
    config = json.loads(raw)
    if type(config.get('schema_version')) is not int or config['schema_version'] != 1:
        raise StorageError('unsupported storage configuration')
    for field in ('crypto_uuid', 'filesystem_uuid'):
        uuid.UUID(config[field])
    relative = Path(config['image_relative'])
    if relative.is_absolute() or '..' in relative.parts or not relative.parts:
        raise StorageError('volume image must remain under the identified card')
    mount = Path(config['mountpoint'])
    if not mount.is_absolute() or mount == Path('/'):
        raise StorageError('invalid card mountpoint')
    if Path(config['application_dir']) != mount / 'Sterling':
        raise StorageError('application directory must be inside the card volume')
    if type(config['image_bytes']) is not int or config['image_bytes'] <= 0:
        raise StorageError('invalid volume size')
    if not config.get('outer_uuid'):
        raise StorageError('outer card UUID is required')
    return config


class Storage:
    def __init__(self):
        from gi.repository import Gio, GLib
        self.Gio, self.GLib = Gio, GLib
        self.bus = Gio.bus_get_sync(Gio.BusType.SYSTEM, None)

    def call(self, obj, interface, method, signature=None, args=None):
        params = self.GLib.Variant(signature, args) if signature else None
        return self.bus.call_sync(SERVICE, obj, interface, method, params, None,
            self.Gio.DBusCallFlags.NONE, 120000, None).unpack()

    def props(self, obj, interface):
        return self.call(obj, 'org.freedesktop.DBus.Properties', 'GetAll', '(s)', (interface,))[0]

    def objects(self):
        return self.call(BASE, 'org.freedesktop.DBus.ObjectManager', 'GetManagedObjects')[0]

    def options(self):
        return {'auth.no_user_interaction': self.GLib.Variant('b', True)}

    @staticmethod
    def paths(properties):
        return [Path(bytes(p).rstrip(b'\0').decode()) for p in properties['MountPoints']]

    def mounted(self, obj, ensure, *, expected=None, views=None):
        mounts = self.paths(self.props(obj, SERVICE + '.Filesystem'))

        if mounts:
            if expected is None:
                if len(mounts) != 1:
                    raise StorageError('ambiguous storage mountpoints')
                return mounts[0]

            if expected not in mounts:
                raise StorageError('canonical storage mount is missing')

            allowed = views or {}

            for mounted_path in mounts:
                if mounted_path == expected:
                    continue

                original = allowed.get(mounted_path)

                if original is None:
                    raise StorageError('unexpected storage mountpoint')

                if mounted_path.resolve(strict=True) != mounted_path:
                    raise StorageError('storage view contains a symlink')

                if original.resolve(strict=True) != original:
                    raise StorageError('storage source contains a symlink')

                result = subprocess.run(
                    ['mountpoint', '-q', str(mounted_path)],
                    capture_output=True,
                )

                if result.returncode != 0:
                    raise StorageError('storage view is not mounted')

                if not os.path.samestat(
                    mounted_path.stat(), original.stat()
                ):
                    raise StorageError('storage view identity mismatch')

            return expected

        if not ensure:
            raise StorageError('required storage is not mounted')

        return Path(self.call(
            obj, SERVICE + '.Filesystem', 'Mount',
            '(a{sv})', (self.options(),)
        )[0])

    def verify(self, config, ensure=False):
        objects = self.objects()
        outer = [obj for obj, interfaces in objects.items()
            if interfaces.get(SERVICE + '.Block', {}).get('IdUUID') == config['outer_uuid']]
        if len(outer) != 1:
            raise StorageError('required storage card is missing or ambiguous')
        outer_mount = self.mounted(outer[0], ensure)
        image = outer_mount / config['image_relative']
        for component in (image, *image.parents):
            if component.is_symlink():
                raise StorageError('volume image path contains a symlink')
            if component == outer_mount:
                break
        if not image.is_file() or image.stat().st_size != config['image_bytes']:
            raise StorageError('required volume image is missing or has changed size')
        loops = [obj for obj, interfaces in objects.items()
            if SERVICE + '.Loop' in interfaces and
            bytes(interfaces[SERVICE + '.Loop']['BackingFile']).rstrip(b'\0').decode() == str(image)]
        if not loops and ensure:
            # UDisks validates the caller and file descriptor. This creates only
            # a mapping of the pre-existing image; this helper cannot format it.
            subprocess.run(['udisksctl', 'loop-setup', '--no-user-interaction',
                '--no-partition-scan', '--file', str(image)], check=True, capture_output=True)
            objects = self.objects()
            loops = [obj for obj, interfaces in objects.items()
                if SERVICE + '.Loop' in interfaces and
                bytes(interfaces[SERVICE + '.Loop']['BackingFile']).rstrip(b'\0').decode() == str(image)]
        if len(loops) != 1:
            raise StorageError('required volume mapping is missing or ambiguous')
        loop = loops[0]
        crypto = self.props(loop, SERVICE + '.Block')
        if crypto['IdType'] != 'crypto_LUKS' or crypto['IdUUID'] != config['crypto_uuid']:
            raise StorageError('encrypted volume identity mismatch')
        clear = self.props(loop, SERVICE + '.Encrypted')['CleartextDevice']
        if clear == '/' and ensure:
            key = private_file(Path(config['key_file']))
            if len(key) != 64:
                raise StorageError('invalid protected volume key')
            clear = self.call(loop, SERVICE + '.Encrypted', 'Unlock', '(sa{sv})',
                (key.decode('ascii'), self.options()))[0]
        if clear == '/':
            raise StorageError('required volume is locked')
        fs = self.props(clear, SERVICE + '.Block')
        if fs['IdType'] != 'ext4' or fs['IdUUID'] != config['filesystem_uuid'] or fs['CryptoBackingDevice'] != loop:
            raise StorageError('Linux filesystem identity mismatch')
        expected = Path(config['mountpoint'])
        application = expected / 'Sterling'
        hq = outer_mount / 'SterlingHQ'

        views = {
            hq / 'Production': expected,
            hq / 'Code': application,
            hq / 'Data': application / 'data',
            hq / 'Logs': application / 'backend/logs',
            hq / 'Runtime': application / '.runtime',
            hq / 'Temporary': expected / 'sterling-recovery-scratch',
        }

        mount = self.mounted(
            clear, ensure, expected=expected, views=views
        )
        if mount != Path(config['mountpoint']) or not mount.is_mount():
            raise StorageError('required volume is mounted at an unexpected path')
        observed = subprocess.check_output(['findmnt', '-rn', '-M', str(mount), '-o', 'UUID'], text=True).strip()
        if observed != config['filesystem_uuid'] or mount.stat().st_dev == outer_mount.stat().st_dev:
            raise StorageError('filesystem mount proof failed')
        options = subprocess.check_output(['findmnt', '-rn', '-M', str(mount), '-o', 'OPTIONS'], text=True).strip().split(',')
        if 'rw' not in options:
            raise StorageError('required filesystem is read-only')
        if shutil.disk_usage(mount).free < 2 * 1024**3:
            raise StorageError('required filesystem has less than 2 GiB free')
        return {'verified': True, 'mountpoint': str(mount), 'filesystem_uuid': observed,
            'application_dir': config['application_dir'], 'original_backup': config['original_backup']}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--config', type=Path, required=True)
    parser.add_argument('--ensure', action='store_true', help='mount/unlock the pre-existing verified volume')
    args = parser.parse_args()
    try:
        config = load_config(args.config)
        runtime = Path(os.environ.get('XDG_RUNTIME_DIR', f'/run/user/{os.getuid()}'))
        fd = os.open(runtime / 'sterling-storage-card.lock', os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
        try:
            if os.fstat(fd).st_uid != os.getuid():
                raise StorageError('storage lock has a foreign owner')
            fcntl.flock(fd, fcntl.LOCK_EX)
            result = Storage().verify(config, args.ensure)
        finally:
            os.close(fd)
        print(json.dumps(result))
        return 0
    except Exception as error:
        # Never stringify DBus calls or subprocess arguments: unlocking uses a
        # protected key, which must never reach service logs or process argv.
        print(json.dumps({'verified': False, 'error_type': type(error).__name__,
            'reason': str(error) if isinstance(error, StorageError) else 'Required Sterling card verification failed; existing backup is not a fallback.'}))
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
