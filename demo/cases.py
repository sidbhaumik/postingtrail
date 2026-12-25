"""The application's own case rules, with events kept in memory instead of PostgreSQL."""
import json
import sys
from threading import RLock
from types import ModuleType

try:
    import psycopg  # noqa: F401
except ImportError:
    # operations.py imports the driver at the top. The demo never connects, so names are enough.
    for name in ('psycopg', 'psycopg.types', 'psycopg.types.json'):
        sys.modules[name] = ModuleType(name)
    sys.modules['psycopg.types.json'].Jsonb = lambda value: value

from datetime import datetime, timezone
from operations import Conflict, Desk  # noqa: F401


class Memory:
    """Answers the three statements Desk.perform sends. Each `with` block is one transaction."""
    def __init__(self):
        self.events, self.pending, self.lock = {}, {}, RLock()

    def __call__(self):
        return self

    def __enter__(self):
        self.lock.acquire()
        self.pending = {}
        return self

    def __exit__(self, failed, *_):
        if not failed:
            self.events.update(self.pending)
        self.pending = {}
        self.lock.release()

    def execute(self, statement, values=()):
        if statement.startswith('SELECT pg_advisory_xact_lock'):
            return []
        if statement.startswith('SELECT ref,version,data'):
            return [(*key, json.loads(event)) for key, event in sorted(self.events.items())]
        if statement.startswith('INSERT INTO rq_case_events'):
            ref, version, event = values
            if (ref, version) in self.events or (ref, version) in self.pending:
                raise RuntimeError('Case history is append-only')
            self.pending[ref, version] = json.dumps(getattr(event, 'obj', event))
            return []
        raise RuntimeError('operations.py sent a new statement. Update demo/cases.py.')


class MemoryDesk(Desk):
    def __init__(self):
        self.connection = Memory()
        self.clock = lambda: datetime.now(timezone.utc)
