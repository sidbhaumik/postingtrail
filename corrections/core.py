"""Correction-aware reconciliation on Delta.

Files may arrive late, twice or out of order. Each run recalculates only the purchases
the new files can affect, and keeps every earlier decision with the period it was believed.
All steps can be retried: a file is recorded as processed only after its results are saved.
Use one writer per table prefix.
"""
from datetime import timezone

MAX_PARTS = 4  # Same default as prototype/engine.py. The parity test compares both.
KEY = ('batch_id', 'account_id', 'currency', 'purchase_ref')
KEYS = ', '.join(KEY)

LINE = """kind STRING, side STRING, event_id STRING, revision INT, voided BOOLEAN,
 batch_id STRING, account_id STRING, purchase_ref STRING, currency STRING, cents BIGINT,
 cutoff TIMESTAMP, reversal_of STRING, expected_rows BIGINT, expected_cents BIGINT"""

EVENT = f'event_key, side, event_id, revision, voided, {KEYS}, cents, cutoff, reversal_of, payload_hash'
MANIFEST = 'batch_id, side, revision, expected_rows, expected_cents, payload_hash'

TABLES = {
    'bronze': 'file STRING, line STRING, ingested_at TIMESTAMP',
    'files': 'file STRING, processed_at TIMESTAMP',
    'quarantine': 'line_id STRING, file STRING, line STRING, reason STRING, first_seen TIMESTAMP',
    'events': """event_key STRING, side STRING, event_id STRING, revision INT, voided BOOLEAN,
        batch_id STRING, account_id STRING, currency STRING, purchase_ref STRING, cents BIGINT,
        cutoff TIMESTAMP, reversal_of STRING, payload_hash STRING, file STRING, first_seen TIMESTAMP""",
    'manifests': """batch_id STRING, side STRING, revision INT, expected_rows BIGINT,
        expected_cents BIGINT, payload_hash STRING, file STRING, first_seen TIMESTAMP""",
    'control': """batch_id STRING, verified BOOLEAN, clearing_rows BIGINT, clearing_cents BIGINT,
        posting_rows BIGINT, posting_cents BIGINT""",
    'results': """result_id STRING, batch_id STRING, account_id STRING, currency STRING,
        purchase_ref STRING, outcome STRING, cleared BIGINT, posted BIGINT,
        clearing ARRAY<STRUCT<id:STRING,revision:INT,cents:BIGINT,hash:STRING>>,
        posting ARRAY<STRUCT<id:STRING,revision:INT,cents:BIGINT,hash:STRING>>,
        pending_until TIMESTAMP, state_hash STRING, cause STRING,
        known_from TIMESTAMP, known_to TIMESTAMP""",
    'runs': """as_of TIMESTAMP, files BIGINT, lines BIGINT, new_events BIGINT, repeated_events BIGINT,
        outdated_events BIGINT, quarantined BIGINT, recalculated BIGINT, changed BIGINT,
        purchases BIGINT""",
}


def literal(as_of):
    if as_of.tzinfo is None:
        raise ValueError('as_of needs a timezone')
    return f"TIMESTAMP '{as_of.astimezone(timezone.utc):%Y-%m-%d %H:%M:%S.%f}Z'"


def setup(spark, p):
    for name, columns in TABLES.items():
        spark.sql(f'CREATE TABLE IF NOT EXISTS {p}{name} ({columns}) USING DELTA')


def ingest(spark, p, landing, checkpoint, autoloader=False):
    """Append each new landing file to Bronze once. Raw text is kept, readable or not."""
    from pyspark.sql import functions as F
    if autoloader:
        reader = spark.readStream.format('cloudFiles').option('cloudFiles.format', 'text')
    else:
        reader = spark.readStream.format('text')
    query = (reader.schema('value STRING').load(landing)
             .select(F.col('_metadata.file_path').alias('file'), F.col('value').alias('line'),
                     F.current_timestamp().alias('ingested_at'))
             .writeStream.format('delta').option('checkpointLocation', checkpoint)
             .trigger(availableNow=True).toTable(p + 'bronze'))
    query.awaitTermination()


def outcome_sql(as_of):
    """SQL port of classify() in prototype/engine.py, plus one case for conflicting sources."""
    return f"""CASE
      WHEN conflict THEN 'Source conflict'
      WHEN NOT verified THEN 'Blocked'
      WHEN size(c)=0 THEN 'Unlinked posting'
      WHEN size(p)=0 THEN IF({as_of} < last_cutoff, 'Pending', 'Missing posting')
      WHEN greatest(size(c),size(p)) > {MAX_PARTS} THEN 'Group limit'
      WHEN exists(p, r -> r.cents<0) THEN IF(
        size(c)=1 AND cleared=posted
        AND size(filter(p, r -> r.cents>0)) - size(filter(p, r -> r.cents<0)) = 1
        AND size(array_distinct(transform(filter(p, r -> r.cents<0), r -> r.reversal_of)))
            = size(filter(p, r -> r.cents<0))
        AND forall(filter(p, r -> r.cents<0),
                   r -> exists(p, o -> o.id <=> r.reversal_of AND o.cents = -r.cents)),
        'Reposted', 'Reversal review')
      WHEN size(c)=1 AND size(p)=1 THEN IF(cleared=posted, 'Exact', 'Amount mismatch')
      WHEN size(c)>1 AND size(p)>1 THEN 'Many to many'
      WHEN size(array_distinct(transform(IF(size(p)>1, p, c), r -> r.cents)))
           < greatest(size(c),size(p)) THEN 'Possible duplicate'
      WHEN cleared<>posted THEN IF(posted<cleared, 'Partial', 'Excess posted')
      WHEN size(p)>1 THEN 'Split posting' ELSE 'Combined posting' END"""


def latest_events(p, where='true'):
    """Newest revision of each event. Two different payloads for that revision are a conflict."""
    return f"""SELECT *, count(*) OVER (PARTITION BY event_key) > 1 AS conflict FROM (
        SELECT *, rank() OVER (PARTITION BY event_key ORDER BY revision DESC) AS newest
        FROM {p}events WHERE {where}) WHERE newest=1"""


def control_sql(p, batches=None):
    """Compare each batch with its newest manifest. A missing or conflicting one never verifies."""
    only = f'batch_id IN (SELECT batch_id FROM {batches})' if batches else 'true'
    # An event can move between batches, so select candidate events by key, then filter by batch.
    events = (f'event_key IN (SELECT event_key FROM {p}events WHERE {only})' if batches else 'true')
    return f"""WITH newest AS (
        SELECT batch_id, side, max(expected_rows) expected_rows, max(expected_cents) expected_cents,
          count(*) versions
        FROM (SELECT *, rank() OVER (PARTITION BY batch_id, side ORDER BY revision DESC) AS newest
              FROM {p}manifests WHERE {only}) WHERE newest=1 GROUP BY batch_id, side
      ), expected AS (
        SELECT batch_id, count(DISTINCT side)=2 AND max(versions)=1 AS complete,
          max(IF(side='C',expected_rows,NULL)) cr, max(IF(side='C',expected_cents,NULL)) cc,
          max(IF(side='P',expected_rows,NULL)) pr, max(IF(side='P',expected_cents,NULL)) pc
        FROM newest GROUP BY batch_id
      ), actual AS (
        SELECT batch_id, count_if(side='C') cr, sum(IF(side='C',cents,0)) cc,
          count_if(side='P') pr, sum(IF(side='P',cents,0)) pc, max(conflict) conflict
        FROM ({latest_events(p, events)}) WHERE NOT voided OR conflict GROUP BY batch_id
      ), batches AS (
        SELECT batch_id FROM expected UNION SELECT batch_id FROM actual
        {f'UNION SELECT batch_id FROM {batches}' if batches else ''}
      )
      SELECT b.batch_id,
        coalesce(e.complete AND NOT coalesce(a.conflict,false)
          AND e.cr=coalesce(a.cr,0) AND e.cc=coalesce(a.cc,0)
          AND e.pr=coalesce(a.pr,0) AND e.pc=coalesce(a.pc,0), false) AS verified,
        coalesce(a.cr,0) clearing_rows, coalesce(a.cc,0) clearing_cents,
        coalesce(a.pr,0) posting_rows, coalesce(a.pc,0) posting_cents
      FROM batches b LEFT JOIN expected e USING(batch_id) LEFT JOIN actual a USING(batch_id)
      WHERE {only.replace('batch_id IN', 'b.batch_id IN')}"""


def assess_sql(p, as_of, control, keys=None):
    """Current decision for the given purchases, or for all of them."""
    events, join = 'true', ''
    if keys:
        events = f'event_key IN (SELECT event_key FROM {p}events JOIN {keys} USING({KEYS}))'
        join = f'LEFT SEMI JOIN {keys} USING({KEYS})'
    entry = "named_struct('id',event_id,'revision',revision,'cents',cents,'hash',payload_hash,'reversal_of',reversal_of)"
    public = "x -> named_struct('id',x.id,'revision',x.revision,'cents',x.cents,'hash',x.hash)"
    return f"""WITH groups AS (
        SELECT {KEYS}, max(conflict) conflict, max(IF(side='C',cutoff,NULL)) last_cutoff,
          sort_array(collect_list(IF(side='C',{entry},NULL))) c,
          sort_array(collect_list(IF(side='P',{entry},NULL))) p,
          sum(IF(side='C',cents,0)) cleared, sum(IF(side='P',cents,0)) posted
        FROM ({latest_events(p, events)}) {join}
        WHERE NOT voided OR conflict GROUP BY {KEYS}
      ), decided AS (
        SELECT g.*, {outcome_sql(as_of)} AS outcome
        FROM (SELECT groups.*, coalesce(k.verified,false) verified
              FROM groups LEFT JOIN {control} k USING(batch_id)) g
      )
      SELECT sha2(to_json(array({KEYS})),256) result_id, {KEYS}, outcome, cleared, posted,
        transform(c, {public}) clearing, transform(p, {public}) posting,
        IF(outcome='Pending',last_cutoff,NULL) pending_until,
        sha2(to_json(named_struct('o',outcome,'c',transform(c, x -> concat(x.id,x.revision,x.hash)),
          'p',transform(p, x -> concat(x.id,x.revision,x.hash)))),256) state_hash
      FROM decided"""


def process(spark, p, as_of):
    """Apply every unprocessed Bronze file as one unit of knowledge, dated as_of."""
    now = literal(as_of)
    sql = spark.sql

    def one(query):
        return sql(query).first()[0]

    if one(f'SELECT coalesce(max(as_of) > {now}, false) FROM {p}runs'):
        raise ValueError('as_of is earlier than a previous run')

    # Materialize each stage. Lazy views would change as the tables below are updated.
    def stage(name, query):
        sql(f'CREATE OR REPLACE TABLE {p}stage_{name} USING DELTA AS {query}')

    stage('files', f'SELECT DISTINCT file FROM {p}bronze LEFT ANTI JOIN {p}files USING(file)')
    hashed = ', '.join(f'string({c})' for c in ('side', 'event_id', 'revision', 'voided', *KEY, 'cents',
                                                'unix_micros(cutoff)', 'reversal_of'))
    stage('lines', f"""WITH parsed AS (
        SELECT file, line, from_json(line, '{' '.join(LINE.split())}') j
        FROM {p}bronze LEFT SEMI JOIN {p}stage_files USING(file) WHERE trim(line)<>''
      ), typed AS (SELECT file, line, j.* FROM parsed),
      filled AS (SELECT file, line, kind, side, event_id, revision,
        coalesce(voided,false) voided, batch_id, account_id, currency, purchase_ref, cents, cutoff,
        reversal_of, expected_rows, expected_cents FROM typed)
      SELECT *, concat(side,':',event_id) event_key,
        CASE WHEN kind='event' THEN sha2(to_json(array({hashed})),256)
          ELSE sha2(to_json(array(string(expected_rows),string(expected_cents))),256) END payload_hash,
        CASE WHEN kind IS NULL OR kind NOT IN ('event','manifest') THEN 'unreadable'
          WHEN side IS NULL OR side NOT IN ('C','P') OR batch_id IS NULL OR revision IS NULL
            OR revision<1 THEN 'missing_identity'
          WHEN kind='manifest' THEN IF(expected_rows IS NULL OR expected_cents IS NULL,'incomplete_manifest',NULL)
          WHEN event_id IS NULL OR account_id IS NULL OR purchase_ref IS NULL THEN 'missing_identity'
          WHEN currency IS NULL OR currency<>'USD' THEN 'currency'
          WHEN cents IS NULL OR cents=0 OR (side='C' AND cents<0) THEN 'invalid_amount'
          WHEN side='C' AND cutoff IS NULL THEN 'missing_cutoff' END reason
      FROM filled""")

    counts = sql(f"""SELECT count(*) lines, count_if(reason IS NOT NULL) quarantined,
        count_if(reason IS NULL AND kind='event') events FROM {p}stage_lines""").first()
    before = one(f'SELECT count(*) FROM {p}events')

    sql(f"""MERGE INTO {p}quarantine t USING (
        SELECT sha2(concat(file,'\\n',line),256) line_id, file, line, first(reason) reason, {now} first_seen
        FROM {p}stage_lines WHERE reason IS NOT NULL GROUP BY file, line) s
      ON t.line_id=s.line_id WHEN NOT MATCHED THEN INSERT *""")
    sql(f"""MERGE INTO {p}events t USING (
        SELECT {EVENT}, min(file) file, {now} first_seen FROM {p}stage_lines
        WHERE reason IS NULL AND kind='event' GROUP BY {EVENT}) s
      ON t.event_key=s.event_key AND t.revision=s.revision AND t.payload_hash=s.payload_hash
      WHEN NOT MATCHED THEN INSERT *""")
    sql(f"""MERGE INTO {p}manifests t USING (
        SELECT {MANIFEST}, min(file) file, {now} first_seen FROM {p}stage_lines
        WHERE reason IS NULL AND kind='manifest' GROUP BY {MANIFEST}) s
      ON t.batch_id=s.batch_id AND t.side=s.side AND t.revision=s.revision
        AND t.payload_hash=s.payload_hash
      WHEN NOT MATCHED THEN INSERT *""")
    new = one(f'SELECT count(*) FROM {p}events') - before
    outdated = one(f"""SELECT count(*) FROM (SELECT DISTINCT event_key, revision FROM {p}stage_lines
        WHERE reason IS NULL AND kind='event') s
        JOIN (SELECT event_key, max(revision) top FROM {p}events GROUP BY event_key) e USING(event_key)
        WHERE s.revision<e.top""")

    # A corrected event can leave one purchase or batch and join another. Include both.
    touched = f"SELECT event_key FROM {p}stage_lines WHERE reason IS NULL AND kind='event'"
    stage('batches', f"""SELECT batch_id FROM {p}events WHERE event_key IN ({touched})
        UNION SELECT batch_id FROM {p}stage_lines WHERE reason IS NULL AND kind='manifest'""")
    stage('control', control_sql(p, p + 'stage_batches'))
    stage('keys', f"""SELECT {KEYS}, min_by(cause, priority) cause FROM (
        SELECT {KEYS}, 'New or corrected record' cause, 1 priority
        FROM {p}events WHERE event_key IN ({touched})
        UNION ALL
        SELECT {KEYS}, IF(s.verified,'Batch verified','Batch no longer verified'), 2
        FROM {p}events e JOIN {p}stage_control s USING(batch_id) LEFT JOIN {p}control o USING(batch_id)
        WHERE NOT (s.verified <=> o.verified)
        UNION ALL
        SELECT {KEYS}, 'Posting cutoff passed', 3 FROM {p}results
        WHERE known_to IS NULL AND pending_until<={now}) GROUP BY {KEYS}""")
    control = f"""(SELECT batch_id, verified FROM {p}stage_control UNION ALL
        SELECT batch_id, verified FROM {p}control LEFT ANTI JOIN {p}stage_control USING(batch_id))"""
    stage('results', assess_sql(p, now, control, p + 'stage_keys'))
    stage('changes', f"""SELECT sha2(to_json(array({', '.join('k.' + x for x in KEY)})),256) result_id,
        k.cause, n.result_id IS NOT NULL present, o.result_id IS NOT NULL existed
        FROM {p}stage_keys k LEFT JOIN {p}stage_results n USING({KEYS})
        LEFT JOIN (SELECT * FROM {p}results WHERE known_to IS NULL) o USING({KEYS})
        WHERE NOT (n.state_hash <=> o.state_hash)""")

    # Close the old decision and open the new one in a single atomic commit.
    columns = ('result_id', *KEY, 'outcome', 'cleared', 'posted', 'clearing', 'posting',
               'pending_until', 'state_hash')
    listed = ', '.join(columns)
    sql(f"""MERGE INTO {p}results t USING (
        SELECT c.result_id close_id, r.*, c.cause FROM {p}stage_changes c
          LEFT JOIN {p}stage_results r ON false WHERE c.existed
        UNION ALL
        SELECT NULL close_id, r.*, c.cause FROM {p}stage_changes c
          JOIN {p}stage_results r ON r.result_id=c.result_id) s
      ON t.result_id=s.close_id AND t.known_to IS NULL
      WHEN MATCHED THEN UPDATE SET known_to={now}
      WHEN NOT MATCHED AND s.close_id IS NULL THEN
        INSERT ({listed}, cause, known_from, known_to)
        VALUES ({', '.join('s.' + c for c in columns)}, s.cause, {now}, NULL)""")

    # Save batch status after results, so a retry still sees the change it must act on.
    sql(f"""MERGE INTO {p}control t USING {p}stage_control s ON t.batch_id=s.batch_id
        WHEN MATCHED THEN UPDATE SET * WHEN NOT MATCHED THEN INSERT *""")
    stats = dict(files=one(f'SELECT count(*) FROM {p}stage_files'), lines=counts['lines'],
                 new_events=new, repeated_events=counts['events'] - new, outdated_events=outdated,
                 quarantined=counts['quarantined'],
                 recalculated=one(f'SELECT count(*) FROM {p}stage_keys'),
                 changed=one(f'SELECT count(*) FROM {p}stage_changes'),
                 purchases=one(f'SELECT count(*) FROM {p}results WHERE known_to IS NULL'))
    sql(f"INSERT INTO {p}runs VALUES ({now}, {', '.join(str(v) for v in stats.values())})")
    sql(f"""MERGE INTO {p}files t USING {p}stage_files s ON t.file=s.file
        WHEN NOT MATCHED THEN INSERT (file, processed_at) VALUES (s.file, {now})""")
    return stats


def believed_at(spark, p, when):
    """The decisions as they stood at a moment, whatever arrived later."""
    at = literal(when)
    return spark.sql(f"""SELECT * FROM {p}results
        WHERE known_from<={at} AND (known_to IS NULL OR known_to>{at})""")


def audit(spark, p):
    """Raise unless the incremental results equal a full rebuild and account for every event."""
    as_of = spark.sql(f"SELECT date_format(max(as_of),'yyyy-MM-dd HH:mm:ss.SSSSSSXXX') FROM {p}runs").first()[0]
    now = f"TIMESTAMP '{as_of}'"
    checks = {
        'differs from full rebuild': f"""SELECT count(*) FROM
            ({assess_sql(p, now, f'({control_sql(p)})')}) n
            FULL JOIN (SELECT * FROM {p}results WHERE known_to IS NULL) o USING(result_id)
            WHERE NOT (n.state_hash <=> o.state_hash)""",
        'more than one current decision': f"""SELECT count(*) FROM (SELECT result_id FROM {p}results
            WHERE known_to IS NULL GROUP BY result_id HAVING count(*)>1)""",
        'overlapping history': f"""SELECT count(*) FROM (SELECT known_from, known_to,
            lead(known_from) OVER (PARTITION BY result_id ORDER BY known_from, known_to NULLS LAST) next
            FROM {p}results) WHERE known_to<known_from OR (next IS NOT NULL AND (known_to IS NULL OR known_to>next))""",
        'unbalanced totals': f"""SELECT count(*) FROM (
            SELECT sum(size(clearing)+size(posting)) n, sum(cleared) c, sum(posted) p
            FROM {p}results WHERE known_to IS NULL) r CROSS JOIN (
            SELECT count(*) n, sum(IF(side='C',cents,0)) c, sum(IF(side='P',cents,0)) p
            FROM ({latest_events(p)}) WHERE NOT voided OR conflict) e
            WHERE NOT (r.n<=>e.n AND r.c<=>e.c AND r.p<=>e.p) AND e.n>0""",
        'unprocessed files': f'SELECT count(DISTINCT file) FROM {p}bronze LEFT ANTI JOIN {p}files USING(file)',
    }
    failed = {name: n for name, query in checks.items() if (n := spark.sql(query).first()[0])}
    if failed:
        raise ValueError(f'Audit failed: {failed}')
    return list(checks)
