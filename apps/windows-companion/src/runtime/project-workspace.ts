import { createHash } from "node:crypto";
export type SourceFile = { path:string; content:string };
export type ProjectTest = {page:string;selector:string;expected_text:string};
export type ProjectProposal = {summary:string;changes:SourceFile[];tests:ProjectTest[]};
const bytes=(s:string)=>Buffer.byteLength(s,"utf8");
export const digest=(value:unknown)=>createHash("sha256").update(JSON.stringify(value)).digest("hex");
export function sourcePath(value:unknown):string {
  if(typeof value!=="string"||value.length>180||! /^[A-Za-z0-9_-][A-Za-z0-9_./-]*\.(html|css|js)$/.test(value)||
    value.split("/").some(p=>!p||p==="."||p===".."||p.startsWith(".")||/^(con|prn|aux|nul|com[0-9]|lpt[0-9])(?:\.|$)/i.test(p)))throw Error("Only relative HTML/CSS/JS source paths are supported.");
  return value;
}
function exact(value:any, keys:string[]):void {
  if(!value||typeof value!=="object"||Array.isArray(value)||Object.keys(value).some(k=>!keys.includes(k)))throw Error("Invalid project record.");
}
export function sourceFiles(value:unknown,max=20,total=262144):SourceFile[]{
  if(!Array.isArray(value)||!value.length||value.length>max)throw Error("Workspace requires 1-20 source files.");
  const names=new Set<string>();let size=0;
  return value.map(f=>{
    exact(f,["path","content"]);const path=sourcePath(f.path);
    if(names.has(path.toLowerCase())||typeof f.content!=="string"||bytes(f.content)>32768||f.content.includes("\0"))throw Error("Duplicate, binary or oversized source file.");
    names.add(path.toLowerCase());size+=bytes(f.content);if(size>total)throw Error("Project byte budget exceeded.");
    return {path,content:f.content};
  });
}
export function projectProposal(value:unknown,files:SourceFile[],approved?:ProjectProposal):ProjectProposal {
  exact(value,["summary","changes","tests"]);const p=value as ProjectProposal;
  if(typeof p.summary!=="string"||!p.summary.trim()||p.summary.length>2000)throw Error("Project summary required.");
  const changes=sourceFiles(p.changes,10,131072);
  if(!Array.isArray(p.tests)||!p.tests.length||p.tests.length>6)throw Error("Visible acceptance tests required.");
  const paths=new Set([...files,...changes].map(f=>f.path.toLowerCase()));
  if(paths.size>20)throw Error("Resulting project exceeds 20 files.");
  const tests=p.tests.map(t=>{
    exact(t,["page","selector","expected_text"]);sourcePath(t.page);
    if(!t.page.endsWith(".html")||!paths.has(t.page.toLowerCase())||typeof t.selector!=="string"||!t.selector.length||t.selector.length>180||
      typeof t.expected_text!=="string"||!t.expected_text.length||t.expected_text.length>500)throw Error("Invalid DOM acceptance test.");
    return {...t};
  });
  if(approved&&(changes.some(c=>!approved.changes.some(a=>a.path===c.path))||digest(tests)!==digest(approved.tests)))throw Error("Repair expanded approval or changed acceptance tests.");
  return {summary:p.summary,changes,tests};
}
export function applyProject(files:SourceFile[],proposal:ProjectProposal):SourceFile[]{
  const result=new Map(files.map(f=>[f.path.toLowerCase(),{...f}]));
  for(const f of proposal.changes){const old=result.get(f.path.toLowerCase());if(old&&old.path!==f.path)throw Error("Case-only path changes refused.");result.set(f.path.toLowerCase(),{...f});}
  return sourceFiles([...result.values()]);
}
