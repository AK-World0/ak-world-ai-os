/** Fixed browser operations, never renderer-supplied JavaScript or CDP endpoints. */
export interface BrowserStep {
  app: "browser"; session_id: string; page_url: string;
  operation: "navigate" | "inspect" | "read" | "fill" | "click";
  selector?: string; text?: string; url?: string;
  expected_selector?: string; expected_text?: string; after_url?: string;
}
export function browserURL(value: unknown): string {
  if(typeof value!=="string"||value.length>2000)throw Error("Exact HTTPS page URL required.");
  const u=new URL(value);
  if(u.protocol!=="https:"||u.username||u.password||/[\u0000-\u001f]/.test(value)||
    [...u.searchParams.keys()].some(k=>/^(?:access_token|refresh_token|password|secret|authorization)$/i.test(k)))throw Error("Browser URL rejected.");
  return u.href;
}
export function validateBrowserStep(raw: Record<string,unknown>): BrowserStep {
  const keys=["app","session_id","page_url","operation","selector","text","url","expected_selector","expected_text","after_url"];
  if(Object.keys(raw).some(k=>!keys.includes(k))||raw.app!=="browser"||typeof raw.session_id!=="string"||
     !/^[a-f0-9-]{36}$/.test(raw.session_id)||!["navigate","inspect","read","fill","click"].includes(String(raw.operation)))throw Error("Invalid browser scope.");
  const step={...raw,page_url:browserURL(raw.page_url)} as unknown as BrowserStep;
  const selector=(v:unknown)=>typeof v==="string"&&v.trim().length>0&&v.length<=240&&!/[\u0000-\u001f]/.test(v);
  if(["read","fill","click"].includes(step.operation)&&!selector(step.selector))throw Error("Exact browser selector required.");
  if(step.operation==="navigate"){
    step.url=browserURL(raw.url);
    if(new URL(step.url).origin!==new URL(step.page_url).origin)throw Error("Navigation must stay in the approved browser origin.");
  }else if(raw.url!==undefined)throw Error("Unexpected browser navigation.");
  if(step.operation==="fill"){
    if(typeof step.text!=="string"||Buffer.byteLength(step.text)>2000)throw Error("Browser fill requires bounded text.");
  }else if(raw.text!==undefined)throw Error("Unexpected browser text.");
  if(step.operation==="click"){
    if(!selector(step.expected_selector)||typeof step.expected_text!=="string"||!step.expected_text.length||step.expected_text.length>500)throw Error("Click requires an explicit visible-text postcondition.");
    step.after_url=browserURL(raw.after_url);
    if(new URL(step.after_url).origin!==new URL(step.page_url).origin)throw Error("Click must remain in the approved origin.");
  }else if(raw.after_url!==undefined||raw.expected_selector!==undefined||raw.expected_text!==undefined)throw Error("Unexpected browser postcondition.");
  if(["navigate","inspect"].includes(step.operation)&&raw.selector!==undefined)throw Error("Unexpected browser selector.");
  return step;
}

/** Runs in an isolated page world. All arguments are JSON encoded by the main process. */
export function browserDOMAction(step: BrowserStep): Record<string,unknown> {
  const visible=(e:Element)=>{
    const style=getComputedStyle(e),r=e.getBoundingClientRect();
    return r.width>0&&r.height>0&&r.bottom>0&&r.right>0&&r.top<innerHeight&&r.left<innerWidth&&style.visibility!=="hidden"&&style.display!=="none";
  };
  const sensitive=(e:Element)=>Boolean(e.closest('[type="password"],[type="file"],[type="hidden"],[autocomplete*="password"],[autocomplete*="cc-"],[autocomplete="one-time-code"],[data-private="true"]'));
  const exact=(selector:string)=>{
    const nodes=document.querySelectorAll(selector);
    if(nodes.length!==1)throw Error("Browser control missing or ambiguous.");
    const e=nodes[0];if(!visible(e)||sensitive(e)||e.hasAttribute("disabled")||e.getAttribute("aria-disabled")==="true")throw Error("Browser control state rejected.");
    return e;
  };
  if(step.operation==="inspect"){
    const controls=Array.from(document.querySelectorAll('input,textarea,button,a,select,[role="button"]'))
      .filter(e=>visible(e)&&!sensitive(e)).slice(0,35).map(e=>({tag:e.tagName.toLowerCase(),id:e.id.slice(0,100),
        name:(e.getAttribute("name")||"").slice(0,100),label:(e.getAttribute("aria-label")||e.textContent||"").trim().slice(0,100),type:e.getAttribute("type")||""}));
    while(new TextEncoder().encode(JSON.stringify(controls)).length>4500)controls.pop();
    return {verified:true,method:"browser_scoped_inspection",controls};
  }
  if(step.operation==="navigate")return {verified:location.href===step.url,method:"browser_exact_navigation"};
  const element=exact(step.selector!);
  if(step.operation==="read"){
    const text=element instanceof HTMLInputElement||element instanceof HTMLTextAreaElement?element.value:element.textContent||"";
    let bounded=text.slice(0,2000);while(new TextEncoder().encode(bounded).length>2000)bounded=bounded.slice(0,-1);
    return {verified:true,method:"browser_visible_read",text:bounded};
  }
  if(step.operation==="fill"){
    if(!(element instanceof HTMLInputElement||element instanceof HTMLTextAreaElement)||element.readOnly||
      (element instanceof HTMLInputElement&&!["text","search","email","tel","url","number"].includes(element.type)))throw Error("Only ordinary editable browser fields may be filled.");
    const prototype=element instanceof HTMLInputElement?HTMLInputElement.prototype:HTMLTextAreaElement.prototype;
    const setter=Object.getOwnPropertyDescriptor(prototype,"value")?.set;
    if(!setter)throw Error("Browser input setter unavailable.");
    setter.call(element,step.text);element.dispatchEvent(new Event("input",{bubbles:true}));element.dispatchEvent(new Event("change",{bubbles:true}));
    return {verified:element.value===step.text,method:"browser_value_roundtrip"};
  }
  // Form commits, credential/payment fields and downloads require separate service-specific flows.
  if(!(element instanceof HTMLElement)||element.closest('form')||element.hasAttribute("download")||
    !element.matches('a[href],button[type="button"],[role="tab"],[role="button"]')||
    /(?:pay|purchase|checkout|transfer|send|submit|delete|remove|unsubscribe|logout|sign out)/i.test((element.textContent||"")+" "+(element.getAttribute("aria-label")||"")))throw Error("Browser commit/destructive control requires a separate authorized flow.");
  if(element instanceof HTMLAnchorElement&&new URL(element.href).origin!==location.origin)throw Error("External browser target rejected.");
  // A postcondition already true cannot prove this click caused the requested transition.
  const prior=document.querySelectorAll(step.expected_selector!);
  if(prior.length===1&&visible(prior[0])&&(prior[0].textContent||"").trim()===step.expected_text)throw Error("Click postcondition already true; choose an observable transition.");
  element.click();
  return {verified:true,method:"browser_click_dispatched",effect_unconfirmed:true};
}

export function browserPostcondition(step: BrowserStep): boolean {
  if(location.href!==step.after_url)return false;
  const nodes=document.querySelectorAll(step.expected_selector!);
  if(nodes.length!==1)return false;
  const e=nodes[0],r=e.getBoundingClientRect(),s=getComputedStyle(e);
  return r.width>0&&r.height>0&&s.visibility!=="hidden"&&s.display!=="none"&&!e.closest('[type="password"],[data-private="true"]')&&(e.textContent||"").trim()===step.expected_text;
}
