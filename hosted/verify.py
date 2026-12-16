"""Offline verification against the staged package, using no workspace credentials."""
import os
import sys
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0,str(Path(sys.argv[1]).resolve()))
import app

assert not (app.ROOT/'.knowledge').exists()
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
