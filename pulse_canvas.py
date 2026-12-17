"""嵌入 Windows 详情面板的沪深成交额双图。"""
import tkinter as tk

from pulse_plot import PulsePlot


class PulseCanvas(PulsePlot, tk.Canvas):
    def __init__(self, parent, bg):
        super().__init__(parent, width=540, height=266, bg=bg, highlightthickness=0)
        self.days = None
        self.failed = False
        self.bind('<Configure>', lambda _: self.draw())
        self.bind('<Motion>', self.inspect)
        self.bind('<Leave>', lambda _: self.inspect())

    def render(self, pulse):
        if self.days is not pulse.days or self.failed != pulse.error:
            self.days, self.failed = pulse.days, pulse.error
            self.draw()

    def label(self, x, y, text, color='#a9b9cc', anchor='w', **kwargs):
        self.create_text(x, y, text=text, fill=color, anchor=anchor,
                         font=('Microsoft YaHei', 9), **kwargs)

    def plot_width(self):
        return self.winfo_width()
