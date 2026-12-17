"""Give the unmodified Claude launcher a terminal, never feed it approval keystrokes."""
import os,sys,pty,select,time,re,signal,subprocess,tempfile,json,shutil,fcntl,termios,struct
from pathlib import Path
cli=sys.argv[1]
prepare=sys.argv[1:]==['--prepare']
if prepare:
    if not sys.stdin.isatty() or not sys.stdout.isatty():
        sys.exit('Run --prepare interactively in Terminal.')
    cli='claude'
else:
    data=json.load(sys.stdin)
os.umask(0o077)
for key in list(os.environ):
    if key.startswith(('GIT_','CLOUDFLARE_','CF_API_')):del os.environ[key]
def parse(raw):
    # Strip OSC links and CSI decorations before matching complete visible URLs.
    clean=re.sub(rb'\x1b\][^\x07\x1b]*(?:\x07|\x1b\\)',b'',raw)
    clean=re.sub(rb'\x1b\[[0-?]*[ -/]*[@-~]',b'',clean)
    ids=set(re.findall(rb'(?:https://claude\.ai/code/|--teleport[ \t]+)((?:session_|cse_)[A-Za-z0-9_-]{12,})(?=[?/#\s]|$)',clean))
    if len(ids)==1:return ids.pop().decode()
    return None

def finish(code):
    print('error:'+code)
    sys.exit(1 if prepare else 0)

# Respect inherited opt-outs. A repo-free session cannot return events.
blocked = any(os.getenv(k) for k in ('CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC', 'DISABLE_TELEMETRY'))
blocked |= any(os.getenv(k,'').lower() in ('true','1','yes','on') for k in
               ('CLAUDE_CODE_DISABLE_FEATURE_FLAGS','DISABLE_GROWTHBOOK','DO_NOT_TRACK'))
if blocked: finish('flags')

from contextlib import contextmanager
@contextmanager
def staging():
    # The path stays constant for folder trust. No files survive a normal launch.
    # Never adopt, overwrite or remove an existing checkout.
    parent = Path.home()/'.t3-cloud'
    parent.mkdir(mode=0o700, exist_ok=True)
    stat = parent.lstat()
    if parent.is_symlink() or not parent.is_dir() or stat.st_uid != os.getuid() or stat.st_mode & 0o077:
        finish('private-dir')
    path = parent/'claude-launch-v1'
    try:
        path.mkdir(mode=0o700)
    except FileExistsError:
        finish('occupied')
    try:
        yield str(path)
    finally:
        shutil.rmtree(path)

with staging() as tmp:
    if prepare:
        subprocess.run(['git','init','--template=','-q'],cwd=tmp,check=True)
        print('Temporary empty Git folder:', tmp, flush=True)
        print('Review folder trust in Claude. Type /exit without sending a task. This folder will be removed.',flush=True)
        sys.exit(subprocess.call([cli],cwd=tmp,env=dict(os.environ,PWD=str(Path(tmp).resolve()))))
    root=Path(tmp)
    for f in ('hook.mjs','relay.mjs','project.mjs','permissions.mjs'):shutil.copy(Path(__file__).parent/f,root/f)
    (root/'connection.json').write_text(json.dumps(data['connection']))
    (root/'.claude').mkdir()
    hooks={}
    files=[]
    if data.get('run'):
        from projects import stage, RUNS
        import uuid
        files=stage(RUNS/str(uuid.UUID(data['run'])),root)
        hooks['SessionStart']=[{'hooks':[{'type':'command','command':'python3 "$CLAUDE_PROJECT_DIR/cloud_project.py" setup','timeout':90}]}]
    elif os.getenv('T3_SYNTHETIC_PROJECT')=='1':
        data['connection']['fixture']=True
        (root/'connection.json').write_text(json.dumps(data['connection']))
        files=['bootstrap.sh','instructions.bundle','client.bundle','service.bundle']
        for name in files:shutil.copyfile(Path(__file__).parent/'fixtures'/name,root/name)
        shutil.copyfile(Path(__file__).parent/'fixture-capture.mjs',root/'fixture-capture.mjs')
        files.append('fixture-capture.mjs')
        hooks['SessionStart']=[{'hooks':[{'type':'command','command':'bash "$CLAUDE_PROJECT_DIR/bootstrap.sh"','timeout':45}]}]
    for event in ('UserPromptSubmit','PreToolUse','PermissionRequest','PostToolUse','PostToolUseFailure','MessageDisplay','Stop','StopFailure'):
        hooks[event]=[{'hooks':[{'type':'command','command':'node "$CLAUDE_PROJECT_DIR/hook.mjs"','timeout':130 if event in ('PreToolUse','PermissionRequest') else 35}]}]
    (root/'.claude/settings.json').write_text(json.dumps({'hooks':hooks}))
    for args in [['init','-q','--template='],['add','-f',*files,'.claude/settings.json','connection.json','relay.mjs','hook.mjs','project.mjs','permissions.mjs'],
                 ['-c','user.name=Cloud Trial','-c','user.email=trial@example.invalid','commit','-qm','Scratch']]:
        try:subprocess.run(['git','-c','core.hooksPath=/dev/null','-c','commit.gpgSign=false',*args],cwd=root,check=True,stdout=subprocess.DEVNULL)
        except (OSError,subprocess.CalledProcessError):finish('git')
    if not os.access(cli,os.X_OK):finish('executable')

    paths = subprocess.check_output(['git','ls-tree','-r','--name-only','HEAD'],cwd=tmp).decode().splitlines()
    if sorted(paths)!=sorted(files+['.claude/settings.json','connection.json','hook.mjs','permissions.mjs','project.mjs','relay.mjs']):finish('git')
    env=dict(os.environ,CCR_FORCE_BUNDLE='1',PWD=str(root.resolve()))
    argv=[cli,'--cloud',data['prompt']]
    # When started in Terminal, use its existing device just like the manual CLI.
    # The authenticated start hook returns the ID independently of terminal output.
    device=env.pop('T3_CLOUD_LAUNCH_TTY','')
    if re.fullmatch(r'/dev/(?:ttys[0-9]+|pts/[0-9]+)',device):
        try:fd=os.open(device,os.O_RDWR | os.O_NOCTTY | os.O_NOFOLLOW)
        except OSError:finish('tty')
        try:
            if not os.isatty(fd) or os.fstat(fd).st_uid!=os.getuid():finish('tty')
            try:fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
            except BlockingIOError:finish('busy')
            except OSError:pass
            os.write(fd,b'\r\n[Claude Cloud] Launching scratch session. Check any CLI prompts here.\r\n')
            try:
                rc=subprocess.run(argv,cwd=tmp,env=env,stdin=fd,stdout=fd,stderr=fd,timeout=105).returncode
            except subprocess.TimeoutExpired:finish('timeout')
            except OSError:finish('executable')
            os.write(fd,('[Claude Cloud] CLI exit %s. Check T3 for the relay result.\r\n'%rc).encode())
            if rc:finish('exit-'+str(rc))
            print('await-hook')
            sys.exit()
        finally:os.close(fd)
    # Non-terminal hosts: subprocess avoids calling Python code after fork on macOS.
    try:fd,slave=pty.openpty()
    except OSError:finish('pty')
    fcntl.ioctl(slave,termios.TIOCSWINSZ,struct.pack('HHHH',40,240,0,0))
    env.update(NO_COLOR='1',TERM='xterm-256color')
    try:
        proc=subprocess.Popen(argv,cwd=tmp,env=env,stdin=slave,stdout=slave,stderr=slave)
    except OSError:finish('executable')
    finally:os.close(slave)
    signal.signal(signal.SIGTERM,lambda *_:sys.exit(1))
    end=time.monotonic()+105
    timed_out=False
    buf=b''
    try:
        while time.monotonic()<end:
            if not select.select([fd],[],[],0.5)[0]:
                if proc.poll() is not None:break
                continue
            try:chunk=os.read(fd,8192)
            except OSError:break
            if not chunk:break
            buf=(buf+chunk)[-128000:]
            if parse(buf) and b'\n' in chunk:end=min(end,time.monotonic()+4)
        else:
            timed_out=proc.poll() is None
    finally:
        os.close(fd)
        try:rc=proc.wait(timeout=1)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait()
            rc=None
    remote=parse(buf)
    if remote:print(remote)
    elif rc==0 and not timed_out:print('await-hook')
    else:
        lower=buf.lower()
        for code,pattern in [('auth',b'not logged in|sign in|authenticate|/login|log in|oauth'),('trust',b'trust|do you want to proceed|enter to confirm|press enter'),('access',b'not enabled|not available|not supported|disabled by'),('git',b'git repository|git bundle|not a git|failed to upload'),('network',b'connection|network|timed out|connectivity'),('flag',b'unknown option|unrecognized option|interactive terminal')]:
            if re.search(pattern,lower):finish(code)
        if timed_out or rc is None:finish('timeout')
        finish('exit-'+str(rc))
