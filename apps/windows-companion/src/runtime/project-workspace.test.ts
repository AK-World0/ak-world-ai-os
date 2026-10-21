import {test} from "node:test";
import assert from "node:assert/strict";
import {sourcePath,sourceFiles,projectProposal,applyProject,digest} from "./project-workspace";
const files=[{path:"index.html",content:"<h1>Old</h1>"}];
const proposal={summary:"Update title",changes:[{path:"index.html",content:"<h1>New</h1>"}],tests:[{page:"index.html",selector:"h1",expected_text:"New"}]};
test("workspace refuses traversal, Windows device files and secret/config formats",()=>{
  for(const p of ["../index.html","a/../index.html","/x.html","a\\x.js",".env","a/.git/x.js","NUL.js","a//x.css","https://a/x.js"])
    assert.throws(()=>sourcePath(p),p);
  assert.throws(()=>sourceFiles([{path:"a.js",content:"x"},{path:"A.js",content:"y"}]));
  assert.throws(()=>sourceFiles([{path:"a.js",content:"x".repeat(32769)}]));
});
test("approved patches edit a copy and retain unrelated source",()=>{
  const input=[...files,{path:"style.css",content:"body{}"}];const before=digest(input);
  assert.equal(applyProject(input,projectProposal(proposal,input))[0].content,"<h1>New</h1>");
  assert.equal(digest(input),before);assert.equal(applyProject(input,proposal)[1].content,"body{}");
});
test("repair cannot weaken tests, add commands or expand approved file scope",()=>{
  const approved=projectProposal(proposal,files);
  assert.throws(()=>projectProposal({...proposal,tests:[{...proposal.tests[0],expected_text:"Old"}]},files,approved));
  assert.throws(()=>projectProposal({...proposal,changes:[{path:"new.js",content:"1"}]},files,approved));
  assert.throws(()=>projectProposal({...proposal,command:"npm test"},files));
  assert.doesNotThrow(()=>projectProposal({...proposal,changes:[{path:"index.html",content:"<h1>New fixed</h1>"}]},files,approved));
});
