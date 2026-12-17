"""Create or remove one user-owned Worker and D1. Never persist the API token."""
import sys,os,json,secrets,re,time,hmac,hashlib,getpass,urllib.request,urllib.error
from pathlib import Path
os.umask(0o077)
base=Path(__file__).resolve().parent
folder=Path.home()/'.t3-cloud'
folder.mkdir(exist_ok=True,mode=0o700)
record=folder/'relay.json'
class Direct(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args):return None
def api(path,method='GET',data=None,mime='application/json',missing=False):
    if data is not None and not isinstance(data,bytes): data=json.dumps(data).encode()
    req=urllib.request.Request('https://api.cloudflare.com/client/v4/accounts/'+account+path,
        data,{'Authorization':'Bearer '+auth,'Content-Type':mime},method=method)
    try:
        with opener.open(req,timeout=45) as r:
            body=r.read()
    except urllib.error.HTTPError as e:
        if missing and e.code==404:return None
        try: details=str(json.loads(e.read())['errors'])[:350].replace(auth,'[hidden]')
        except Exception: details='Check token scope and permissions.'
        raise SystemExit(f'Cloudflare {method} {path} HTTP {e.code} {details}')
    if not body:return {}
    res=json.loads(body)
    if not res.get('success'):raise SystemExit('Cloudflare rejected '+path)
    return res['result']

def upload(path,uid):
    boundary=secrets.token_hex(18)
    meta={'main_module':'main.js','compatibility_date':'2025-06-01','bindings':[
        {'type':'d1','name':'DB','id':uid},
        {'type':'secret_text','name':'SECRET','text':state['secret']},
        {'type':'secret_text','name':'TEST_SECRET','text':state['test_secret']}]}
    parts=''
    for name,typ,data in [('metadata','application/json',json.dumps(meta)),('main.js','application/javascript+module',WORKER)]:
        parts+=f'--{boundary}\r\nContent-Disposition: form-data; name="{name}"; filename="{name}"\r\nContent-Type: {typ}\r\n\r\n{data}\r\n'
    api(path,'PUT',(parts+'--'+boundary+'--\r\n').encode(),'multipart/form-data; boundary='+boundary)

opener=urllib.request.build_opener(Direct())
def save():
    tmp=folder/'relay.tmp'
    tmp.write_text(json.dumps(state))
    tmp.replace(record)
def check():
    room=secrets.token_hex(16)
    if "grant" in state:
        validate(state)
        proof="test."+state["grant"]+"."+mac(state["key"],room)
    else:
        proof=mac(state["secret"],room)
    req=urllib.request.Request(state['url']+'/v1',b'{"op":"read","after":0}',{'X-Room':room,'X-Proof':proof,'Content-Type':'application/json','User-Agent':'CloudTrial/1'})
    for i in range(16):
        try:
            with opener.open(req,timeout=6) as response:
                if json.load(response)==[]:return
        except (ValueError,OSError) as e:print('Waiting for workers.dev',getattr(e,'code','network'))
        time.sleep(3)
    raise SystemExit('Relay not ready. Rerun setup to retry the check. No duplicate deployment.')
def mac(key, value):
    return hmac.new(key.encode(),value.encode(),hashlib.sha256).hexdigest()

def validate(data):
    if not (isinstance(data,dict) and set(data)=={"url","grant","key","ready"}
            and data["ready"] is True
            and re.fullmatch(r"https://t3-trial-[a-f0-9]{16}\.[a-z0-9-]+\.workers\.dev",str(data["url"]))
            and re.fullmatch(r"[a-f0-9]{32}\.[0-9]{10}",str(data["grant"]))
            and re.fullmatch("[a-f0-9]{64}",str(data["key"]))
            and time.time()<int(data["grant"].split(".")[1])<=time.time()+90*86400+60):
        raise SystemExit("Invalid or expired test grant.")

if __name__=='__main__':
    args=sys.argv[1:]
    issuing=len(args)==2 and args[0]=="grant" and args[1].isdigit() and 1<=int(args[1])<=90
    if not issuing and args not in ([],["cleanup"],["upgrade"],["accept"],["check"]):
        raise SystemExit("Use setup.py [check | upgrade | grant DAYS | accept | cleanup]")
    cleanup=args==["cleanup"]
    upgrade=args==["upgrade"]
    if args==["accept"]:
        if record.exists():raise SystemExit("Use an empty testing profile. Existing relay left intact.")
        try:state=json.loads(sys.stdin.buffer.read(2048))
        except ValueError:raise SystemExit("Invalid test grant.")
        validate(state)
        check()
        with record.open("x") as f:json.dump(state,f)
        sys.exit()
    if args and not record.exists():raise SystemExit("No deployment recorded.")
    if args==["check"]:args=[]
    if record.exists():
        state=json.loads(record.read_text())
        if "grant" in state:
            if args:raise SystemExit("Testing profiles cannot manage the deployment or issue grants.")
            check()
            print("Verified isolated test relay. Expires",time.strftime("%Y-%m-%d %H:%M UTC",time.gmtime(int(state["grant"].split(".")[1]))))
            sys.exit()
        if issuing:
            if not state.get("ready") or not state.get("test_secret"):raise SystemExit("Run setup.py upgrade first.")
            if sys.stdout.isatty():raise SystemExit("Pipe the grant directly to setup.py accept over SSH.")
            grant=secrets.token_hex(16)+"."+str(int(time.time())+int(args[1])*86400)
            data=dict(url=state["url"],ready=True,grant=grant,key=mac(state["test_secret"],"test-v1:"+grant))
            validate(data)
            print(json.dumps(data))
            sys.exit()
        account,name=state['account'],state['name']
        if not re.fullmatch('t3-trial-[a-f0-9]{16}',name):raise SystemExit('Invalid record')
        if upgrade and not (state.get("ready") and state.get("worker")):
            raise SystemExit("Upgrade requires a complete deployment.")
        if state.get('ready') and not cleanup and not upgrade:
            check()
            print('Verified. Allow HTTPS POST to',state['url'][8:])
            print("Test grants enabled." if state.get("test_secret") else "Test grants need t3-cloud relay upgrade.")
            sys.exit()
        if not cleanup and not upgrade:raise SystemExit('Partial deployment. Run python3 setup.py cleanup first.')
    else:
        if cleanup:raise SystemExit('No deployment recorded.')
        account=input('Full personal Cloudflare Account ID from the intended dashboard > ').strip()
        name='t3-trial-'+secrets.token_hex(8)
    if not re.fullmatch('[a-f0-9]{32}',account):raise SystemExit('Invalid ID.')
    if not sys.stdin.isatty():raise SystemExit('Use a private interactive terminal.')
    auth=getpass.getpass('Token scoped only to that personal account (hidden) > ').strip()
    info=api('')
    if info.get('id')!=account:raise SystemExit('Account mismatch.')
    print('Cloudflare account',ascii(info.get('name')),account)
    path='/workers/scripts/'+name
    db='/d1/database'
    WORKER=(base/'worker.mjs').read_text()
    if upgrade:
        uid=state["uid"]
        if not re.fullmatch("[a-f0-9-]{36}",uid) or api(db+"/"+uid)["name"]!=name:
            raise SystemExit("Database mismatch.")
        api(path+"/settings")
        check()
        if input("Replace Worker code and revoke all test grants for "+name+"? Type UPGRADE > ")!="UPGRADE":
            sys.exit("Cancelled.")
        state["test_secret"]=secrets.token_hex(32)
        upload(path,uid)
        save()
        check()
        sys.exit()
    if cleanup:
        uid=state.get('uid')
        if uid:
            if not re.fullmatch('[a-f0-9-]{36}',uid):raise SystemExit('Invalid database ID.')
            found=api(db+'/'+uid,missing=True)
            if found and found['name']!=name:raise SystemExit('Database mismatch.')
        if input('Remove only the trial Worker and D1 named '+name+'? Type DELETE > ')!='DELETE':sys.exit()
        if state.get('worker'):api(path,'DELETE',missing=True)
        if uid:api(db+'/'+uid,'DELETE',missing=True)
        else:print('D1 creation unconfirmed. Check the dashboard for',name)
        record.unlink()
        print('Local relay record removed. T3 history and vendor sessions are unchanged.')
        sys.exit()
    sub=api('/workers/subdomain').get('subdomain','')
    if not re.fullmatch('[a-z0-9-]+',sub):raise SystemExit('Configure workers.dev on this account first.')
    if api(path+'/settings',missing=True) is not None:raise SystemExit('Worker name collision.')
    host=name+'.'+sub+'.workers.dev'
    print('Creates a Worker and D1 named',name,'on',host)
    print('Confirm this is your PERSONAL Workers Free account. Cancel for a work or paid account.')
    if input('Retype the full personal account ID to deploy > ').strip()!=account:sys.exit('Cancelled.')
    state=dict(test_secret=secrets.token_hex(32),account=account,name=name,secret=secrets.token_hex(32),url='https://'+host)
    with record.open('x') as f:json.dump(state,f)
    uid=state['uid']=api(db,'POST',{'name':name})['uuid']
    save()
    for sql in (base/'schema.sql').read_text().split(';'):
        if sql.strip():api(db+'/'+uid+'/query','POST',{'sql':sql})
    state['worker']=True
    save()
    upload(path,uid)
    api(path+'/subdomain','POST',{'enabled':True,'previews_enabled':False})
    auth=''
    state['ready']=True
    save()
    print('Allow HTTPS POST to this exact hostname in your Anthropic-hosted environment:',host)
    check()
    print('Relay and D1 verified. Save the allowlist before launching Claude.')
