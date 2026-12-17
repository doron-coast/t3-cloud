// Only for the three synthetic checkouts. No staging, applying or pushing.
import {spawnSync} from 'node:child_process'
import {fileURLToPath} from 'node:url'
import {realpathSync, lstatSync} from 'node:fs'
export function capture() {
  const diffs={}
  for (const name of ['instructions','client','service']) {
    const cwd=fileURLToPath(new URL('./repos/'+name,import.meta.url))
    try {
      if(realpathSync(cwd)!==cwd || !lstatSync(cwd+'/.git').isDirectory() ||
         !lstatSync(cwd+'/input').isFile()) return null
      const r=spawnSync('git',['diff','--no-ext-diff','--no-textconv','HEAD','--','input'],
        {cwd,encoding:'utf8',maxBuffer:4096,timeout:2500})
      if(r.status!==0) return null
      diffs[name]=r.stdout
    } catch {return null}
  }
  return diffs
}
