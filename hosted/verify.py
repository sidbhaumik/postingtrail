"""Offline verification against the staged package, using no workspace credentials."""
import os
import sys
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0,str(Path(sys.argv[1]).resolve()))
import app

assert not (app.ROOT/'.knowledge').exists()
assert 'replay_seed.json' not in app.ASSETS
assert 'operations.py' not in app.ASSETS
assert not (app.ROOT/'server.py').exists()
assert all((app.ROOT/name).is_file() for name in app.ASSETS)
for headers in [{},{'x-forwarded-user':'reader'},{'x-forwarded-access-token':'example'}]:
    try:
        app.identity(headers)
    except PermissionError:
        continue
    raise AssertionError('Incomplete identity was accepted')

with patch.dict(os.environ,{'DATABRICKS_HOST':'https://example.invalid',
                           'DATABRICKS_WAREHOUSE_ID':'fixture',
                           'DATABRICKS_CLIENT_ID':'app-id','DATABRICKS_CLIENT_SECRET':'app-secret'},clear=True):
    tokens=[]
    def fake(self,method,path,body=None):
        tokens.append(self._cfg.authenticate()['Authorization'])
        assert method=='POST' and path=='/api/2.0/sql/statements'
        assert body['warehouse_id']=='fixture'
        return {'status':{'state':'SUCCEEDED'},'result':{'data_array':[]}}
    with patch.object(app.Config,'_resolve_host_metadata'), patch.object(app.ApiClient,'do',fake):
        for user in ['first','second']:
            result=app.read('archive',{'op':'list'},user)
            assert not result['queue'] and result['rows']==[]
    assert tokens==['Bearer first','Bearer second']
print('Staged resources and isolated SQL authorization passed')

# Enabled activity must use the proxy identity and fail closed before any data read.
with patch.object(app,'activity') as audit,patch.object(app,'read') as read:
    audit.start.return_value=('request','reader','archive','list')
    read.return_value={'rows':[]}
    request={'op':'list','actor':'someone-else'}
    assert app.dispatch('reader','archive',request,'fixture')=={'rows':[]}
    audit.start.assert_called_once_with('reader','archive',request)
    audit.record.assert_called_once_with(audit.start.return_value,200)
    read.side_effect=RuntimeError('private')
    assert app.dispatch('reader','archive',request,'fixture').status_code==503
    audit.record.assert_called_with(audit.start.return_value,503)
    read.reset_mock()
    audit.start.side_effect=RuntimeError('offline')
    assert app.dispatch('reader','archive',request,'fixture').status_code==503
    read.assert_not_called()
print('Hosted activity identity and failure handling passed')

with patch.object(app,'desk') as desk,patch.object(app.quality,'risk',return_value={'role':'analyst'}), \
     patch.object(app.quality,'repeats',return_value=[]):
    desk.role.return_value='analyst'
    result=app.read('quality',{'action':'report'},'fixture','analyst')
    assert len(result['calibration'])==2
    assert all(len(s['rows'])==108 and s['retests']==[] for s in result['calibration'])
    assert result['calibration'][0]['candidate']!=result['calibration'][1]['candidate']
print('Hosted calibration report passed')

with patch.object(app,'transport'),patch.object(app,'snapshot',return_value={}), \
     patch.object(app,'report',return_value={'verified':True}),patch.dict(os.environ,{'DATABRICKS_WAREHOUSE_ID':'fixture'}):
    assert app.read('executive',{'run':1},'fixture','analyst')=={'verified':True}
print('Executive handler passed')
