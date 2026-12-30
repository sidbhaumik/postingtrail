"""Runs the demo inside a web page, using Python compiled to WebAssembly. worker.js calls reply()."""
import concurrent.futures
import json


class OneAtATime:
    """Browsers can't start Python threads, so the two AI judges' saved votes are read in turn."""
    def __init__(self, max_workers=None):
        pass

    def __enter__(self):
        return self

    def __exit__(self, *_):
        pass

    def submit(self, work, *args, **kwargs):
        future = concurrent.futures.Future()
        try:
            future.set_result(work(*args, **kwargs))
        except Exception as exc:
            future.set_exception(exc)
        return future

    def map(self, work, *items):
        return [work(*values) for values in zip(*items)]


concurrent.futures.ThreadPoolExecutor = OneAtATime  # Before the application imports it.

from server import Demo, Replay, answer  # noqa: E402

replay = Replay()
demo = Demo(replay, replay.recorded_at)


def reply(name, body):
    status, result = answer(demo, name, json.loads(body))
    return json.dumps([status, result])
