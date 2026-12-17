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
from volume_pulse import TIMES, series


class RefreshTests(unittest.TestCase):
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
                app.root.destroy()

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
                app.root.destroy()
