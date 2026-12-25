"""Databricks Apps entrypoint. Only run behind the Apps identity proxy."""
from contextlib import asynccontextmanager
import hashlib
import json
import os
import time
from pathlib import Path
from types import SimpleNamespace

from databricks.sdk.core import ApiClient, Config
from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse
from starlette.concurrency import run_in_threadpool

from lakebase_store import Activity
from cloud_cases import CloudDesk, OPS
from operations import Conflict
from archive import Archive
from timeline import timeline
from copilot import investigate, TRACE
from grounding import assess
import quality
import agent
import benchmark
import calibration
from engine import Engine
from executive import report, briefing
from knowledge import Library, sql
from scale_metrics import metrics

ROOT=Path(__file__).parent
ASSETS={'index.html','agent.js','engine.js','fraud.js','timeline.js','panel.js','archive.js','executive.js','scale.js','workspace.js'}
READS={'archive','timeline','scale','engine','executive','investigate','search'}
activity=Activity() if os.getenv('RECONIQ_ACTIVITY')=='enabled' else None


desk=None
if activity and os.getenv('RECONIQ_ANALYSTS'):
    desk=CloudDesk(activity,os.environ['RECONIQ_ANALYSTS'].split(','),
                   list(filter(None,os.getenv('RECONIQ_CHECKERS','').split(','))))
    ASSETS.add('operations.js')
    READS.update({'cases','quality','rating'})


@asynccontextmanager
async def lifespan(application):
    if activity is not None:
        try:
            await run_in_threadpool(activity.setup)
            print('Lakebase activity schema ready',flush=True)
        except Exception as exc:
            # Keep the identity page available. Data requests retry setup and fail closed.
            missing=[key for key in ('LAKEBASE_ENDPOINT','PGHOST','PGUSER','PGDATABASE') if not os.getenv(key)]
            print('Lakebase setup failed',type(exc).__name__,getattr(exc,'sqlstate',None),
                  'missing settings',missing,flush=True)
    if desk:
        await run_in_threadpool(desk.setup)
        desk.monitor()
    yield
    if desk:
        desk.stop()


app=FastAPI(lifespan=lifespan,docs_url=None,redoc_url=None,openapi_url=None)


def identity(headers):
    name=headers.get('x-forwarded-email') or headers.get('x-forwarded-user')
    token=headers.get('x-forwarded-access-token')
    if not name or not token or not name.strip() or not token.strip():
        raise PermissionError()
    return name.strip().lower(),token


def transport(token,timeout=90):
    # Explicit per-request auth. Do not fall back to the app service principal.
    client=ApiClient(Config(host=os.environ['DATABRICKS_HOST'],token=token,
                            auth_type='pat',http_timeout_seconds=timeout,retry_timeout_seconds=10))
    def call(path,payload=None):
        try:
            return client.do('POST' if payload is not None else 'GET',path,body=payload)
        except Exception:
            raise OSError('Workspace request unavailable') from None
    return call


def snapshot(args):
    records=sql(args.profile,args.warehouse,(ROOT/'snapshot.sql').read_text())
    rows=[json.loads(r[0]) for r in records]
    refs={r['purchase_ref'] for r in rows}
    if len(rows)!=360 or len(refs)!=120 or {(r['run_id'],r['purchase_ref']) for r in rows}!={
            (n,ref) for n in (1,2,3) for ref in refs}:
        raise RuntimeError('Incomplete replay')
    digest=hashlib.sha256(json.dumps(sorted(r[0] for r in records)).encode()).hexdigest()
    return dict(rows=rows,timestamp=time.time(),revision=digest)


def read(action,body,token,name=None):
    if action=='quality':
        if not desk or desk.role(name)=='reader':
            raise PermissionError()
        if body.get('action')=='retest':
            version=body['rubric']
            if version not in calibration.PROMPTS:
                raise ValueError()
            return quality.retest(activity,name,desk.role(name),body,benchmark.BANK,
                benchmark.VERSION,version,
                lambda answer:assess(transport(token,timeout=20),answer,rubric=calibration.PROMPTS[version]))
        if body.get('action')=='report':
            risk_report=quality.risk(activity,name,desk.role(name),body,benchmark.BANK,benchmark.VERSION,None)
            studies=calibration.snapshots()
            for study in studies:
                study['retests']=quality.repeats(activity,benchmark.VERSION,study['candidate'],study['models'])
            return dict(risk_report,calibration=studies)
        if 'action' in body:
            return quality.risk(activity,name,desk.role(name),body,benchmark.BANK,benchmark.VERSION,
                                lambda answer:assess(transport(token,timeout=20),answer))
        return quality.summary(activity)
    if action=='rating':
        if not desk:
            raise PermissionError()
        return quality.rate(activity,name,body)
    if action=='archive' and body.get('op') not in ('list','detail','summary','ask'):
        raise PermissionError()
    args=SimpleNamespace(profile=transport(token),warehouse=os.environ['DATABRICKS_WAREHOUSE_ID'])
    if action=='cases':
        if not desk:
            raise PermissionError()
        return desk.handle(name,body,args)
    library=lambda:Library(args.profile,args.warehouse)
    if action=='archive':
        data=Archive(args,None,SimpleNamespace(library=library)).action(body,'reader')
        if desk and desk.role(name)!='reader':
            data.update(queue=True,hosted=True)
        return data
    if action=='timeline':
        return timeline(args,body)
    if action=='scale':
        return metrics(args)
    if action=='engine':
        return Engine(args).execute(body)
    if action=='snapshot':
        return snapshot(args)
    run=body['run']
    if type(run)!=int or run not in (1,2,3):
        raise ValueError()
    data=snapshot(args)
    if action=='executive':
        result=report(data,desk.executive(name) if desk else None,run)
        if body.get('brief') is True:
            result['brief']=briefing(args.profile,result)
        return result
    if body.get('revision')!=data['revision']:
        return JSONResponse({'error':'Refresh the snapshot.'},409)
    q=body['question'].strip()
    if not 0<len(q)<=600:
        raise ValueError()
    row,=[r for r in data['rows'] if r['purchase_ref']==body['ref'] and r['run_id']==run]
    if action=='investigate' and body.get('agent') is True:
        if not desk or desk.role(name)=='reader':
            raise PermissionError()
        return agent.investigate(row,data['rows'],args.profile,transport(token,timeout=20),
                                 lambda:Engine(args).execute(dict(run=run)),library,q,
                                 body.get('simulate') is True)
    try:
        index=library()
        scope=None if action=='search' else {row['policy_id'],'CTL-302','EVD-301','REV-303'}
        hits=index.search(q,row['as_of'][:10],scope)
        revision=index.revision
    except Exception:
        if action=='search':
            raise
        hits,revision=[],None
    result={} if action=='search' else investigate(args.profile,q,row,
        [h for h in hits if h['doc']!=row['policy_id']][:2])
    if action=='investigate' and body.get('judge') is True and result.get('claims'):
        result['semantic']=assess(transport(token,timeout=20),result)
    return dict(result,hits=hits,revision=revision)


def dispatch(name,action,body,token):
    if action=='cases' and (not desk or not isinstance(body.get('op'),str) or body['op'] not in OPS):
        raise PermissionError()
    if activity is None:
        return read(action,body,token,name)
    if action=='archive' and body.get('op') not in ('list','detail','summary','ask'):
        raise PermissionError()
    try:
        event=activity.start(name,action,body)
    except Exception:
        return JSONResponse({'error':'Activity unavailable. Request blocked.'},503)
    stats=dict(calls=0,rejected=0)
    marker=TRACE.set(stats)
    started=time.monotonic()
    try:
        result=read(action,body,token,name)
    except Conflict:
        result=JSONResponse({'error':'Record changed. Refresh before acting.'},409)
    except PermissionError:
        result=JSONResponse({'error':'Access denied.'},403)
    except ValueError as exc:
        if action=='cases' and str(exc) in {
            'Refresh evidence with a later eligible run first.',
            'Open case, resolution code and evidence reference required.',
            'Change at least one rule before submitting.',
            'Keep at least one analyst available.', 'Closed cases are read-only.', 'Already escalated.',
            'Enter a note up to 1,000 characters and reference up to 200.'}:
            result=JSONResponse({'error':str(exc)},400)
        else:
            result=JSONResponse({'error':'Invalid request or unavailable record.'},400)
    except (KeyError,TypeError,AttributeError):
        result=JSONResponse({'error':'Invalid request or unavailable record.'},400)
    except Exception:
        result=JSONResponse({'error':'Check Lakebase, SQL warehouse and workspace access.'},503)
    finally:
        TRACE.reset(marker)
    label=quality.surface(action,body)
    if label:
        try:
            quality.record(activity,event[0],label,result,stats,round((time.monotonic()-started)*1000))
        except Exception:
            print('AI measurement unavailable',flush=True)
    try:
        activity.record(event,getattr(result,'status_code',200))
    except Exception:
        # A missing completion remains visible, without exposing the payload.
        print('Activity completion unavailable',flush=True)
    return result


@app.middleware('http')
async def protect(request,call_next):
    response=await call_next(request)
    response.headers.update({'Cache-Control':'no-store','X-Content-Type-Options':'nosniff',
        'Referrer-Policy':'no-referrer','Content-Security-Policy':"default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'"})
    return response


@app.api_route('/api/{action}',methods=['GET','POST'])
async def api(action:str,request:Request):
    try:
        name,token=identity(request.headers)
        if request.method=='GET' and action=='whoami':
            return dict(name=name,operations=desk.role(name) if desk else 'reader',knowledge='reader',hosted=True,
                        activity=activity is not None)
        if request.method=='GET' and action=='activity' and activity is not None:
            try:
                return dict(events=await run_in_threadpool(activity.recent,name))
            except Exception:
                return JSONResponse({'error':'Activity unavailable.'},503)
        body={}
        if request.method=='POST':
            if action not in READS or request.headers.get('content-type','').split(';')[0]!='application/json':
                raise PermissionError()
            raw=bytearray()
            async for chunk in request.stream():
                raw.extend(chunk)
                if len(raw)>4096:
                    return JSONResponse({'error':'Request too large'},413)
            body=json.loads(raw)
            if not isinstance(body,dict):
                raise ValueError()
        elif action!='snapshot':
            raise PermissionError()
        return await run_in_threadpool(dispatch,name,action,body,token)
    except PermissionError:
        return JSONResponse({'error':'Workspace sign-in, consent or access required.'},403)
    except (KeyError,ValueError,TypeError,AttributeError):
        return JSONResponse({'error':'Invalid request or unavailable record.'},400)
    except Exception:
        return JSONResponse({'error':'Check SQL warehouse and workspace permissions.'},503)


@app.get('/')
@app.get('/{asset}')
def static(asset:str='index.html'):
    if asset not in ASSETS:
        return JSONResponse({},404)
    return FileResponse(ROOT/asset)
