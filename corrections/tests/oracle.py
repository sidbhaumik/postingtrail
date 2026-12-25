"""Expected results in plain Python, using the original engine's classify(). Shares no code with core.py."""
from collections import defaultdict

from engine import DEFAULTS, classify


def newest(rows, key):
    found = defaultdict(list)
    for row in rows:
        kept = found[key(row)]
        if kept and row['revision'] > kept[0]['revision']:
            kept.clear()
        if not kept or row['revision'] == kept[0]['revision'] and row not in kept:
            kept.append(row)
    return found


def expected(records, now):
    """Return {(batch, account, purchase): (outcome, cleared, posted)} for valid records."""
    events = newest([r for r in records if r['kind'] == 'event'], lambda r: (r['side'], r['event_id']))
    manifests = newest([r for r in records if r['kind'] == 'manifest'], lambda r: (r['batch_id'], r['side']))
    groups, batches, conflicts, bad_batches = defaultdict(lambda: ([], [])), defaultdict(list), set(), set()
    for versions in events.values():
        for r in versions:
            if r.get('voided') and len(versions) == 1:
                continue
            key = (r['batch_id'], r['account_id'], r['purchase_ref'])
            groups[key][r['side'] == 'P'].append(dict(r, amount_cents=r['cents'], posting_id=r['event_id']))
            batches[r['batch_id'], r['side']].append(r['cents'])
            if len(versions) > 1:
                conflicts.add(key)
                bad_batches.add(r['batch_id'])

    def verified(batch):
        return batch not in bad_batches and all(
            [(m['expected_rows'], m['expected_cents']) for m in manifests.get((batch, side), [])]
            == [(len(batches[batch, side]), sum(batches[batch, side]))] for side in 'CP')

    return {key: ('Source conflict' if key in conflicts else classify(c, p, verified(key[0]), now, DEFAULTS),
                  sum(r['cents'] for r in c), sum(r['cents'] for r in p)) for key, (c, p) in groups.items()}
