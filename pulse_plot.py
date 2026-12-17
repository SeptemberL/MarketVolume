"""Shared intraday plot for Tk and AppKit."""
from volume_pulse import TIMES, THRESHOLD


class PulsePlot:
    def x(self, i):
        return 54 + i * self.step

    def draw(self, pointer=None):
        self.delete('all')
        if not self.days:
            self.label(14, 24, '沪深分时请求失败，自动重试中' if self.failed else '正在加载沪深分时…')
            return
        width = max(540, self.plot_width())
        self.step = (width - 78) / 240
        day = self.days[-1]
        self.label(10, 14, '沪深成交额 · 亿', '#f0f4fc')
        colors = ['#b9a2f5', '#50cbff'][-len(self.days):]
        for j, (d, color) in enumerate(zip(self.days, colors)):
            self.label(130 + 95*j, 14, '● ' + d['date'][4:6] + '/' + d['date'][6:], color)
        self.label(width-10, 14, '更新失败 · 旧数据' if self.failed else
                   f"爆量 ≥ {THRESHOLD:g}倍 · {len(day['spikes'])} 次", '#ff8989', 'e')
        top = max([1] + [n for d in self.days for n in d['total'] if n is not None])
        peak = max([1] + [n for n in day['bars'] if n is not None])
        for y, n in [(52, top), (102, top/2), (152, 0), (177, peak), (232, 0)]:
            self.label(48, y, f'{n:.0f}', anchor='e')
            self.create_line(54, y, self.x(240), y, fill='#364352')
        for i, t in [(0,'09:30'), (60,'10:30'), (120,'11:30 / 13:00'), (180,'14:00'), (240,'15:00')]:
            self.create_line(self.x(i), 52, self.x(i), 232, fill='#364352', dash=(2,4))
            self.label(self.x(i), 248, t, anchor='center')
        for d, color in zip(self.days, colors):
            prev = None
            for i, n in enumerate(d['total']):
                point = (self.x(i), 152-100*n/top) if n is not None else None
                if prev and point:
                    self.create_line(*prev, *point, fill=color, width=2)
                prev = point
        self.label(54, 164, '分钟增量', '#e4eaf1')
        for i, n in enumerate(day['bars']):
            if n is None:
                continue
            x, y = self.x(i), 232-55*n/peak
            color = '#e49598' if n >= (day['bars'][i-1] or 0) else '#44c6a3'
            if i in day['spikes']:
                color = '#ff5151'
                self.create_oval(x-3, y-6, x+3, y, fill=color, outline='')
            self.create_line(x, 232, x, y, fill=color, width=max(1, self.step-0.6))
        self.inspect(pointer)

    def inspect(self, event=None):
        self.delete('hover')
        if not self.days:
            return
        day = self.days[-1]
        i = max((i for i, v in enumerate(day['total']) if v is not None), default=0)
        if event:
            i = max(0, min(240, round((event.x-54)/self.step)))
            self.create_line(self.x(i), 48, self.x(i), 232, fill='#dae6f6', tags='hover')
        t = TIMES[i]
        def fmt(n):
            return '—' if n is None else f'{n:.1f}'
        text = f"{t[:2]}:{t[2:]}   累计 {fmt(day['total'][i])}   分钟 {fmt(day['bars'][i])}"
        if len(self.days) > 1:
            text += '   昨日同期 ' + fmt(self.days[0]['total'][i])
        if i in day['spikes']:
            text += f"   爆量 {day['spikes'][i]:.2f}×"
        self.label(10, 35, text, tags='hover')
