export function localInputTime(value) {
  const d=new Date(value);if(!Number.isFinite(d.getTime()))return '';
  const pad=n=>String(n).padStart(2,'0');
  return `${d.getFullYear()}-${pad(d.getMonth()+1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`;
}
export function reminderTime(value) {
  const d=new Date(value);
  if(!Number.isFinite(d.getTime())||localInputTime(d)!==value)throw Error('Choose a valid local date and time; daylight-saving gaps are not accepted.');
  if(d.getTime()<=Date.now()+5000)throw Error('Choose a future reminder time.');
  return d.toISOString();
}
export function mountWorkConsole(api,{q,paired,visible,confirm=window.confirm.bind(window)}) {
  if(!q('companion-work-console'))return null;
  let preview=null,revision=0,reading=false,editing=null;
  let reminderKey=crypto.randomUUID().replaceAll('-','');
  const feedback=text=>{q('companion-work-feedback').textContent=String(text);};
  const make=(tag,text)=>{const el=document.createElement(tag);if(text!==undefined)el.textContent=String(text);return el;};
  const button=(label,run)=>{const el=make('button',label);el.type='button';el.className='button ghost';el.addEventListener('click',async()=>{
    el.disabled=true;try{await run();await refresh();}catch(error){feedback(error.message||'Work request failed');}finally{el.disabled=false;}
  });return el;};
  const changed=()=>{revision++;preview=null;q('companion-plan-run').disabled=true;};
  q('companion-objective').addEventListener('input',changed);
  q('companion-review-areas').addEventListener('change',changed);
  q('companion-plan-preview').addEventListener('click',async()=>{
    if(!paired()){feedback('Pair the companion first.');return;}
    const version=revision;
    const payload={objective:q('companion-objective').value.trim(),reviews:[...q('companion-review-areas').selectedOptions].map(o=>o.value),idempotency_key:crypto.randomUUID().replaceAll('-','')};
    if(payload.objective.length<3||!payload.reviews.length){feedback('Enter the objective and select at least one review area.');return;}
    q('companion-plan-preview').disabled=true;
    try{
      const result=await api.workAPI('preview-plan',payload);
      if(version!==revision)return;
      if(result.source!=='verified_tenant_database'||result.requires_owner_confirmation!==true||!Array.isArray(result.steps))throw Error('Plan could not be verified');
      preview=payload;q('companion-plan-run').disabled=false;
      feedback(`Plan ready: ${result.steps.map(s=>s.agent_name).join(', ')}. Review the assignment, then select Confirm and run. Existing provider permissions and spending limits apply.`);
    }catch(error){feedback(error.message||'Plan unavailable');}finally{q('companion-plan-preview').disabled=false;}
  });
  q('companion-plan-run').addEventListener('click',async()=>{
    if(!preview)return;const payload=preview;q('companion-plan-run').disabled=true;
    try{
      const result=await api.workAPI('submit-plan',payload);
      feedback(`Plan ${result.status}. Specialist results appear below; queued work is not completion.`);
      if(preview===payload)preview=null;await refresh();
    }catch(error){feedback(error.message||'Plan submission unconfirmed; retry uses the same request key.');q('companion-plan-run').disabled=!preview;}
  });
  q('companion-reminder-zone').value=Intl.DateTimeFormat().resolvedOptions().timeZone;
  const resetReminder=()=>{editing=null;reminderKey=crypto.randomUUID().replaceAll('-','');q('companion-reminder-save').textContent='Create reminder';};
  for(const id of ['companion-reminder-title','companion-reminder-due','companion-reminder-repeat','companion-reminder-leap'])q(id)?.addEventListener('input',()=>{reminderKey=crypto.randomUUID().replaceAll('-','');});
  q('companion-reminder-new').addEventListener('click',()=>{resetReminder();q('companion-reminder-title').value='';q('companion-reminder-due').value='';if(q('companion-reminder-repeat'))q('companion-reminder-repeat').value='none';});
  q('companion-reminder-save').addEventListener('click',async()=>{
    const save=q('companion-reminder-save');save.disabled=true;
    try{
      if(!paired())throw Error('Pair the companion first.');
      const payload={title:q('companion-reminder-title').value.trim(),due_at:reminderTime(q('companion-reminder-due').value),timezone:q('companion-reminder-zone').value};
      const repeat=q('companion-reminder-repeat')?.value||'none';
      if(!editing&&repeat!=='none')payload.recurrence={frequency:'yearly',kind:repeat,leap_day_policy:q('companion-reminder-leap').value};
      if(!payload.title)throw Error('Enter the task to be reminded about.');
      if(!confirm(`Save reminder for ${new Date(payload.due_at).toLocaleString()} (${payload.timezone})?\n${payload.title}${payload.recurrence?`\nRepeat every year (${repeat}); Feb 29 policy: ${payload.recurrence.leap_day_policy}. Future reminders continue until cancelled.`:''}`))return;
      const result=await api.workAPI(editing?'edit-reminder':'create-reminder',editing?{id:editing,...payload}:{...payload,idempotency_key:reminderKey});
      feedback(`Reminder ${result.status}. Your actual task remains separate from notification delivery.`);resetReminder();await refresh();
    }catch(error){feedback(error.message||'Reminder save unconfirmed; retry keeps the same request key.');}finally{save.disabled=false;}
  });
  async function refresh(){
    if(reading||!paired())return;reading=true;
    try{
      const [work,reminders]=await Promise.allSettled([api.workAPI('list-plans'),api.workAPI('list-reminders')]);
      const plans=q('companion-plan-results');plans.replaceChildren();
      if(work.status==='rejected')plans.append(make('p',work.reason.message||'Plans unavailable'));
      else{
        for(const plan of Array.isArray(work.value?.plans)?work.value.plans:[]){
          if(!plan||typeof plan!=='object')continue;
          if(plan.source!=='verified_tenant_database')continue;
          const card=make('article');card.className='workforce-job';card.append(make('h4',plan.objective),make('p',`Plan ${plan.status} · ${plan.progress}%`));
          for(const step of Array.isArray(plan.steps)?plan.steps:[]){
            if(!step||typeof step!=='object')continue;
            card.append(make('p',`${step.agent_name}: ${step.status} · ${step.execution_mode==='provider_analysis'?'Provider analysis':'Database evidence'}`));
            card.append(make('p',Object.entries(step.evidence||{}).map(([k,v])=>`${k}: ${v}`).join(' · ')));
            if(step.output_blocked)card.append(make('p','Report text was blocked by the output check.'));
            else if(step.analysis){const details=make('details');details.append(make('summary','Read verified report'),make('p',step.analysis));card.append(details);}
          }
          if(['queued','running','partial','cancelling'].includes(plan.status))card.append(button('Cancel remaining work',async()=>{
            if(confirm('Cancel remaining work? A provider request already running may finish.'))await api.workAPI('cancel-plan',{id:plan.id});
          }));
          plans.append(card);
        }
        if(!plans.children.length)plans.append(make('p','No owner-requested specialist plans yet.'));
      }
      const output=q('companion-reminder-results');output.replaceChildren();
      if(reminders.status==='rejected')output.append(make('p',reminders.reason.message||'Reminders unavailable'));
      else{
        for(const item of Array.isArray(reminders.value?.reminders)?reminders.value.reminders:[]){
          if(!item||typeof item!=='object')continue;
          if(item.source!=='verified_tenant_database')continue;
          const row=make('article');row.className='workforce-job';row.append(make('h4',item.title),make('p',`${new Date(item.due_at).toLocaleString()} · ${item.timezone}`),
            make('p',`Reminder: ${item.status} · Task: ${item.task_status} · ${item.delivery_confirmed?'Device receipt confirmed':'Device receipt pending'}`));
          if(item.recurrence)row.append(make('p',`${item.recurrence.kind} · Annual series ${item.series_active?'active':'stopped'} · Feb 29: ${item.recurrence.leap_day_policy}`));
          if(item.can_cancel_series)row.append(button('Stop annual reminders',async()=>{if(confirm('Stop all future occurrences in this annual series? Existing delivery receipts remain.'))await api.workAPI('cancel-reminder',{id:item.id});}));
          if(item.can_edit)row.append(button('Edit reminder',()=>{editing=item.id;q('companion-reminder-title').value=item.title;q('companion-reminder-due').value=localInputTime(item.due_at);q('companion-reminder-save').textContent='Save reminder changes';}));
          if(item.can_cancel&&!item.recurrence)row.append(button('Cancel reminder',()=>api.workAPI('cancel-reminder',{id:item.id})));
          if(item.notification_status==='open')row.append(button('I have seen this',()=>api.workAPI('ack-reminder',{id:item.id})));
          if(item.task_status!=='done')row.append(button('Mark my task done',async()=>{
            if(confirm('Mark this task done based on your confirmation? This does not claim the agent performed it.'))await api.workAPI('complete-reminder',{id:item.id});
          }));
          output.append(row);
        }
        if(!output.children.length)output.append(make('p','No reminders yet.'));
      }
    }finally{reading=false;}
  }
  q('companion-work-refresh').addEventListener('click',()=>void refresh());
  const timer=setInterval(()=>{if(!document.hidden&&visible())void refresh();},10000);
  return {refresh,dispose:()=>clearInterval(timer)};
}

