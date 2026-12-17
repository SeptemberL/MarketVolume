"""Windows 悬浮框的慢请求与失败重试回归测试。"""
import threading
import tempfile
from pathlib import Path
import time
from datetime import datetime
import unittest
from unittest.mock import patch

import volume_float_win as win
import volume_core
import settings_win
from volume_pulse import TIMES, series


class RefreshTests(unittest.TestCase):
    @staticmethod
    def close_window(app):
        app.root.update_idletasks()
        for callback in app.root.tk.call('after', 'info'):
            app.root.after_cancel(callback)
        app.root.destroy()

    def test_minimal_rotation_and_settings(self):
        with tempfile.TemporaryDirectory() as tmp, \
                patch.object(volume_core, 'SETTINGS_FILE', str(Path(tmp) / 'settings.json')), \
                patch.object(win, 'COMPACT_FILE', str(Path(tmp) / 'compact')), \
                patch.object(win, 'MINIMAL_FILE', str(Path(tmp) / 'minimal')), \
                patch.object(win.Pulse, 'tick', return_value=None), \
                patch.object(win.VolumeFloatWin, 'refresh'), \
                patch.object(win.tk.Tk, 'mainloop'):
            Path(volume_core.SETTINGS_FILE).write_text('{"cycle_sec":12,"stocks":[]}')
            app = win.VolumeFloatWin(expanded=True)
            try:
                app.root.withdraw()
                self.assertEqual(app._settings['minimal_sec'], 6)
                self.assertEqual(app._settings['opacity'], 96)
                app.ctx_menu.invoke('极简模式')
                self.close_window(app)
                app = win.VolumeFloatWin()
                app.root.withdraw()
                self.assertTrue(app._minimal)
                app.ctx_menu.invoke('展开/收起详情')
                self.assertFalse(app._minimal)
                self.assertTrue(app._expanded)
                pane = win.tk.Toplevel(app.root)
                pane.withdraw()
                settings = settings_win.SettingsWin(pane)
                settings.var_opacity.set(55)
                settings.var_minimal.set('7')
                settings._save()
                app._reload_settings_if_changed()
                self.assertAlmostEqual(app.root.attributes('-alpha'), .55, places=2)
                self.assertEqual(app._settings['cycle_sec'], 12)
                self.assertEqual(app._settings['minimal_sec'], 7)
                app._last_snapshot = dict(phase='closed', amount_diff_wan=-250000,
                                          indices=[dict(code=k, price=3000, change_pct=-1)
                                                   for k in volume_core.INDEX_CODES])
                app.ctx_menu.invoke('极简模式')
                self.assertTrue(app._minimal)
                self.assertTrue(Path(win.MINIMAL_FILE).exists())
                self.assertFalse(app._expanded)
                self.assertFalse(app.lbl_close.winfo_manager())
                self.assertFalse(app.lbl_status.winfo_manager())
                app._cycle_ts = 100
                for t, label in [(106, '上证'), (107, '创业板'), (114, '科创50'),
                                 (121, '缩量 25.0亿'), (128, '上证')]:
                    with patch.object(win.time, 'time', return_value=t):
                        app._tick_cycle()
                    self.assertTrue(app.seg_frame.winfo_children()[0]['text'].startswith(label))
                app._minimal_idx = 3
                self.assertEqual(app._minimal_parts(dict(amount_diff_wan=30000))[0][0], '放量 3.0亿')
                self.assertEqual(app._minimal_parts({})[0][0], '量能 --')
                app._last_snapshot = None
                app.ctx_menu.invoke('极简模式')
                self.assertFalse(app._minimal)
                self.assertFalse(Path(win.MINIMAL_FILE).exists())
                self.assertEqual(app.lbl_status.winfo_manager(), 'pack')
            finally:
                self.close_window(app)

    def test_double_click_title_and_chart(self):
        with tempfile.TemporaryDirectory() as tmp, \
                patch.object(win, 'COMPACT_FILE', str(Path(tmp) / 'compact')), \
                patch.object(win.Pulse, 'tick', return_value=None), \
                patch.object(win.VolumeFloatWin, 'refresh'), \
                patch.object(win.tk.Tk, 'mainloop'):
            app = win.VolumeFloatWin()
            try:
                app.root.attributes('-alpha', 0)
                app.root.update()
                for n, widget in enumerate((app.seg_frame.winfo_children()[0],
                                            app.chart, app.lbl_status)):
                    for stamp in (1000, 1100):
                        for action in ('ButtonPress', 'ButtonRelease'):
                            widget.event_generate(f'<{action}-1>', x=4, y=4, time=stamp+n*2000)
                    app.root.update()
                    self.assertEqual(app._expanded, n != 1)
                    self.assertEqual(app._compact, n == 1)
                    self.assertEqual(bool(app.detail_frame.winfo_ismapped()), n != 1)
            finally:
                self.close_window(app)

    def test_quote_without_history(self):
        quote = dict(time='20261217103000', amount_wan=12345, price=3600,
                     vol_hand=1000, change_pct=1, breakdown={})
        with patch.object(volume_core, 'fetch_realtime', return_value=quote):
            snap = volume_core.analyze(datetime(2026, 12, 17, 10, 30),
                                       background=lambda *args: None)
        self.assertEqual(snap['phase'], 'trading')
        self.assertEqual(snap['cur_amount_wan'], 12345)
        self.assertIsNone(snap['amount_diff_wan'])
        self.assertIsNone(snap['vol_ratio'])

    def test_slow_request_does_not_block_menu_or_duplicate_refresh(self):
        release = threading.Event()
        calls = []

        def slow_quote(**kwargs):
            calls.append(threading.get_ident())
            release.wait(3)
            raise TimeoutError('offline')

        with patch.object(win, 'analyze', slow_quote), \
                patch.object(win, 'REFRESH_RETRY', 1), \
                patch.object(win, 'REFRESH_SEC', 1), \
                patch.object(win.Pulse, 'tick', return_value=None), \
                patch.object(win.tk.Tk, 'mainloop'):
            app = win.VolumeFloatWin()
            try:
                app.root.withdraw()
                app.root.update()
                app.ctx_menu.invoke(0)
                self.assertTrue(app._expanded)
                days = {d: dict(zip(TIMES, range(241))) for d in ('20261216', '20261217')}
                app.pulse.days = [series(days, days, d, '1500') for d in days]
                app.chart.render(app.pulse)
                self.assertGreater(len(app.chart.find_all()), 720)
                app.chart.event_generate('<Motion>', x=54, y=120)
                app.refresh()
                self.assertTrue(app._refreshing)
                release.set()
                deadline = time.monotonic() + 4
                while app._fail_streak < 2 and time.monotonic() < deadline:
                    app.root.update()
                    time.sleep(.01)
                self.assertEqual(app._fail_streak, 2)
                self.assertEqual(len(calls), 2)
                self.assertNotIn(threading.get_ident(), calls)
            finally:
                release.set()
                self.close_window(app)
