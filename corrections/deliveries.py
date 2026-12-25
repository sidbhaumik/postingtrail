"""Synthetic deliveries that tell one story: a posting that arrives late, then gets corrected.

The four story purchases use the identifiers and amounts of data-generator/generate.py, so the app
can show both datasets on one page. The other references are outside that replay's range.
"""
from datetime import datetime, timezone
import json
from pathlib import Path

CUTOFF = '2026-12-12T13:30:00Z'


def event(side, ref, cents, *, part=1, revision=1, batch='P18', cutoff=CUTOFF, **extra):
    number = int(ref.split('-')[1])
    row = dict(kind='event', side=side, event_id=f'CLR-{number}' if side == 'C' else f'POST-{ref}-{part}',
               revision=revision, batch_id=batch, account_id=str(6000 + (number - 104829) % 60),
               purchase_ref=ref, currency='USD', cents=cents)
    if side == 'C':
        row['cutoff'] = cutoff
    return dict(row, **extra)


def manifest(side, batch, rows, cents, revision=1):
    return dict(kind='manifest', side=side, batch_id=batch, revision=revision,
                expected_rows=rows, expected_cents=cents)


def story():
    """Yield (time received, file name, records) in the order the issuer received them."""
    at = lambda day, hour, minute=0: datetime(2026, 12, day, hour, minute, tzinfo=timezone.utc)
    others = [(f'TXN-{105000 + i}', 1000 + 37 * i) for i in range(20)]
    clear18 = [event('C', r, c) for r, c in others]
    clear18 += [event('C', 'TXN-104830', 12980), event('C', 'TXN-104831', 24500),
                event('C', 'TXN-104833', 1875, cutoff='2026-12-12T18:00:00Z')]
    post18 = [event('P', r, c) for r, c in others]
    post18 += [event('P', 'TXN-104830', 12480), event('P', 'TXN-104831', 24500),
               event('P', 'TXN-104831', 24500, part=2)]
    late = event('P', 'TXN-104829', 84999, batch='P17')
    total = lambda rows: sum(r['cents'] for r in rows)

    yield at(12, 14), '01_morning.json', [
        event('C', 'TXN-104829', 84999, batch='P17'), manifest('C', 'P17', 1, 84999),
        *clear18, manifest('C', 'P18', len(clear18), total(clear18)),
        *post18, manifest('P', 'P18', len(post18), total(post18))]
    yield at(12, 16), '02_p17_empty.json', [manifest('P', 'P17', 0, 0)]
    yield at(12, 17, 30), '03_p17_late_posting.json', [late, manifest('P', 'P17', 1, 84999, 2)]
    yield at(12, 19), '04_p17_sent_twice.json', [late, manifest('P', 'P17', 1, 84999, 2)]
    # The bank fixes one amount and withdraws the second $245 posting.
    yield at(14, 15), '05_p18_corrections.json', [
        event('P', 'TXN-104830', 12980, revision=2),
        event('P', 'TXN-104831', 24500, part=2, revision=2, voided=True),
        manifest('P', 'P18', len(post18) - 1, total(post18) + 500 - 24500, 2)]


def write(folder, name, records):
    """Write under a hidden name first, so a reader never sees half a file."""
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    partial = folder / ('_' + name)
    partial.write_text(''.join(json.dumps(r) + '\n' for r in records))
    partial.rename(folder / name)
