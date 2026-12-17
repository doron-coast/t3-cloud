"""Restore three synthetic bundles. Exercise capture from a different cwd."""
from pathlib import Path
import subprocess, json, tempfile, os, shutil
base=Path(__file__).resolve().parent.parent
with tempfile.TemporaryDirectory() as temp:
    path=Path(temp).resolve()
    for source in (base/'fixtures').iterdir():shutil.copy(source,path)
    shutil.copy(base/'fixture-capture.mjs',path)
    env=dict(os.environ,CLAUDE_CODE_REMOTE='true',CLAUDE_PROJECT_DIR=str(path))
    def restore():
        subprocess.run(['bash',str(path/'bootstrap.sh')],check=True,env=env)
    def capture():
        script='import {capture} from "../fixture-capture.mjs";console.log(JSON.stringify(capture()))'
        return json.loads(subprocess.check_output(['node','--input-type=module','-e',script],cwd=path/'repos'))
    restore()
    assert capture()==dict(instructions='',client='',service='')
    for repo in ('client','service'):
        (path/'repos'/repo/'input').write_text('42\n')
    restore()
    result=capture()
    assert result['instructions']==''
    for repo in ('client','service'):
        assert '+42\n' in result[repo]
        subprocess.run(['git','apply','--check','--reverse'],input=result[repo],text=True,cwd=path/'repos'/repo,check=True)
    (path/'repos/client/input').unlink()
    assert capture() is None
print('Synthetic restoration, relative cwd, diff and missing input checks passed')
