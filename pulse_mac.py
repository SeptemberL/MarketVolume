"""状态栏菜单内的原生量能图，无需 Tk 或浏览器。"""
from functools import lru_cache
from types import SimpleNamespace

from AppKit import (NSBezierPath, NSColor, NSFont, NSFontAttributeName,
                    NSForegroundColorAttributeName, NSRectFill, NSTrackingArea,
                    NSTrackingActiveAlways, NSTrackingMouseEnteredAndExited,
                    NSTrackingMouseMoved, NSView)
from Foundation import NSMakeRect, NSString

from pulse_plot import PulsePlot


@lru_cache(maxsize=32)
def color(hex_value):
    r, g, b = bytes.fromhex(hex_value[1:])
    return NSColor.colorWithCalibratedRed_green_blue_alpha_(r/255, g/255, b/255, 1)


class MacPlot(PulsePlot):
    def __init__(self, pulse, width):
        self.days, self.failed = pulse.days, pulse.error
        self.width = width

    def plot_width(self):
        return self.width

    def delete(self, tag):
        # AppKit 每次重绘整张图，旧图层无需单独移除。
        pass

    def label(self, x, y, text, ink='#a9b9cc', anchor='w', **kwargs):
        attrs = {NSFontAttributeName: NSFont.systemFontOfSize_(12),
                 NSForegroundColorAttributeName: color(ink)}
        string = NSString.stringWithString_(text)
        size = string.sizeWithAttributes_(attrs)
        x -= size.width * {'w': 0, 'center': .5, 'e': 1}[anchor]
        string.drawAtPoint_withAttributes_((x, y-size.height/2), attrs)

    def create_line(self, x1, y1, x2, y2, fill, width=1, **kwargs):
        color(fill).setStroke()
        path = NSBezierPath.bezierPath()
        path.setLineWidth_(width)
        path.moveToPoint_((x1, y1))
        path.lineToPoint_((x2, y2))
        path.stroke()

    def create_oval(self, x1, y1, x2, y2, fill, **kwargs):
        color(fill).setFill()
        NSBezierPath.bezierPathWithOvalInRect_(NSMakeRect(x1, y1, x2-x1, y2-y1)).fill()


class VolumePulseView(NSView):
    def isFlipped(self):
        return True

    def drawRect_(self, rect):
        color('#141f30').setFill()
        NSRectFill(self.bounds())
        MacPlot(self.pulse, self.bounds().size.width).draw(self.pointer)

    def mouseMoved_(self, event):
        point = self.convertPoint_fromView_(event.locationInWindow(), None)
        self.pointer = SimpleNamespace(x=point.x)
        self.setNeedsDisplay_(True)

    def mouseExited_(self, event):
        self.pointer = None
        self.setNeedsDisplay_(True)


def chart_view(pulse):
    view = VolumePulseView.alloc().initWithFrame_(NSMakeRect(0, 0, 540, 266))
    view.pulse = pulse
    view.pointer = None
    flags = NSTrackingActiveAlways | NSTrackingMouseEnteredAndExited | NSTrackingMouseMoved
    view.addTrackingArea_(NSTrackingArea.alloc().initWithRect_options_owner_userInfo_(
        view.bounds(), flags, view, None))
    return view
