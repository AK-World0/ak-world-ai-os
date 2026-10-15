import { randomUUID } from 'node:crypto';
export type WorkAction='preview-plan'|'submit-plan'|'list-plans'|'read-plan'|'cancel-plan'|'list-reminders'|'create-reminder'|'edit-reminder'|'cancel-reminder'|'ack-reminder'|'complete-reminder';
export type WorkRequest={route:string;method:'GET'|'POST'|'PATCH';body?:unknown};
export function workRequest(action:unknown,value:unknown):WorkRequest {
  if(typeof action!=='string'||(value!==undefined&&(!value||typeof value!=='object'||Array.isArray(value))))throw Error('Invalid work request');
  const data=(value||{}) as Record<string,unknown>;
  if(JSON.stringify(data).length>16000)throw Error('Work request too large');
  const id=()=>{if(typeof data.id!=='string'||!/^[a-f0-9-]{36}$/.test(data.id))throw Error('Invalid record ID');return data.id;};
  const body=()=>{const {id:_id,...rest}=data;return rest;};
  switch(action){
    case 'preview-plan':return {route:'workforce/plans/preview',method:'POST',body:data};
    case 'submit-plan':return {route:'workforce/plans',method:'POST',body:data};
    case 'list-plans':return {route:'workforce/plans',method:'GET'};
    case 'read-plan':return {route:`workforce/plans/${id()}`,method:'GET'};
    case 'cancel-plan':return {route:`workforce/plans/${id()}/cancel`,method:'POST'};
    case 'list-reminders':return {route:'reminders',method:'GET'};
    case 'create-reminder':return {route:'reminders',method:'POST',body:data};
    case 'edit-reminder':return {route:`reminders/${id()}`,method:'PATCH',body:body()};
    case 'cancel-reminder':return {route:`reminders/${id()}/cancel`,method:'POST'};
    case 'complete-reminder':return {route:`reminders/${id()}/complete`,method:'POST'};
    case 'ack-reminder':return {route:`reminders/${id()}/acknowledge`,method:'POST'};
    default:throw Error('Unknown work action');
  }
}
type Context={key:string;send(request:WorkRequest):Promise<Record<string,unknown>>};
type StopStatus={status:'none'|'pending'|'revoked'|'unconfirmed';message:string};
export class CompanionWorkClient {
  private epoch=0;
  private active:{id:string;context:Context;started:Promise<unknown>}|null=null;
  status:StopStatus={status:'none',message:''};
  constructor(private context:()=>Promise<Context>,private statusChanged:(s:StopStatus)=>void=()=>{}){}
  private update(status:StopStatus){if(this.status.status===status.status&&this.status.message===status.message)return;this.status=status;this.statusChanged(status);}
  async request(action:unknown,payload?:unknown){
    const request=workRequest(action,payload),epoch=this.epoch;
    const context=await this.context();
    if(epoch!==this.epoch)throw Error('Work request stopped');
    if(action==='submit-plan'){
      if(this.active&&this.active.context.key!==context.key){await this.stop();throw Error('Paired work identity changed');}
      if(!this.active){
        const id=randomUUID();
        const started=context.send({route:'workforce/session/start',method:'POST',body:{session_id:id}});
        this.active={id,context,started};void started.catch(()=>{});
      }
      const active=this.active;
      try{await active.started;}catch(error){if(this.active===active)this.active=null;throw error;}
      if(epoch!==this.epoch||this.active!==active)throw Error('Work request stopped');
      request.body={...request.body as Record<string,unknown>,session_id:active.id};
    }
    const result=await context.send(request);
    if(epoch!==this.epoch)throw Error('Work response superseded by Stop');
    return result;
  }
  async stop(){
    this.epoch++;const active=this.active;this.active=null;
    if(!active)return;
    this.update({status:'pending',message:'Local execution stopped; confirming backend work Stop.'});
    try{
      await active.context.send({route:'workforce/session/stop',method:'POST',body:{session_id:active.id}});
      this.update({status:'revoked',message:'Backend work session revoked. A provider call already in flight may finish; no new phase is authorized.'});
    }catch{
      this.update({status:'unconfirmed',message:'Local execution stopped. Backend confirmation is unavailable; new worker phases expire when the short work lease ends.'});
    }
  }
  async heartbeat(){
    const active=this.active;if(!active)return;
    try{
      await active.started;if(this.active!==active)return;
      await active.context.send({route:'workforce/session/renew',method:'POST',body:{session_id:active.id}});
    }catch(error){
      if(this.active!==active)return;
      const status=(error as {status?:number})?.status;
      if(status===409||status===401||status===403){
        this.active=null;this.epoch++;
        this.update({status:'revoked',message:'Backend work session expired or authorization was revoked. Previous work will not resume automatically.'});
      }else{
        this.update({status:'unconfirmed',message:'Backend work lease could not renew; new worker phases will expire.'});
      }
    }
  }
}
