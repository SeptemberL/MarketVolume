"""沪深分钟成交额（亿元）和突发放量监控。"""
import json
import math
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime

from volume_core import _http

THRESHOLD = 2.0
TIMES = [f'{m//60:02}{m%60:02}' for m in
         (*range(570, 691), *range(781, 901))]


def fetch_days(code):
    url = 'https://web.ifzq.gtimg.cn/appstock/app/day/query?code=' + code
    days = json.loads(_http(url, retries=1, timeout=8))['data'][code]['data']
    result = {}
    for day in days:
        rows = {}
        for line in day['data']:
            fields = line.split()
            if len(fields) >= 4:
                value = float(fields[3]) / 1e8
                if math.isfinite(value) and value >= 0:
                    rows[fields[0]] = value
        if rows:
            datetime.strptime(day['date'], '%Y%m%d')
            result[day['date']] = rows
    return result


def series(sh, sz, date, cutoff):
    # 09:30 为开盘基数，13:00 重复上午收盘值。
    a, b = sh[date], sz[date]
    total = [a[t] + b[t] if t <= cutoff and t in a and t in b else None
             for t in TIMES]
    bars = [None]
    spikes = {}
    for i, (prev, cur) in enumerate(zip(total, total[1:]), 1):
        value = cur - prev if None not in (prev, cur) and cur >= prev else None
        bars.append(value)
        if value is None or i < 6 or 121 <= i < 126:
            continue
        base = bars[i-5:i]
        if None not in base and min(base) > 0:
            ratio = value / (sum(base) / 5)
            if ratio >= THRESHOLD or math.isclose(ratio, THRESHOLD):
                spikes[i] = ratio
    return dict(date=date, total=total, bars=bars, spikes=spikes)


def snapshot(sh, sz, now):
    dates = sorted(sh.keys() & sz.keys())
    if not dates or dates[-1] != max(sh) or dates[-1] != max(sz):
        raise ValueError('沪深日期未对齐')
    today = now.strftime('%Y%m%d')
    return [series(sh, sz, d, now.strftime('%H%M') if d == today else '1500')
            for d in dates[-2:]]


def message(day, i):
    t = TIMES[i]
    return (f"{t[:2]}:{t[2:]}  成交 {day['bars'][i]:.1f} 亿"
            f"  ·  前5分钟均值的 {day['spikes'][i]:.2f} 倍")


class Pulse:
    def __init__(self):
        self.enabled = True
        self.days = []
        self.error = False
        self.sent = None
        self.worker = None
        self.next_run = 0

    def _load(self):
        try:
            with ThreadPoolExecutor(2) as pool:
                sh, sz = pool.map(fetch_days, ('sh000001', 'sz399106'))
            self.days = snapshot(sh, sz, datetime.now())
            self.error = False
        except Exception:
            self.error = True

    def tick(self):
        if self.worker and self.worker.is_alive():
            return
        now = datetime.now()
        if self.worker:
            self.worker = None
            if self.days and not self.error:
                return self.alert(self.days[-1], now)
        if time.monotonic() >= self.next_run:
            t = now.strftime('%H%M')
            active = now.weekday() < 5 and ('0930' <= t <= '1131' or '1300' <= t <= '1501')
            self.next_run = time.monotonic() + (20 if active or self.error else 60)
            self.worker = threading.Thread(target=self._load, daemon=True)
            self.worker.start()

    def alert(self, day, now):
        t = now.strftime('%H%M')
        if now.weekday() >= 5 or day['date'] != now.strftime('%Y%m%d') or t not in TIMES:
            return
        i = TIMES.index(t)
        key = (day['date'], i)
        if i in day['spikes'] and key != self.sent:
            self.sent = key
            if self.enabled:
                return message(day, i)

    def toggle(self):
        self.enabled = not self.enabled
