"""Read-only Databricks preflight. Never print CLI output or credentials."""
import argparse
import json
import subprocess


def check(profile,warehouse):
    def cli(*command):
        raw=subprocess.check_output(['databricks',*command,'--profile',profile,'-o','json',
            '--skills-invoked','databricks-core,databricks-apps'],stderr=subprocess.DEVNULL,timeout=60)
        return json.loads(raw)

    def gold():
        request=dict(warehouse_id=warehouse,wait_timeout='30s',on_wait_timeout='CANCEL',
            statement='SELECT count(*),count(DISTINCT business_date) FROM workspace.reconiq.scale_gold')
        result=cli('api','post','/api/2.0/sql/statements','--json',json.dumps(request))
        return result.get('result',{}).get('data_array')==[['108090','90']]

    checks=[
        ('Identity',lambda:bool(cli('current-user','me').get('id'))),
        ('Apps inventory',lambda:cli('apps','list') is not None),
        ('Running SQL warehouse',lambda:cli('warehouses','get',warehouse).get('state')=='RUNNING'),
        ('Historical Gold coverage',gold)]
    ready=True
    for name,probe in checks:
        try:
            ok=probe()
        except (OSError,subprocess.SubprocessError,ValueError,AttributeError):
            ok=False
        print(name,'PASS' if ok else 'UNVERIFIED')
        ready=ready and ok
        if not ok and name in ('Identity','Running SQL warehouse'):
            break
    return ready


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--profile',required=True)
    parser.add_argument('--warehouse',required=True)
    args=parser.parse_args()
    raise SystemExit(0 if check(args.profile,args.warehouse) else 1)
