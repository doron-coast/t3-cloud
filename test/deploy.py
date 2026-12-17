"""Dry run of deployment, preflight, repeat launch and cleanup, with no network."""
import tempfile,runpy,os,json,sys,io
from unittest.mock import patch
from pathlib import Path
base=Path(__file__).resolve().parent.parent
account='0'*32
calls=[]
def fake(self,req,timeout=0):
    url=req.full_url
    if url.endswith('/v1'):
        assert 'Authorization' not in req.headers
        return io.BytesIO(b'[]')
    assert '/accounts/'+account in url
    assert req.headers['Authorization']=='Bearer synthetic'
    calls.append(req.get_method())
    result={}
    if url.endswith(account):result={'id':account,'name':'Scratch'}
    elif url.endswith('/workers/subdomain'):result={'subdomain':'test'}
    elif url.endswith('/settings') and "upgrade" in sys.argv:result={}
    elif url.endswith('/settings'):
        from urllib.error import HTTPError
        raise HTTPError(url,404,'missing',{},io.BytesIO())
    elif url.endswith('/d1/database'):result={'uuid':'1'*36}
    elif url.endswith('1'*36):result={'name':json.loads(state.read_text())['name']}
    elif req.get_method()=='PUT':
        assert b'application/javascript+module' in req.data and b'secret_text' in req.data
        assert b'synthetic' not in req.data
    return io.BytesIO(json.dumps({'success':True,'result':result}).encode())
with tempfile.TemporaryDirectory() as tmp,patch.dict(os.environ,HOME=tmp),patch('urllib.request.OpenerDirector.open',fake),patch('getpass.getpass',return_value='synthetic'),patch.object(sys.stdin,'isatty',return_value=True):
    state=Path(tmp)/'.t3-cloud/relay.json'
    for args,answers in [([],[account,account]),([],[]),(['check'],[]),(['upgrade'],['UPGRADE']),(['cleanup'],['DELETE'])]:
        with patch.object(sys,'argv',['setup.py']+args),patch('builtins.input',side_effect=answers):
            try:runpy.run_path(str(base/'setup.py'),run_name='__main__')
            except SystemExit as e:assert not e.code
        if not args:before=json.loads(state.read_text())
        if args==["upgrade"]:
            after=json.loads(state.read_text())
            assert before.pop("test_secret")!=after.pop("test_secret") and before==after
        if not args:assert 'synthetic' not in state.read_text()
    assert not state.exists() and calls.count('DELETE')==2 and calls.count('PUT')==2
print('mock deployment passed')

# The receiver verifies the endpoint and refuses a second grant over an existing profile.
with tempfile.TemporaryDirectory() as tmp,patch.dict(os.environ,HOME=tmp),patch('urllib.request.OpenerDirector.open',fake):
    import time
    data=dict(url="https://t3-trial-"+"0"*16+".example.workers"+".dev",ready=True,
              grant="1"*32+"."+str(int(time.time())+120), key="a"*64)
    record=Path(tmp)/".t3-cloud/relay.json"
    for command, expected in [(["accept"],None),(["accept"],"empty testing profile"),(["cleanup"],"Testing profiles"),(["grant","7"],"Testing profiles"),(["check"],None),([],None)]:
        with patch.object(sys,'argv',['setup.py']+command),patch.object(sys,'stdin',io.TextIOWrapper(io.BytesIO(json.dumps(data).encode()))):
            try:runpy.run_path(str(base/'setup.py'),run_name='__main__')
            except SystemExit as e:
                if expected:assert expected in str(e)
                else:assert not e.code
            else:raise AssertionError("Expected exit")
        assert json.loads(record.read_text())==data and record.stat().st_mode & 0o077==0
print("Grant receiver and owner separation passed")
