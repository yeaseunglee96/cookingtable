// A안 참여 등록. 서버에 모집 문서가 준비되기 전에는 접수할 수 없다.
{
  const section=document.createElement('section'); section.className='section'; section.id='participation';
  section.innerHTML='<div class="wrap"><span class="eyebrow">참여 신청</span><h2>안내를 확인하고 신청해요</h2><p>앱에서 사용할 계정으로 로그인한 뒤 현재 서약 문서의 각 항목을 직접 확인해 주세요.</p><p id="participation-status" role="status">참여 신청 준비 상태를 확인해 주세요.</p><button type="button" class="primary" id="participation-open">신청 준비 확인</button><div id="participation-form"></div></div>';
  document.querySelector('footer').before(section);
  document.querySelector('#pledge')?.remove();
  document.querySelectorAll('.open-pledge').forEach(old=>{const button=old.cloneNode(true);old.replaceWith(button);button.addEventListener('click',()=>section.scrollIntoView({behavior:'smooth'}));});
  document.querySelector('.preview').textContent='참여 안내 · 신청 상태는 아래에서 확인해 주세요';
  const status=section.querySelector('#participation-status'), form=section.querySelector('#participation-form'), open=section.querySelector('#participation-open');
  let token=null, doc=null, pendingId=null, accountId=null;
  async function request(path,options={}) { const headers={...options.headers}; if(token) headers.Authorization=`Bearer ${token}`; const r=await fetch(path,{...options,headers,credentials:'same-origin'}); if(r.status===401){token=null;form.replaceChildren();} if(!r.ok) throw new Error(String(r.status)); return r.json(); }
  open.addEventListener('click',async()=>{
    open.disabled=true; token=null; pendingId=null; accountId=null; form.replaceChildren();
    try { doc=await request('/api/app/v1/participation/document'); }
    catch {status.textContent='현재 참여 신청을 준비하고 있어요. 안내가 확정되면 다시 확인해 주세요.';open.disabled=false;return;}
    try { const refresh=await request('/api/auth/token/refresh',{method:'POST'}); token=refresh.access_token; if(!token) throw Error('login'); }
    catch {
      status.textContent='앱에서 사용할 계정으로 로그인한 뒤 이 안내를 다시 열어 주세요.';
      const link=document.createElement('a'); link.textContent='카카오 계정으로 로그인'; link.className='button';
      link.href=`/api/auth/oauth2/authorization/kakao?return_to=${encodeURIComponent('/app/')}`;
      link.addEventListener('click',()=>{try{localStorage.setItem('recipick-web-login','1');}catch{/* storage may be unavailable */}});
      form.append(link); open.disabled=false; return;
    }
    try {
      const state=await request('/api/app/v1/participation/me');
      if(typeof state.account_id!=='string' || !state.account_id) throw Error('account');
      accountId=state.account_id;
      state.pledges.filter(p=>p.document_version!==doc.version).forEach(p=>{const heading=document.createElement('p');heading.textContent=`이전에 확인한 안내 · ${p.document_version}`;form.append(heading);p.items.forEach((text,i)=>{const row=document.createElement('p');row.textContent=`${p.checked[i] ? '확인함' : '미확인'} · ${text}`;form.append(row);});});
      const previous=state.pledges.find(p=>p.document_version===doc.version);
      if(previous){
        previous.items.forEach((text,i)=>{const p=document.createElement('p');p.textContent=`${previous.checked[i] ? '확인함' : '미확인'} · ${text}`;form.append(p);});
        status.textContent=previous.document_sha256===doc.sha256 ? `현재 안내에 신청했어요. 연결된 제출 ${state.submissions.length}건` : '안내 내용이 바뀌어 현재 신청을 확인할 수 없어요. 이전에 확인한 내용은 아래와 같습니다.';return;
      }
      status.textContent=`안내 버전 ${doc.version} · 각 항목을 확인해 주세요.`;
      doc.items.forEach(text=>{const label=document.createElement('label');label.style.display='block';const input=document.createElement('input');input.type='checkbox';label.append(input,document.createTextNode(` ${text}`));form.append(label);});
      const button=document.createElement('button');button.type='button';button.className='primary';button.textContent='확인하고 신청하기';button.disabled=true;form.append(button);
      let submitting=false; const inputs=[...form.querySelectorAll('input')]; const syncButton=()=>{button.disabled=submitting || inputs.some(input=>!input.checked);}; inputs.forEach(input=>input.addEventListener('change',syncButton));
      button.addEventListener('click',async()=>{
        if(submitting || inputs.some(input=>!input.checked)) return; submitting=true; inputs.forEach(input=>input.disabled=true); syncButton(); pendingId ||= crypto.randomUUID();
        try {
          const refresh=await request('/api/auth/token/refresh',{method:'POST'}); token=refresh.access_token;
          if(!token || (await request('/api/app/v1/participation/me')).account_id!==accountId) throw Error('account_changed');
          await request('/api/app/v1/participation/me',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({client_event_id:pendingId,campaign_id:doc.campaign_id,document_version:doc.version,document_sha256:doc.sha256,checked:inputs.map(input=>input.checked)})}); try {const latest=await request('/api/auth/token/refresh',{method:'POST'});token=latest.access_token;if(!token || (await request('/api/app/v1/participation/me')).account_id!==accountId) throw Error('account_changed');} catch {token=null;accountId=null;pendingId=null;form.replaceChildren();status.textContent='신청 당시 계정에 접수됐을 수 있어요. 로그인 계정을 확인하고 다시 시작해 주세요.';open.disabled=false;return;} status.textContent='신청이 접수됐어요.';form.replaceChildren();
        } catch (error) {if(error.message==='401' || error.message==='account_changed'){token=null;accountId=null;pendingId=null;form.replaceChildren();status.textContent='로그인 상태가 바뀌었어요. 계정을 확인하고 다시 시작해 주세요.';open.disabled=false;} else {status.textContent='저장 여부를 확인하지 못했어요. 다시 확인해 주세요.';}} finally {submitting=false;inputs.forEach(input=>input.disabled=false);syncButton();}
      });
    } catch (error) { status.textContent=error.message==='401' ? '로그인이 만료됐거나 앱 가입이 필요해요. 앱에서 확인한 뒤 다시 열어 주세요.' : '앱 계정에 연결하지 못했어요. 잠시 뒤 다시 확인해 주세요.';open.disabled=false; }
  });
}



