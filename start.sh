#!/bin/bash
set -euo pipefail
umask 077
here=$(cd "$(dirname "$0")" && pwd)
node=$(command -v node) || { echo "Install Node.js 22 or newer."; exit 1; }
# DO_NOT_TRACK disables Claude Code's feature flags, including local repo uploads.
# Keep T3 telemetry disabled without overriding any user-set environment flags.
export T3CODE_TELEMETRY_ENABLED=false
unset T3CODE_LAN T3CODE_DEV_URL T3CODE_TAILSCALE_SERVE
case "${1:-demo}" in
demo) mode=demo; cli="$here/simulator.mjs"; environment="" ;;
live) mode=live; cli=$(command -v codex) || { echo "Install the official Codex CLI first."; exit 1; }
environment="${2:-}"
if [[ "${T3_CLOUD_WORKFLOWS:-}" == 1 ]]; then
  if [[ -n "${T3CODE_WORKFLOWS:-}" && "$T3CODE_WORKFLOWS" != "$here/workflows" ]]; then
    echo "Existing workflow directory detected. Install the bundled workflows there and omit T3_CLOUD_WORKFLOWS."
    exit 1
  fi
  export T3CODE_WORKFLOWS="$here/workflows"
fi
if [[ -n "$environment" ]]; then
  "$node" "$here/bridge.mjs" --check --codex "$cli" --env "$environment"
else
  "$node" "$here/bridge.mjs" --check --codex "$cli"
  echo "Using the Codex Cloud default environment."
fi
echo "Live mode sends T3 prompts to the selected cloud provider and uses your subscription."
echo "Use a disposable published Cloud environment with local computer access disabled."
;;
*) echo 'Use bash start.sh demo OR bash start.sh live [ENVIRONMENT_ID]'; exit 1;;
esac
claude=""
if [[ "$mode" == live ]]; then
  claude=$(command -v claude) || { echo "Install Claude Code first."; exit 1; }
  if [[ ! -f "$HOME/.t3-cloud/relay.json" && "${T3_EXISTING_ONLY:-}" == 1 ]]; then echo "No relay record found. Nothing deployed."; exit 1; fi
  python3 "$here/setup.py"
  unset T3_CLOUD_LAUNCH_TTY
  if [[ -t 0 && -t 1 ]]; then
    T3_CLOUD_LAUNCH_TTY=$(tty)
    export T3_CLOUD_LAUNCH_TTY
    echo "Keep this Terminal open for Claude launch messages."
  fi
fi
export T3CODE_HOME="$HOME/.t3-cloud/t3-$mode"
if [[ "$mode" == live && -z "$environment" ]]; then export T3CODE_HOME="$T3CODE_HOME-default"; fi
mkdir -p "$T3CODE_HOME/userdata" "$T3CODE_HOME/scratch"
chmod +x "$here/simulator.mjs"
"$node" --input-type=module - "$here" "$cli" "$environment" "$mode" "$claude" <<'JS'
import fs from 'node:fs'
const [here,cli,env,mode,claude]=process.argv.slice(2)
const file=process.env.T3CODE_HOME+'/userdata/settings.json'
const config={source:'local',commandPath:process.execPath,commandArgs:[here+'/bridge.mjs','--codex',cli,...(env?['--env',env]:[])]}
const settings={keepAwakeWhileAgentsWork:false,defaultModelSelection:{instanceId:'codex-cloud',model:'default',options:[]},providerInstances:{
codex:{driver:'codex',enabled:false,config:{}},claudeAgent:{driver:'claudeAgent',enabled:false,config:{}},
'codex-cloud':{driver:'acpRegistry',enabled:true,displayName:'Codex Cloud ('+mode+')',config}}}
if(claude)settings.providerInstances['claude-cloud']={driver:'acpRegistry',enabled:true,displayName:'Claude Cloud',config:{source:'local',commandPath:process.execPath,commandArgs:[here+'/claude.mjs',claude]}}
if(claude && process.env.T3_CLOUD_WORKFLOWS==='1') settings.workflowsEnabled=true
if(!fs.existsSync(file))fs.writeFileSync(file,JSON.stringify(settings,null,2),{flag:'wx',mode:0o600})
else {
const existing=JSON.parse(fs.readFileSync(file))
if(settings.workflowsEnabled && !existing.workflowsEnabled) console.log('Enable Workflows in T3 settings for this existing profile.')
const p=existing.providerInstances
const c=p?.['codex-cloud']?.config
if((claude&&JSON.stringify(p?.['claude-cloud']?.config?.commandArgs)!==JSON.stringify(settings.providerInstances['claude-cloud'].config.commandArgs))||!c||c.commandPath!==config.commandPath||JSON.stringify(c.commandArgs)!==JSON.stringify(config.commandArgs)||p.codex?.enabled!==false||p.claudeAgent?.enabled!==false)throw Error('Profile changed. Review '+file+' before use. No settings overwritten.')
}
JS
cd "$T3CODE_HOME/scratch"
if [[ ! -d .git ]]; then git init -q .; fi
if command -v t3 >/dev/null; then run=(t3); else run=(npx --yes t3@0.1.16); fi
echo "Starting isolated $mode profile. Stop with Ctrl-C."
exec "${run[@]}" --base-dir "$T3CODE_HOME" --host 127.0.0.1 --port 49838 --auto-bootstrap-project-from-cwd
