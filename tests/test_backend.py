"""Read-only native integration is separate; unit API doubles never apply displays."""
import ctypes as C
import importlib.util
import unittest


class NativeLayoutTests(unittest.TestCase):
    def test_checked_windows_layouts(self):
        self.assertIsNotNone(importlib.util.find_spec('native_types'), 'native CCD types are missing')
        import native_types as N
        expected = {'PATH': 72, 'MODE': 64, 'TARGET_NAME': 420, 'SOURCE_NAME': 84,
                    'DEVMODE': 220, 'DISPLAY': 840, 'PREFERRED_MODE': 80}
        self.assertEqual({name: C.sizeof(getattr(N, name)) for name in expected}, expected)
        self.assertEqual(N.DEVMODE.dmPelsWidth.offset, 172)


import copy
import base64
import json
from unittest.mock import patch
import native_types as N


def route(identity, source_id, *, active=True, kind='physical', portrait=False, adapter=10):
    p = N.PATH()
    p.sourceInfo.adapterId = N.LUID(adapter, 0)
    p.sourceInfo.id = source_id
    p.sourceInfo.modeInfoIdx = 0
    p.targetInfo.adapterId = N.LUID(adapter, 0)
    p.targetInfo.id = source_id + 100
    p.targetInfo.modeInfoIdx = 1
    p.targetInfo.targetAvailable = True
    p.targetInfo.rotation = 2 if portrait else 1
    p.targetInfo.scaling = 1
    p.targetInfo.refreshRate = N.RATIONAL(60 if portrait or kind == 'mttvdd' else 143981, 1 if portrait or kind == 'mttvdd' else 1000)
    p.flags = int(active)
    sm, tm = N.MODE(), N.MODE()
    sm.infoType, sm.id, sm.adapterId = 1, source_id, p.sourceInfo.adapterId
    sm.sourceMode.width, sm.sourceMode.height, sm.sourceMode.pixelFormat = 1920, 1080, 4
    sm.sourceMode.position = N.POINT(-1080, -1289) if portrait else N.POINT(0, 0)
    tm.infoType, tm.id, tm.adapterId = 2, p.targetInfo.id, p.targetInfo.adapterId
    tm.targetMode.activeSize = N.REGION(1920, 1080)
    tm.targetMode.totalSize = N.REGION(2200, 1125)
    tm.targetMode.pixelRate = 148500000
    tm.targetMode.vSyncFreq = N.RATIONAL(60, 1)
    return {'path': p, 'source_mode': sm, 'target_mode': tm,
            'monitor_path': identity, 'name': identity, 'kind': kind,
            'source_name': 'DISPLAY' + str(source_id),
            'desktop': {'width': 1080 if portrait else 1920, 'height': 1920 if portrait else 1080,
                        'x': -1080 if portrait else 0, 'y': -1289 if portrait else 0,
                        'rotation_degrees': 90 if portrait else 0, 'hz': 60 if portrait or kind == 'mttvdd' else 143.981,
                        'primary': not portrait},
            'preferred': None}


class FakeAPI:
    def __init__(self, routes):
        self.routes, self.calls = routes, []
        self.code = 0

    def snapshot(self):
        return self.routes

    def set_config(self, paths, modes, flags):
        self.calls.append((bytes(paths), bytes(modes), flags))
        return self.code


class StatusTests(unittest.TestCase):
    def test_status_uses_actual_portrait_geometry_and_stable_fingerprint(self):
        self.assertIsNotNone(importlib.util.find_spec('display_backend'), 'backend is missing')
        from display_backend import DisplayBackend
        api = FakeAPI([route('LG', 0), route('HG', 1, portrait=True), route('VDD', 0, active=False, kind='mttvdd', adapter=20)])
        backend = DisplayBackend(api=api)
        state = backend.status()
        self.assertEqual(state['mode'], 'home')
        self.assertEqual(state['connected_physical_count'], 2)
        self.assertTrue(state['vdd_available'])
        hg = next(o for o in state['outputs'] if o['monitor_path'] == 'HG')
        self.assertEqual((hg['width'], hg['height'], hg['x'], hg['y'], hg['rotation_degrees']), (1080, 1920, -1080, -1289, 90))
        api.routes.reverse()
        self.assertEqual(state['fingerprint'], backend.status()['fingerprint'])
        self.assertEqual(api.calls, [])


    def test_partial_physical_is_mixed_and_remote_is_exclusively_one_mttvdd(self):
        from display_backend import DisplayBackend
        lg, hg, vdd = route('LG', 0), route('HG', 1, active=False, portrait=True), route('VDD', 0, active=False, kind='mttvdd', adapter=20)
        api = FakeAPI([lg, hg, vdd])
        b = DisplayBackend(api=api)
        self.assertEqual(b.status()['mode'], 'mixed')
        with self.assertRaises(ValueError):
            b.capture_profile('home')
        lg['path'].flags = 0
        vdd['path'].flags = 1
        self.assertEqual(b.status()['mode'], 'remote')
        self.assertEqual(b.capture_profile('remote')['mode'], 'remote')
        lg['path'].flags = 1
        self.assertEqual(b.status()['mode'], 'mixed')
        api.routes = []
        self.assertEqual(b.status()['mode'], 'unknown')

    def test_native_classification_requires_exact_mtt_hardware_id(self):
        from display_backend import _kind
        self.assertEqual(_kind('Root\\MttVDD', 16), 'mttvdd')
        self.assertEqual(_kind('Root\\MttVDD-pretender', 16), 'other_virtual')
        self.assertEqual(_kind('PCI\\TEST', 5), 'physical')
        self.assertEqual(_kind('PCI\\TEST', 16), 'other_virtual')


class ProfileTests(unittest.TestCase):
    def test_capture_preserves_raw_rotated_timings_and_rejects_wrong_mode(self):
        from display_backend import DisplayBackend
        routes = [route('LG', 0), route('HG', 1, portrait=True)]
        backend = DisplayBackend(api=FakeAPI(routes))
        self.assertTrue(hasattr(backend, 'capture_profile'), 'profile capture is missing')
        profile = json.loads(json.dumps(backend.capture_profile('home')))
        self.assertEqual(profile['version'], 1)
        self.assertEqual(profile['mode'], 'home')
        self.assertEqual(len(profile['outputs']), 2)
        hg = next(o for o in profile['outputs'] if o['monitor_path'] == 'HG')
        self.assertEqual(hg['actual']['height'], 1920)
        raw = N.MODE.from_buffer_copy(base64.b64decode(hg['source_mode']))
        self.assertEqual(raw.sourceMode.height, 1080)
        self.assertEqual(base64.b64decode(hg['target_mode']), bytes(routes[1]['target_mode']))
        with self.assertRaises(ValueError):
            backend.capture_profile('remote')
        routes[1]['path'].sourceInfo.id = 0
        with self.assertRaisesRegex(ValueError, '[Cc]lon'):
            backend.capture_profile('home')


    def test_validate_remaps_every_path_and_mode_identity_with_distinct_sources(self):
        from display_backend import DisplayBackend
        saved = DisplayBackend(api=FakeAPI([route('LG', 0), route('HG', 1, portrait=True)])).capture_profile('home')
        routes = []
        for identity in ('LG', 'HG'):
            for sid in (0, 1, 2):
                r = route(identity, sid, portrait=identity == 'HG', adapter=999)
                r['path'].targetInfo.id = 700 if identity == 'LG' else 701
                routes.append(r)
        api = FakeAPI(routes)
        backend = DisplayBackend(api=api)
        self.assertTrue(hasattr(backend, 'validate_profile'), 'profile validation is missing')
        result = backend.validate_profile(saved)
        self.assertTrue(result['valid'])
        self.assertEqual(api.calls[0][2], N.SDC_USE_SUPPLIED_DISPLAY_CONFIG | N.SDC_VALIDATE)
        paths = (N.PATH * 2).from_buffer_copy(api.calls[0][0])
        modes = (N.MODE * 4).from_buffer_copy(api.calls[0][1])
        self.assertEqual({p.sourceInfo.id for p in paths}, {0, 1})
        self.assertEqual({p.targetInfo.id for p in paths}, {700, 701})
        for p in paths:
            sm, tm = modes[p.sourceInfo.modeInfoIdx], modes[p.targetInfo.modeInfoIdx]
            self.assertEqual((sm.adapterId.LowPart, tm.adapterId.LowPart), (999, 999))
            self.assertEqual(sm.id, p.sourceInfo.id)
            self.assertEqual(tm.id, p.targetInfo.id)
        self.assertEqual(modes[0].sourceMode.position.y, -1289)
        self.assertEqual(modes[0].sourceMode.height, 1080)
        self.assertEqual(modes[1].targetMode.pixelRate, 148500000)


    def test_persisted_schema_is_bounded_consistent_and_fail_closed(self):
        from display_backend import DisplayBackend
        api = FakeAPI([route('LG', 0)])
        backend = DisplayBackend(api=api)
        profile = backend.capture_profile('home')
        mutations = [
            lambda p: p.update(version=True), lambda p: p.update(version=2),
            lambda p: p.update(mode='remote'), lambda p: p.update(extra='unexpected'),
            lambda p: p.update(outputs=[]), lambda p: p.update(outputs=p['outputs'] * 17),
            lambda p: p['outputs'][0].update(path='A' * 100000),
            lambda p: p['outputs'][0].update(path=p['outputs'][0]['path'] + 'AAAA'),
            lambda p: p['outputs'][0].update(source_mode='!!!!'),
            lambda p: p['outputs'][0].update(kind='mttvdd'),
            lambda p: p['outputs'][0].update(monitor_path='x' * 513),
            lambda p: p['outputs'][0].update(extra=1),
            lambda p: p['outputs'][0]['actual'].update(width=True),
            lambda p: p['outputs'][0]['actual'].update(height=40000),
            lambda p: p['outputs'][0]['actual'].update(x=1),
            lambda p: p['outputs'][0]['actual'].update(rotation_degrees=90),
            lambda p: p['outputs'][0]['actual'].update(hz=float('nan')),
            lambda p: p['outputs'][0]['actual'].update(hz=30),
            lambda p: p['outputs'][0]['actual'].update(primary=False),
        ]
        for mutate in mutations:
            bad = copy.deepcopy(profile)
            mutate(bad)
            with self.subTest(mutate=mutate):
                with self.assertRaises(ValueError):
                    backend.validate_profile(bad)
        for field, structure, change in [
            ('path', N.PATH, lambda x: setattr(x.sourceInfo, 'modeInfoIdx', 999)),
            ('path', N.PATH, lambda x: setattr(x.targetInfo, 'rotation', 0)),
            ('source_mode', N.MODE, lambda x: setattr(x, 'id', 999)),
            ('source_mode', N.MODE, lambda x: setattr(x, 'infoType', 2)),
            ('target_mode', N.MODE, lambda x: setattr(x.adapterId, 'LowPart', 99)),
        ]:
            bad = copy.deepcopy(profile)
            raw = structure.from_buffer_copy(base64.b64decode(bad['outputs'][0][field]))
            change(raw)
            bad['outputs'][0][field] = base64.b64encode(bytes(raw)).decode()
            with self.assertRaises(ValueError):
                backend.validate_profile(bad)
        self.assertEqual(api.calls, [])


    def test_fresh_allowlist_and_missing_monitor_reject_before_native_validation(self):
        from display_backend import DisplayBackend
        api = FakeAPI([route('LG', 0)])
        backend = DisplayBackend(api=api)
        home = backend.capture_profile('home')
        api.routes[0]['kind'] = 'other_virtual'
        with self.assertRaises(ValueError):
            backend.validate_profile(home)
        api.routes = []
        with self.assertRaisesRegex(ValueError, 'missing'):
            backend.validate_profile(home)
        api.routes = [route('LG', 0), route('HG', 1, portrait=True)]
        with self.assertRaises(ValueError):
            backend.validate_profile(home)
        self.assertEqual(api.calls, [])


    def test_default_remote_builds_validated_inactive_1080p60_without_apply(self):
        from display_backend import DisplayBackend
        vdd = route('VDD', 0, active=False, kind='mttvdd', adapter=20)
        api = FakeAPI([route('LG', 0), vdd])
        backend = DisplayBackend(api=api)
        self.assertTrue(hasattr(backend, 'default_remote_profile'), 'remote builder is missing')
        profile = backend.default_remote_profile()
        self.assertEqual(profile['mode'], 'remote')
        self.assertEqual(len(profile['outputs']), 1)
        expected = profile['outputs'][0]
        self.assertEqual(expected['monitor_path'], 'VDD')
        self.assertEqual(expected['actual'], {'width': 1920, 'height': 1080, 'x': 0, 'y': 0,
                                             'rotation_degrees': 0, 'hz': 60.0, 'primary': True})
        self.assertTrue(api.calls)
        self.assertTrue(all(c[2] == 0x60 for c in api.calls))
        paths = (N.PATH * 1).from_buffer_copy(api.calls[0][0])
        modes = (N.MODE * 2).from_buffer_copy(api.calls[0][1])
        self.assertEqual(paths[0].targetInfo.refreshRate.Numerator, 60)
        self.assertEqual(modes[1].targetMode.pixelRate, 148500000)
        self.assertFalse(vdd['path'].flags & 1)
        api.code = 87
        with self.assertRaises(OSError):
            backend.default_remote_profile()


    def test_matches_checks_complete_identity_geometry_primary_and_refresh(self):
        from display_backend import DisplayBackend
        backend = DisplayBackend(api=FakeAPI([route('LG', 0), route('HG', 1, portrait=True)]))
        profile, state = backend.capture_profile('home'), backend.status()
        self.assertTrue(hasattr(backend, 'matches_profile'), 'profile matching is missing')
        self.assertTrue(backend.matches_profile(profile, state))
        equivalent = copy.deepcopy(state)
        equivalent['outputs'].reverse()
        for o in equivalent['outputs']:
            o['monitor_path'] = o['monitor_path'].lower()
            if o['primary']:
                o['hz'] = 144
        self.assertTrue(backend.matches_profile(profile, equivalent))
        for key, value in [('width', 1080), ('height', 1200), ('x', 1), ('y', 2),
                           ('rotation_degrees', 180), ('hz', 60), ('primary', False),
                           ('monitor_path', 'different'), ('kind', 'mttvdd')]:
            bad = copy.deepcopy(state)
            bad['outputs'][1][key] = value
            with self.subTest(key=key):
                self.assertFalse(backend.matches_profile(profile, bad))
        bad = copy.deepcopy(state)
        bad['outputs'].append(copy.deepcopy(bad['outputs'][0]))
        self.assertFalse(backend.matches_profile(profile, bad))
        self.assertFalse(backend.matches_profile(profile, {'mode': 'home'}))


    def test_apply_validates_then_applies_and_saves_only_after_exact_readback(self):
        from display_backend import DisplayBackend
        home, vdd = route('LG', 0), route('VDD', 0, active=False, kind='mttvdd', adapter=20)
        api = FakeAPI([home, vdd])
        backend = DisplayBackend(api=api)
        profile = backend.default_remote_profile()
        api.calls.clear()
        expected = backend._status([route('VDD', 0, kind='mttvdd', adapter=20)])
        old = backend.status()
        self.assertTrue(hasattr(backend, 'apply_profile'), 'profile apply is missing')
        with patch.object(backend, 'status', side_effect=[old, expected]) as readback, patch('display_backend.time.sleep') as sleep:
            self.assertEqual(backend.apply_profile(profile), expected)
            self.assertEqual(readback.call_count, 2)
            sleep.assert_called_once()
        self.assertEqual([c[2] for c in api.calls], [0x60, 0x2a0])
        self.assertEqual(api.calls[0][:2], api.calls[1][:2])


    def test_apply_retries_transient_readback_errors_but_times_out_fail_closed(self):
        from display_backend import DisplayBackend
        api = FakeAPI([route('LG', 0)])
        backend = DisplayBackend(api=api)
        profile, expected = backend.capture_profile('home'), backend.status()
        with patch.object(backend, 'status', side_effect=[RuntimeError('transient CCD update'), expected]), patch('display_backend.time.sleep'):
            self.assertEqual(backend.apply_profile(profile), expected)
        with patch.object(backend, 'status', return_value={'mode': 'unknown', 'outputs': []}), patch('display_backend.time.monotonic', side_effect=[0, 1, 3]), patch('display_backend.time.sleep') as sleeper:
            with self.assertRaisesRegex(RuntimeError, '3 seconds'):
                backend.apply_profile(profile)
            self.assertEqual(sleeper.call_count, 1)
        api.calls.clear()
        api.code = 5
        with self.assertRaises(PermissionError):
            backend.apply_profile(profile)
        self.assertEqual(len(api.calls), 1)
        self.assertEqual(api.calls[0][2], 0x60)


    def test_capture_refuses_inconsistent_devmode_and_raw_rotation(self):
        from display_backend import DisplayBackend
        routes = [route('LG', 0), route('HG', 1, portrait=True)]
        routes[1]['desktop']['rotation_degrees'] = 0
        with self.assertRaises(ValueError):
            DisplayBackend(api=FakeAPI(routes)).capture_profile('home')


    def test_remap_solves_competing_sources_when_saved_source_ids_disappear(self):
        from display_backend import DisplayBackend
        saved = DisplayBackend(api=FakeAPI([route('LG', 0), route('HG', 1, portrait=True)])).capture_profile('home')
        routes = []
        for identity, sids in [('HG', (7, 8)), ('LG', (7,))]:
            for sid in sids:
                r = route(identity, sid, portrait=identity == 'HG', adapter=77)
                r['path'].targetInfo.id = 300 if identity == 'LG' else 301
                routes.append(r)
        api = FakeAPI(routes)
        b = DisplayBackend(api=api)
        b.validate_profile(saved)
        paths = (N.PATH * 2).from_buffer_copy(api.calls[0][0])
        self.assertEqual([(p.targetInfo.id, p.sourceInfo.id) for p in paths], [(301, 8), (300, 7)])
        api.routes = [r for r in routes if r['path'].sourceInfo.id == 7]
        api.calls.clear()
        with self.assertRaisesRegex(ValueError, 'independent'):
            b.validate_profile(saved)
        self.assertEqual(api.calls, [])

    def test_extreme_json_refresh_integer_is_rejected_as_invalid_profile(self):
        from display_backend import DisplayBackend
        backend = DisplayBackend(api=FakeAPI([route('LG', 0)]))
        p = backend.capture_profile('home')
        p['outputs'][0]['actual']['hz'] = 10 ** 1000
        with self.assertRaises(ValueError):
            backend.validate_profile(p)


    def test_match_rejects_malformed_status_values_without_exceptions(self):
        from display_backend import DisplayBackend
        b = DisplayBackend(api=FakeAPI([route('LG', 0)]))
        p, state = b.capture_profile('home'), b.status()
        for field, value in [('hz', 10 ** 1000), ('width', True), ('x', False), ('primary', 1)]:
            bad = copy.deepcopy(state)
            bad['outputs'][0][field] = value
            with self.subTest(field=field):
                self.assertFalse(b.matches_profile(p, bad))


if __name__ == '__main__':
    unittest.main()
