import threading
import time


class BackgroundData:
    """每种附加数据只运行一个请求，按交易日隔离结果。"""
    def __init__(self):
        self.cache = {}
        self.jobs = {}

    def __call__(self, name, key, ttl, fetch):
        old_key, expires, data = self.cache.get(name, (None, 0, None))
        if old_key != key:
            data, expires = None, 0
        if time.monotonic() < expires or (name in self.jobs and self.jobs[name].is_alive()):
            return data

        def load():
            try:
                value = fetch()
            except Exception:
                value = None
            if name == 'daily' and (not value or len(value) < 2 or value[-1][0] != key):
                value = None
            self.cache[name] = (key, time.monotonic() + (ttl if value else 10), value)

        self.jobs[name] = threading.Thread(target=load, daemon=True)
        self.jobs[name].start()
        return data
