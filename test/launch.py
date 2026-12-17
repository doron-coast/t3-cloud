"""Offline smoke tests for the terminal and fallback launch paths."""
from pathlib import Path
import tempfile,os,subprocess,json,pty,sys
base=Path(__file__).resolve().parent.parent
with tempfile.TemporaryDirectory() as d:
    cli=Path(d)/'fake'
    fake='session_abcdefghijklmnopqrstuv'
    cli.write_text('#!/bin/sh\ntest -t 0 && test -t 1 && test "$1" = --cloud || exit 11\necho "View: https://claude.ai/code/'+fake+'?from=cli"\n')
    cli.chmod(0o700)
    def launch(device='',**flags):
        env=dict(os.environ,HOME=d,T3_CLOUD_LAUNCH_TTY=device)
        for k in ('DO_NOT_TRACK','DISABLE_TELEMETRY','CLAUDE_CODE_DISABLE_FEATURE_FLAGS','DISABLE_GROWTHBOOK','CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC'):
            env.pop(k,None)
        env.update(flags)
        return subprocess.check_output([sys.executable,str(base/'launch.py'),str(cli)],env=env,input=json.dumps(dict(connection={},prompt='hello')),text=True,timeout=10).strip()
    assert 'export DO_NOT_TRACK=1' not in (base/'start.sh').read_text()
    assert 'T3CODE_TELEMETRY_ENABLED=false' in (base/'start.sh').read_text()
    assert launch(DO_NOT_TRACK='1')=='error:flags'
    assert launch(CLAUDE_CODE_DISABLE_FEATURE_FLAGS='1')=='error:flags'
    assert launch(DISABLE_TELEMETRY='0')=='error:flags'
    assert launch(DO_NOT_TRACK='0')==fake
    assert launch()==fake
    folder=Path(d)/'.t3-cloud'/'claude-launch-v1'
    assert not folder.exists()
    folder.mkdir()
    try: assert launch()=='error:occupied' and folder.is_dir()
    finally: folder.rmdir()
    assert launch(T3_SYNTHETIC_PROJECT='1')==fake and not folder.exists()
    master,slave=pty.openpty()
    try:
        assert launch(os.ttyname(slave))=='await-hook'
        assert fake.encode() in os.read(master,8192)
    finally:os.close(master);os.close(slave)
    cli.write_text('#!/bin/sh\necho "not logged in" >&2\nexit 1\n')
    assert launch()=='error:auth'
    # Interactive preparation uses the real staging path without any cloud data.
    prepare_cli=Path(d)/"claude"
    prepare_cli.write_text('#!/bin/sh\ntest "$#" = 0 && test -d .git && test ! -e connection.json && test ! -e .claude && test "$PWD" = "$HOME/.t3-cloud/claude-launch-v1"\n')
    prepare_cli.chmod(0o700)
    master,slave=pty.openpty()
    try:
        def prepare():
            return subprocess.run([sys.executable,base/'launch.py','--prepare'],env=dict(HOME=d,PATH=d+os.pathsep+os.environ['PATH']),stdin=slave,stdout=slave,timeout=10).returncode
        assert prepare()==0 and not folder.exists()
        folder.mkdir()
        assert prepare()!=0 and folder.exists()
        folder.rmdir()
    finally: os.close(master);os.close(slave)
    # A CLI may exit zero on PTY hangup while it was waiting on trust.
    import shutil
    for name in ("hook.mjs","relay.mjs","project.mjs","permissions.mjs"):
        shutil.copy(base/name,Path(d)/name)
    (Path(d)/"launch.py").write_text((base/"launch.py").read_text().replace("time.monotonic()+105","time.monotonic()+0.4"))
    base=Path(d)
    cli.write_text("#!/bin/sh\necho 'Do you trust this folder?'\nread answer || exit 0\n")
    assert launch()=="error:trust"
    cli.write_text("#!/bin/sh\nread answer || exit 0\n")
    assert launch()=="error:timeout"
print('Terminal, fallback URL, and login failure checks passed')
