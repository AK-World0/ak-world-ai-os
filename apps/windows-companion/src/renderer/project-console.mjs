export function mountProjectConsole(api,host){
  if(!host||typeof api.projectWork!=="function")return;
  let selected=null,proposal=null,passed=false,busy=false,revision=0;
  const make=(tag,text)=>{const el=document.createElement(tag);if(text!==undefined)el.textContent=text;return el;};
  const panel=make('section');panel.className='card';
  panel.append(make('h3','Website project — build, test and repair'),
    make('p','Choose a small HTML/CSS/JavaScript source folder. Review the files before sharing them with your configured AI provider. Changes run in an isolated browser copy; export creates a new folder.'));
  const objective=make('textarea');objective.maxLength=2000;objective.rows=3;objective.placeholder='Describe the website change and the visible result you expect.';objective.setAttribute('aria-label','Website project objective');
  const repairLabel=make('label');const repairs=make('input');repairs.type='checkbox';
  repairLabel.append(repairs,document.createTextNode(' Allow up to two repairs within the approved file list and unchanged tests. Existing provider budgets apply; each proposal is capped at $0.25.'));
  const source=make('div'),review=make('div'),feedback=make('pre');feedback.setAttribute('role','status');feedback.style.whiteSpace='pre-wrap';
  const controls=make('div');controls.className='button-row';
  const select=make('button','Choose source folder'),plan=make('button','Propose changes'),run=make('button','Approve copy, test and repair'),save=make('button','Export passing copy'),stop=make('button','Stop project');
  for(const b of [select,plan,run,save,stop]){b.type='button';b.className='button ghost';controls.append(b);}
  const sync=()=>{select.disabled=busy;plan.disabled=busy||!selected;run.disabled=busy||!proposal;save.disabled=busy||!passed;};
  const invalidate=()=>{revision++;proposal=null;passed=false;review.replaceChildren();sync();};
  objective.addEventListener('input',invalidate);
  const showFiles=(container,files)=>{
    container.replaceChildren();
    for(const f of files){const detail=make('details'),summary=make('summary',f.path),text=make('pre',f.content);text.style.maxHeight='260px';text.style.overflow='auto';detail.append(summary,text);container.append(detail);}
  };
  const operation=fn=>async()=>{if(busy)return;busy=true;sync();try{await fn();}catch(error){feedback.textContent=error.message||'Project operation failed.';}finally{busy=false;sync();}};
  select.addEventListener('click',operation(async()=>{
    const result=await api.projectWork('select');if(!result)return;
    selected=result;invalidate();showFiles(source,result.files);
    feedback.textContent=`${result.files.length} source files selected. Review their contents above. No provider called and no original files changed.`;
  }));
  plan.addEventListener('click',operation(async()=>{
    if(objective.value.trim().length<3)throw Error('Describe the expected website change first.');
    if(!window.confirm('Share exactly the source files displayed above with the configured AI provider to propose this change? Provider usage is bounded by existing budgets and a $0.25 ceiling for this call.'))return;
    const token=revision;feedback.textContent='Generating a scoped proposal…';
    const result=await api.projectWork('propose',{id:selected.id,objective:objective.value});
    if(token!==revision)return;
    proposal=result;passed=false;showFiles(review,result.proposal.changes);
    const acceptance=make('pre',result.proposal.tests.map(t=>`${t.page} · ${t.selector} must equal: ${t.expected_text}`).join('\n'));acceptance.style.whiteSpace='pre-wrap';review.prepend(make('p',result.proposal.summary),acceptance);
    feedback.textContent='Review the complete changed files and visible postconditions. No changes executed yet.';
  }));
  run.addEventListener('click',operation(async()=>{
    const current=proposal;if(!current)return;
    if(!window.confirm('Approve this exact file list and DOM postconditions in a sandboxed COPY?'+(repairs.checked?' Allow up to two paid repairs on the same files, without changing these tests.':'')))return;
    const token=revision;proposal=null;passed=false;feedback.textContent='Applying to an in-memory copy and running real browser postconditions…';
    const result=await api.projectWork('run',{id:selected.id,approval_hash:current.approval_hash,repairs:repairs.checked});
    if(token!==revision)return;
    selected.files=result.files;showFiles(review,result.files);passed=result.receipt.status==='passed';
    feedback.textContent=JSON.stringify(result.receipt,null,2)+'\nOnly the listed DOM postconditions were checked. Original files remain unchanged. Review repaired source before exporting.';
  }));
  save.addEventListener('click',operation(async()=>{
    if(!window.confirm('Export the reviewed passing copy into a NEW subfolder? This does not replace or publish the original project.'))return;
    const result=await api.projectWork('export',{id:selected.id});if(result)feedback.textContent='Exported: '+result.directory+'\nTest receipt included. Original files unchanged.';
  }));
  stop.addEventListener('click',async()=>{invalidate();await api.projectWork('stop');feedback.textContent='Project stopped. Original files unchanged; an export already started may have left a partial new folder.';});
  api.onLocalSettings?.(settings=>{if(settings.emergency_stop){invalidate();selected=null;source.replaceChildren();feedback.textContent='Emergency Stop revoked project work.';}});
  let ownerKey='';
  api.onSnapshot?.(snapshot=>{const next=JSON.stringify([snapshot.paired,snapshot.apiBaseUrl,snapshot.tenantId,snapshot.deviceId]);if(next!==ownerKey){ownerKey=next;invalidate();selected=null;source.replaceChildren();}});
  panel.append(objective,repairLabel,controls,source,review,feedback);host.append(panel);sync();
}
