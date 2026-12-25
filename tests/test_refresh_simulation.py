"""Simulated Windows display stack driven through the real backend and controller.

Only the CCD boundary (snapshot / set_config) is fake. No real display is changed.
"""
import json
import tempfile
import unittest
from pathlib import Path

import native_types as N
from controller import Controller, rollback_watchdog
from display_backend import DisplayBackend
from test_backend import route
from test_controller import Clock, ROOT

HIGH = 143.981


class FakeWindows:
    def __init__(self, adapter=10):
        self.adapter, self.force_home_hz, self.applies = adapter, None, []
        self.monitors = {'LG': dict(kind='physical', target=100, adapter=adapter),
                         'HG': dict(kind='physical', target=101, adapter=adapter),
                         'VDD': dict(kind='mttvdd', target=200, adapter=adapter + 1)}
        self.active = {}
        for name, sid in (('LG', 0), ('HG', 1)):
            r = route(name, sid, portrait=name == 'HG', adapter=adapter)
            if name == 'LG':
                r['target_mode'].targetMode.vSyncFreq = N.RATIONAL(143981, 1000)
            self.active[name] = (sid, bytes(r['path']), bytes(r['source_mode']), bytes(r['target_mode']))

    def snapshot(self):
        routes = []
        for name, m in self.monitors.items():
            for sid in ((0,) if name == 'VDD' else (0, 1)):
                live = self.active.get(name)
                on = live is not None and live[0] == sid
                r = route(name, sid, active=on, kind=m['kind'], adapter=m['adapter'])
                r['source_name'] = f"DISPLAY{m['adapter']}-{sid}"
                if on:
                    p = N.PATH.from_buffer_copy(live[1])
                    r['source_mode'], r['target_mode'] = N.MODE.from_buffer_copy(live[2]), N.MODE.from_buffer_copy(live[3])
                    s, rate = r['source_mode'].sourceMode, p.targetInfo.refreshRate
                    turned = p.targetInfo.rotation in (2, 4)
                    r['desktop'] = {'width': s.height if turned else s.width, 'height': s.width if turned else s.height,
                                    'x': s.position.x, 'y': s.position.y, 'rotation_degrees': (p.targetInfo.rotation - 1) * 90,
                                    'hz': rate.Numerator / rate.Denominator, 'primary': s.position.x == s.position.y == 0}
                else:
                    p, r['source_mode'], r['target_mode'], r['desktop'] = r['path'], None, None, None
                p.sourceInfo.adapterId = p.targetInfo.adapterId = N.LUID(m['adapter'], 0)
                p.sourceInfo.id, p.targetInfo.id = sid, m['target']
                p.flags = int(on)
                r['path'] = p
                routes.append(r)
        return routes

    def set_config(self, paths, modes, flags):
        if flags & N.SDC_VALIDATE:
            return 0
        assert flags & N.SDC_APPLY
        active, sent = {}, {}
        for p in paths:
            name = next(n for n, m in self.monitors.items() if (m['target'], m['adapter']) == (p.targetInfo.id, p.targetInfo.adapterId.LowPart))
            sm, tm = modes[p.sourceInfo.modeInfoIdx], modes[p.targetInfo.modeInfoIdx]
            rate, sync = p.targetInfo.refreshRate, tm.targetMode.vSyncFreq
            sent[name] = (rate.Numerator / rate.Denominator, sync.Numerator / sync.Denominator)
            active[name] = (p.sourceInfo.id, bytes(p), bytes(sm), bytes(tm))
        self.active = active
        self.applies.append(sent)
        if self.force_home_hz and 'LG' in active:
            self.external_hz(self.force_home_hz)
        return 0

    def external_hz(self, hz):
        """Another program or Windows changes the LG refresh rate."""
        sid, p, sm, tm = self.active['LG']
        p, tm = N.PATH.from_buffer_copy(p), N.MODE.from_buffer_copy(tm)
        p.targetInfo.refreshRate = tm.targetMode.vSyncFreq = N.RATIONAL(round(hz * 1000), 1000)
        self.active['LG'] = (sid, bytes(p), sm, bytes(tm))

    def hz(self):
        return {r['monitor_path']: r['desktop']['hz'] for r in self.snapshot() if r['path'].flags & 1}


class RefreshSimulation(unittest.TestCase):
    HOME = {'LG': HIGH, 'HG': 60.0}

    def setUp(self):
        temp = tempfile.TemporaryDirectory(dir=ROOT / 'tests')
        self.addCleanup(temp.cleanup)
        self.data, self.clock, self.win = Path(temp.name), Clock(), FakeWindows()
        self.ctl = self.start()

    def start(self):
        self.backend = DisplayBackend(api=self.win)
        ctl = Controller(self.backend, self.data, clock=self.clock, monotonic=self.clock,
                         spawn_watchdog=lambda tx: None, start_worker=False)
        self.addCleanup(ctl.close)
        return ctl

    def go(self, mode):
        self.ctl.switch(mode)
        self.ctl.confirm()
        self.run_for(10)

    def run_for(self, seconds):
        for _ in range(seconds):
            self.clock.now += 1
            self.ctl.tick()

    def saved_hz(self):
        home = json.loads((self.data / 'profiles.json').read_text(encoding='utf-8'))['home']
        return {o['monitor_path']: o['actual']['hz'] for o in home['outputs']}

    def test_ten_clean_round_trips(self):
        for _ in range(10):
            self.go('remote')
            self.assertEqual(self.win.hz(), {'VDD': 60.0})
            self.go('home')
            self.assertEqual(self.win.hz(), self.HOME)
        self.assertEqual(self.win.applies[-1]['LG'], (HIGH, HIGH))

    def test_drop_before_leaving_home(self):
        self.win.external_hz(60)
        self.go('remote')
        self.go('home')
        self.assertEqual(self.win.hz(), self.HOME)

    def test_drop_while_guarding_home_then_round_trip(self):
        self.go('remote')
        self.go('home')
        self.win.external_hz(60)
        self.run_for(30)
        self.assertEqual(self.saved_hz(), self.HOME)
        self.go('remote')
        self.go('home')
        self.assertEqual(self.win.hz(), self.HOME)

    def test_restart_and_new_adapter_ids_while_remote(self):
        self.go('remote')
        self.ctl.close()
        sid, p, sm, tm = self.win.active['VDD']
        self.win = FakeWindows(adapter=70)
        # After a restart Windows reports every structure with the new adapter ID.
        p, sm, tm = N.PATH.from_buffer_copy(p), N.MODE.from_buffer_copy(sm), N.MODE.from_buffer_copy(tm)
        fresh = N.LUID(self.win.monitors['VDD']['adapter'], 0)
        p.sourceInfo.adapterId = p.targetInfo.adapterId = sm.adapterId = tm.adapterId = fresh
        self.win.active = {'VDD': (sid, bytes(p), bytes(sm), bytes(tm))}
        self.ctl = self.start()
        self.go('home')
        self.assertEqual(self.win.hz(), self.HOME)

    def test_timeout_and_watchdog_restore_high_refresh(self):
        self.ctl.switch('remote')
        self.clock.now += 31
        self.ctl.tick()
        self.assertEqual(self.win.hz(), self.HOME)
        self.ctl.switch('remote')
        rollback_watchdog(self.backend, self.data, self.ctl._pending['id'])
        self.assertEqual(self.win.hz(), self.HOME)

    def test_already_polluted_profile_needs_one_explicit_save(self):
        self.win.external_hz(60)
        self.ctl.save_current()
        self.go('remote')
        self.go('home')
        self.assertEqual(self.win.hz()['LG'], 60)
        self.win.external_hz(HIGH)
        self.ctl.save_current()
        self.go('remote')
        self.go('home')
        self.assertEqual(self.win.hz(), self.HOME)


if __name__ == '__main__':
    unittest.main()
