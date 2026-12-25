"""Windows CCD backend. Only apply_profile may change the display topology.

Profiles contain bounded base64 CCD structures and actual DEVMODE metadata.
Native calls can be injected for isolated tests; normal construction loads user32.
"""
import base64
import binascii
import ctypes as C
from ctypes import wintypes as W
import hashlib
import json
import math
import time
import native_types as N


class MultipleVirtualDisplays(ValueError):
    """The driver works, but remote mode supports a single virtual monitor."""


def _luid(value):
    return value.LowPart, value.HighPart


def _source(p):
    return _luid(p.sourceInfo.adapterId), p.sourceInfo.id


def _target(p):
    return _luid(p.targetInfo.adapterId), p.targetInfo.id


def _check(code, operation):
    if code == 5:
        raise PermissionError(code, operation + ': Windows denied access to the interactive desktop')
    if code:
        raise OSError(code, operation)


def _kind(hardware, technology):
    if hardware.casefold() == 'root\\mttvdd':
        return 'mttvdd'
    # Physical PCI outputs only. Indirect/wireless outputs are fail-closed virtual.
    if hardware.upper().startswith('PCI\\') and technology not in (15, 16, 17):
        return 'physical'
    return 'other_virtual'


class _WindowsAPI:
    def __init__(self):
        expected = {'PATH': 72, 'MODE': 64, 'TARGET_NAME': 420, 'SOURCE_NAME': 84,
                    'DEVMODE': 220, 'DISPLAY': 840, 'PREFERRED_MODE': 80}
        if any(C.sizeof(getattr(N, k)) != v for k, v in expected.items()):
            raise RuntimeError('Unsupported Windows native structure layout')
        self.user = C.WinDLL('user32', use_last_error=True)
        declarations = {
            'GetDisplayConfigBufferSizes': ([W.UINT, C.POINTER(W.UINT), C.POINTER(W.UINT)], W.LONG),
            'QueryDisplayConfig': ([W.UINT, C.POINTER(W.UINT), C.POINTER(N.PATH), C.POINTER(W.UINT), C.POINTER(N.MODE), C.c_void_p], W.LONG),
            'SetDisplayConfig': ([W.UINT, C.POINTER(N.PATH), W.UINT, C.POINTER(N.MODE), W.UINT], W.LONG),
            'DisplayConfigGetDeviceInfo': ([C.c_void_p], W.LONG),
            'EnumDisplayDevicesW': ([W.LPCWSTR, W.DWORD, C.POINTER(N.DISPLAY), W.DWORD], W.BOOL),
            'EnumDisplaySettingsExW': ([W.LPCWSTR, W.DWORD, C.POINTER(N.DEVMODE), W.DWORD], W.BOOL),
        }
        for name, (args, result) in declarations.items():
            f = getattr(self.user, name)
            f.argtypes, f.restype = args, result

    def _query(self):
        for _ in range(5):
            pc, mc = W.UINT(), W.UINT()
            _check(self.user.GetDisplayConfigBufferSizes(1, C.byref(pc), C.byref(mc)), 'Size CCD topology')
            if pc.value > 4096 or mc.value > 8192:
                raise RuntimeError('CCD topology exceeds safe limits')
            paths, modes = (N.PATH * pc.value)(), (N.MODE * mc.value)()
            code = self.user.QueryDisplayConfig(1, C.byref(pc), paths, C.byref(mc), modes, None)
            if code == 122:
                continue
            _check(code, 'Query CCD topology')
            return list(paths[:pc.value]), list(modes[:mc.value])
        raise RuntimeError('Display topology kept changing')

    def _info(self, cls, request, adapter, ident):
        item = cls()
        item.header = N.HEADER(request, C.sizeof(item), adapter, ident)
        _check(self.user.DisplayConfigGetDeviceInfo(C.byref(item)), 'Read CCD device identity')
        return item

    def snapshot(self):
        devices = {}
        for i in range(4096):
            device = N.DISPLAY()
            device.cb = C.sizeof(device)
            if not self.user.EnumDisplayDevicesW(None, i, C.byref(device), 0):
                break
            devices[device.DeviceName] = (device.DeviceID, bool(device.StateFlags & 4))
        paths, modes = self._query()
        sources, targets, routes = {}, {}, []
        for p in paths:
            if not p.targetInfo.targetAvailable:
                continue
            sk, tk = _source(p), _target(p)
            if sk not in sources:
                sn = self._info(N.SOURCE_NAME, 1, p.sourceInfo.adapterId, p.sourceInfo.id)
                sources[sk] = sn.name
            if tk not in targets:
                tn = self._info(N.TARGET_NAME, 2, p.targetInfo.adapterId, p.targetInfo.id)
                preferred = None
                try:
                    preferred = self._info(N.PREFERRED_MODE, 3, p.targetInfo.adapterId, p.targetInfo.id)
                except OSError:
                    pass
                targets[tk] = tn, preferred
            source_name = sources[sk]
            tn, preferred = targets[tk]
            hardware, primary = devices.get(source_name, ('', False))
            desktop, sm, tm = None, None, None
            if p.flags & 1:
                dm = N.DEVMODE()
                dm.dmSize = C.sizeof(dm)
                if not self.user.EnumDisplaySettingsExW(source_name, 0xffffffff, C.byref(dm), 0):
                    raise RuntimeError('Cannot read actual active DEVMODE: ' + source_name)
                si, ti = p.sourceInfo.modeInfoIdx, p.targetInfo.modeInfoIdx
                if si >= len(modes) or modes[si].infoType != 1 or ti >= len(modes) or modes[ti].infoType != 2:
                    raise RuntimeError('Active CCD path lacks exact source/target modes')
                sm, tm = modes[si], modes[ti]
                rate = p.targetInfo.refreshRate
                hz = rate.Numerator / rate.Denominator if rate.Denominator else dm.dmDisplayFrequency
                desktop = {'width': dm.dmPelsWidth, 'height': dm.dmPelsHeight,
                           'x': dm.dmPosition.x, 'y': dm.dmPosition.y,
                           'rotation_degrees': dm.dmDisplayOrientation * 90, 'hz': hz, 'primary': primary}
            routes.append({'path': p, 'source_mode': sm, 'target_mode': tm,
                           'monitor_path': tn.devicePath, 'name': tn.friendlyName or tn.devicePath,
                           'source_name': source_name, 'kind': _kind(hardware, p.targetInfo.outputTechnology),
                           'desktop': desktop, 'preferred': preferred})
        return routes

    def set_config(self, paths, modes, flags):
        return self.user.SetDisplayConfig(len(paths), paths, len(modes), modes if len(modes) else None, flags)


class DisplayBackend:
    def __init__(self, *, api=None):
        self._api = api if api is not None else _WindowsAPI()

    def _status(self, routes):
        active = [r for r in routes if r['path'].flags & 1]
        identities = [r['monitor_path'].casefold() for r in active]
        if len(identities) != len(set(identities)):
            raise RuntimeError('Duplicate active monitor identities')
        outputs = []
        for r in active:
            if not r['desktop'] or not r['monitor_path']:
                raise RuntimeError('Active desktop metadata is unavailable')
            outputs.append({'name': r['name'], 'monitor_path': r['monitor_path'], 'kind': r['kind'], **r['desktop']})
        outputs.sort(key=lambda o: o['monitor_path'].casefold())
        physical = {r['monitor_path'].casefold() for r in routes if r['kind'] == 'physical'}
        kinds = {o['kind'] for o in outputs}
        if outputs and kinds == {'physical'} and set(identities) == physical:
            mode = 'home'
        elif len(outputs) == 1 and kinds == {'mttvdd'}:
            mode = 'remote'
        else:
            mode = 'mixed' if outputs else 'unknown'
        canonical = [{k: (v.casefold() if k == 'monitor_path' else round(v, 2) if k == 'hz' else v)
                      for k, v in o.items() if k != 'name'} for o in outputs]
        fingerprint = hashlib.sha256(json.dumps(canonical, sort_keys=True, separators=(',', ':')).encode()).hexdigest()
        return {'mode': mode, 'outputs': outputs, 'connected_physical_count': len(physical),
                'vdd_available': any(r['kind'] == 'mttvdd' for r in routes), 'fingerprint': fingerprint}

    def status(self):
        return self._status(self._api.snapshot())

    @staticmethod
    def _profile(mode, routes):
        outputs = []
        for r in sorted(routes, key=lambda r: r['monitor_path'].casefold()):
            p = N.PATH.from_buffer_copy(bytes(r['path']))
            p.sourceInfo.modeInfoIdx, p.targetInfo.modeInfoIdx = 0, 1
            p.flags = 1
            if r['source_mode'] is None or r['target_mode'] is None:
                raise ValueError('Exact source and target modes required for capture')
            outputs.append({'monitor_path': r['monitor_path'], 'kind': r['kind'],
                            'actual': dict(r['desktop']),
                            'path': base64.b64encode(bytes(p)).decode('ascii'),
                            'source_mode': base64.b64encode(bytes(r['source_mode'])).decode('ascii'),
                            'target_mode': base64.b64encode(bytes(r['target_mode'])).decode('ascii')})
        return {'version': 1, 'mode': mode, 'outputs': outputs}

    def capture_profile(self, mode):
        if mode not in ('home', 'remote'):
            raise ValueError('Profile mode must be home or remote')
        routes = self._api.snapshot()
        if self._status(routes)['mode'] != mode:
            raise ValueError('Active topology does not exactly match requested mode')
        active = [r for r in routes if r['path'].flags & 1]
        if len({_source(r['path']) for r in active}) != len(active):
            raise ValueError('Cloned display sources are unsupported')
        profile = self._profile(mode, active)
        self._decode(profile)
        return profile

    @staticmethod
    def _decode(profile):
        def shape(value, keys):
            if type(value) is not dict or set(value) != set(keys):
                raise ValueError('Invalid profile schema or unexpected fields')
        def integer(value, low, high):
            if type(value) is not int or not low <= value <= high:
                raise ValueError('Profile integer is out of bounds')
        def raw(text, cls):
            length = C.sizeof(cls)
            if type(text) is not str or len(text) != ((length + 2) // 3) * 4:
                raise ValueError('Invalid raw CCD encoded size')
            try:
                data = base64.b64decode(text, validate=True)
            except (ValueError, binascii.Error) as exc:
                raise ValueError('Invalid raw CCD base64') from exc
            if len(data) != length or base64.b64encode(data).decode('ascii') != text:
                raise ValueError('Invalid raw CCD structure length or encoding')
            return cls.from_buffer_copy(data)
        shape(profile, ('version', 'mode', 'outputs'))
        if type(profile['version']) is not int or profile['version'] != 1 or profile['mode'] not in ('home', 'remote'):
            raise ValueError('Unsupported profile version or mode')
        if type(profile['outputs']) is not list or not 1 <= len(profile['outputs']) <= 16:
            raise ValueError('Invalid profile output count')
        items, identities, sources, targets = [], set(), set(), set()
        primary_count = 0
        for output in profile['outputs']:
            shape(output, ('monitor_path', 'kind', 'actual', 'path', 'source_mode', 'target_mode'))
            identity = output['monitor_path']
            if type(identity) is not str or not 1 <= len(identity) <= 512 or not identity.strip() or any(ord(c) < 32 for c in identity):
                raise ValueError('Invalid monitor identity')
            if identity.casefold() in identities:
                raise ValueError('Duplicate monitor identity')
            identities.add(identity.casefold())
            expected_kind = 'physical' if profile['mode'] == 'home' else 'mttvdd'
            if output['kind'] != expected_kind or (profile['mode'] == 'remote' and len(profile['outputs']) != 1):
                raise ValueError('Profile violates physical/virtual allowlist')
            actual = output['actual']
            shape(actual, ('width', 'height', 'x', 'y', 'rotation_degrees', 'hz', 'primary'))
            for k in ('width', 'height'):
                integer(actual[k], 1, 32768)
            for k in ('x', 'y'):
                integer(actual[k], -131072, 131072)
            if type(actual['rotation_degrees']) is not int or actual['rotation_degrees'] not in (0, 90, 180, 270):
                raise ValueError('Invalid rotation')
            if type(actual['hz']) not in (int, float) or not 1 <= actual['hz'] <= 1000 or not math.isfinite(actual['hz']):
                raise ValueError('Invalid refresh rate')
            if type(actual['primary']) is not bool or actual['primary'] != (actual['x'] == actual['y'] == 0):
                raise ValueError('Invalid primary display position')
            primary_count += actual['primary']
            p, sm, tm = raw(output['path'], N.PATH), raw(output['source_mode'], N.MODE), raw(output['target_mode'], N.MODE)
            if p.flags != 1 or not p.targetInfo.targetAvailable or p.sourceInfo.modeInfoIdx != 0 or p.targetInfo.modeInfoIdx != 1:
                raise ValueError('Invalid raw path mode references or flags')
            if _source(p) in sources or _target(p) in targets:
                raise ValueError('Cloned source or duplicate target unsupported')
            sources.add(_source(p))
            targets.add(_target(p))
            if sm.infoType != 1 or tm.infoType != 2 or (sm.id, _luid(sm.adapterId)) != (p.sourceInfo.id, _luid(p.sourceInfo.adapterId)) or (tm.id, _luid(tm.adapterId)) != (p.targetInfo.id, _luid(p.targetInfo.adapterId)):
                raise ValueError('Raw mode identity/type mismatch')
            if p.targetInfo.rotation != actual['rotation_degrees'] // 90 + 1 or p.targetInfo.scaling not in (1, 2, 3, 4, 5, 128):
                raise ValueError('Raw rotation/scaling mismatch')
            source = sm.sourceMode
            dimensions = (actual['width'], actual['height'])
            allowed = {dimensions}
            if actual['rotation_degrees'] in (90, 270):
                allowed.add(dimensions[::-1])
            if (source.width, source.height) not in allowed or (source.position.x, source.position.y) != (actual['x'], actual['y']) or source.pixelFormat not in (1, 2, 3, 4):
                raise ValueError('Raw source geometry disagrees with actual DEVMODE')
            rate = p.targetInfo.refreshRate
            if not rate.Denominator or not rate.Numerator or abs(rate.Numerator / rate.Denominator - actual['hz']) > 0.5:
                raise ValueError('Raw refresh rate disagrees with metadata')
            signal = tm.targetMode
            if not 0 < signal.pixelRate <= 100000000000 or not 0 < signal.activeSize.cx <= signal.totalSize.cx <= 131072 or not 0 < signal.activeSize.cy <= signal.totalSize.cy <= 131072:
                raise ValueError('Invalid raw target signal timings')
            items.append((output, p, sm, tm))
        if primary_count != 1:
            raise ValueError('Exactly one primary display is required')
        return items

    def _prepare(self, profile):
        items = self._decode(profile)
        routes = self._api.snapshot()
        groups = []
        requested = {o['monitor_path'].casefold() for o, _, _, _ in items}
        for output, old, _, _ in items:
            choices = [r for r in routes if r['monitor_path'].casefold() == output['monitor_path'].casefold()]
            if not choices:
                raise ValueError('Saved monitor is missing: ' + output['monitor_path'])
            if any(r['kind'] != output['kind'] for r in choices):
                raise ValueError('Fresh hardware identity violates physical/virtual allowlist')
            if len({_target(r['path']) for r in choices}) != 1:
                raise ValueError('Ambiguous stable monitor identity')
            choices.sort(key=lambda r: (r['path'].sourceInfo.id != old.sourceInfo.id,
                                        not bool(r['path'].flags & 1), _source(r['path'])))
            groups.append(choices)
        if profile['mode'] == 'home' and requested != {r['monitor_path'].casefold() for r in routes if r['kind'] == 'physical'}:
            raise ValueError('Home profile must contain every connected physical monitor')
        # Augmenting assignment avoids exponential enumeration of all QDC routes.
        assigned = {}
        def assign(index, seen):
            for r in groups[index]:
                key = _source(r['path'])
                if key in seen:
                    continue
                seen.add(key)
                owner = assigned.get(key)
                if owner is None or assign(owner[0], seen):
                    assigned[key] = (index, r)
                    return True
            return False
        for i in range(len(groups)):
            if not assign(i, set()):
                raise ValueError('No independent source assignment; clone unsupported')
        selected = {i: r for i, r in assigned.values()}
        paths, modes = (N.PATH * len(items))(), (N.MODE * (len(items) * 2))()
        for i, (_, p, sm, tm) in enumerate(items):
            fresh = selected[i]['path']
            p.sourceInfo.adapterId, p.sourceInfo.id = fresh.sourceInfo.adapterId, fresh.sourceInfo.id
            p.targetInfo.adapterId, p.targetInfo.id = fresh.targetInfo.adapterId, fresh.targetInfo.id
            p.sourceInfo.statusFlags = fresh.sourceInfo.statusFlags
            p.targetInfo.statusFlags = fresh.targetInfo.statusFlags
            p.targetInfo.targetAvailable = True
            p.flags = 1
            sm.adapterId, sm.id = p.sourceInfo.adapterId, p.sourceInfo.id
            tm.adapterId, tm.id = p.targetInfo.adapterId, p.targetInfo.id
            p.sourceInfo.modeInfoIdx, p.targetInfo.modeInfoIdx = i * 2, i * 2 + 1
            paths[i], modes[i * 2], modes[i * 2 + 1] = p, sm, tm
        return paths, modes

    def default_remote_profile(self):
        routes = [r for r in self._api.snapshot() if r['kind'] == 'mttvdd']
        identities = {r['monitor_path'].casefold() for r in routes}
        if len(identities) != 1:
            kind = MultipleVirtualDisplays if identities else ValueError
            raise kind('Exactly one available MttVDD monitor is required')
        r = min(routes, key=lambda r: (not bool(r['path'].flags & 1), _source(r['path'])))
        item = dict(r)
        p = N.PATH.from_buffer_copy(bytes(r['path']))
        p.targetInfo.rotation, p.targetInfo.scaling = 1, 1
        p.targetInfo.refreshRate = N.RATIONAL(60, 1)
        p.targetInfo.scanLineOrdering = 1
        p.targetInfo.targetAvailable = True
        sm, tm = N.MODE(), N.MODE()
        sm.infoType, sm.id, sm.adapterId = 1, p.sourceInfo.id, p.sourceInfo.adapterId
        sm.sourceMode.width, sm.sourceMode.height, sm.sourceMode.pixelFormat = 1920, 1080, 4
        sm.sourceMode.position = N.POINT(0, 0)
        tm.infoType, tm.id, tm.adapterId = 2, p.targetInfo.id, p.targetInfo.adapterId
        # Standard CTA-861 1080p60 timing, always validated against the driver.
        signal = tm.targetMode
        signal.pixelRate = 148500000
        signal.hSyncFreq, signal.vSyncFreq = N.RATIONAL(67500, 1), N.RATIONAL(60, 1)
        signal.activeSize, signal.totalSize = N.REGION(1920, 1080), N.REGION(2200, 1125)
        signal.scanLineOrdering = 1
        item.update(path=p, source_mode=sm, target_mode=tm,
                    desktop={'width': 1920, 'height': 1080, 'x': 0, 'y': 0,
                             'rotation_degrees': 0, 'hz': 60.0, 'primary': True})
        profile = self._profile('remote', [item])
        self.validate_profile(profile)
        return profile

    def matches_profile(self, profile, status):
        items = self._decode(profile)
        if not isinstance(status, dict) or status.get('mode') != profile['mode'] or not isinstance(status.get('outputs'), list):
            return False
        outputs = status['outputs']
        if len(outputs) != len(items):
            return False
        try:
            actual = {o['monitor_path'].casefold(): o for o in outputs}
            if len(actual) != len(outputs):
                return False
            for output, _, _, _ in items:
                observed = actual.get(output['monitor_path'].casefold())
                if observed is None or observed['kind'] != output['kind']:
                    return False
                expected = output['actual']
                if any(type(observed[k]) is not type(expected[k]) or observed[k] != expected[k]
                       for k in ('width', 'height', 'x', 'y', 'rotation_degrees', 'primary')):
                    return False
                if type(observed['hz']) not in (int, float) or not 1 <= observed['hz'] <= 1000 or not math.isfinite(observed['hz']) or abs(observed['hz'] - expected['hz']) > 0.5:
                    return False
        except (KeyError, TypeError, AttributeError):
            return False
        return True

    def apply_profile(self, profile):
        paths, modes = self._prepare(profile)
        _check(self._api.set_config(paths, modes, N.SDC_USE_SUPPLIED_DISPLAY_CONFIG | N.SDC_VALIDATE),
               'Validate display profile before apply')
        _check(self._api.set_config(paths, modes, N.SDC_USE_SUPPLIED_DISPLAY_CONFIG | N.SDC_APPLY | N.SDC_SAVE_TO_DATABASE),
               'Apply and save display profile')
        deadline = time.monotonic() + 3.0
        last_error = None
        while True:
            try:
                actual = self.status()
                if self.matches_profile(profile, actual):
                    return actual
            except (OSError, RuntimeError) as exc:
                last_error = exc
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise RuntimeError('Applied display profile did not match exact readback within 3 seconds') from last_error
            time.sleep(min(0.1, remaining))

    def validate_profile(self, profile):
        paths, modes = self._prepare(profile)
        flags = N.SDC_USE_SUPPLIED_DISPLAY_CONFIG | N.SDC_VALIDATE
        _check(self._api.set_config(paths, modes, flags), 'Validate display profile')
        return {'valid': True, 'code': 0, 'flags': flags, 'path_count': len(paths), 'mode_count': len(modes)}
