/** Skip only the observed optional CLI survey after one of our completed turns.
 * No model prompts, opinions, settings, permissions or transcript contents sent.
 */
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { consoleCall, consoleIdle } from 'file:///C:/Users/SSAFY/Desktop/axMap/src/external-console.mjs';
const here=path.dirname(fileURLToPath(import.meta.url));
const root=path.join(here,'runs','pilot20-v4');
const read=p=>JSON.parse(fs.readFileSync(p,'utf8').replace(/^\uFEFF/,''));
const coordinator=Number(process.argv[2]);
if(!Number.isSafeInteger(coordinator)||coordinator<=0)throw Error('Owned coordinator PID required');
const alive=()=>{try{process.kill(coordinator,0);return true;}catch{return false;}};
const plan=read(path.join(root,'parallel-assignment.json'));
while(alive()){
  if(read(path.join(root,'progress.json')).completed_originals===20)break;
  for(const [key,profile] of Object.entries(plan.workers)){
    try{
      const stateFile=path.join(root,'worker-state',key+'.json');
      if(!fs.existsSync(stateFile))continue;
      const state=read(stateFile);const requestId=state.active_request_id;
      if(!requestId||state.status!=='running')continue;
      const session=read(path.join(os.homedir(),'.axmap','bridge','sessions',profile.session_id+'.json'));
      if(session.pid!==profile.pid||session.startedAt!==profile.started_at||!session.transcript)continue;
      if(state.conversation_id&&state.conversation_id!==session.conversationId)continue;
      const live=consoleCall(profile.pid,'snapshot',{startedAt:profile.started_at});
      if(consoleIdle(live.screen))continue;
      const tail=live.screen.split(/\r?\n/).slice(-14).join('\n');
      if(!tail.includes("How's the CLI experience so far?")||!tail.includes('[0] Skip')||/esc to cancel/i.test(tail))continue;
      const transcript=path.join(path.dirname(session.transcript),'transcript_full.jsonl');
      const entries=fs.readFileSync(transcript,'utf8').split(/\r?\n/).filter(Boolean).map(JSON.parse);
      const lastInput=entries.findLast(e=>e.type==='USER_INPUT');
      if(!lastInput||!String(lastInput.content).includes(`[axMap request ${requestId}]`))continue;
      const final=entries.findLast(e=>e.type==='PLANNER_RESPONSE'&&e.status==='DONE'&&!e.tool_calls?.length&&String(e.content).trim().startsWith('{'));
      if(!final||final.step_index<=lastInput.step_index)continue;
      JSON.parse(String(final.content));
      const events=path.join(root,'parallel-events');fs.mkdirSync(events,{recursive:true});
      const evidence=path.join(events,'survey-skip-'+requestId+'.json');
      if(fs.existsSync(evidence))continue;
      consoleCall(profile.pid,'send',{startedAt:profile.started_at,expectedScreen:live.screen,text:'0'});
      const after=consoleCall(profile.pid,'snapshot',{startedAt:profile.started_at});
      const result={at:new Date().toISOString(),worker:key,pid:profile.pid,request_id:requestId,
        action:'optional_feedback_skip_only',same_identity_and_exact_screen_checked:true,
        idle_after:consoleIdle(after.screen),new_model_requests:0,settings_changed:false};
      fs.writeFileSync(evidence,JSON.stringify(result,null,2)+'\n',{flag:'wx'});
      console.log(JSON.stringify(result));
    }catch(error){console.log(JSON.stringify({worker:key,diagnostic:String(error),input_not_retried:true}));}
  }
  await new Promise(resolve=>setTimeout(resolve,30000));
}
console.log('Owned pilot feedback watcher finished');
