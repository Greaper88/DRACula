// Copyright 2026 DRACula contributors
// SPDX-License-Identifier: Apache-2.0
const test=require('node:test');
const assert=require('node:assert/strict');
const vm=require('node:vm'),fs=require('node:fs');
const source=fs.readFileSync('apps/web/static/app.js','utf8');
function ui(){
 const elements={};
 const $=key=>elements[key]??={dataset:{},addEventListener(k,fn){this[k]=fn;},showModal(){this.visible=true;}};
 const ctx=vm.createContext({$,text:(key,value)=>$(key).textContent=value,show(){}});
 vm.runInContext(source.slice(source.indexOf('function identityText'),source.indexOf('async function toggleConnection')),ctx);
 vm.runInContext(source.slice(source.indexOf('function editProfile'),source.indexOf('// Settings are staged locally.')),ctx);
 return {ctx,$};
}
test('identity review defaults to cancellation and separates tag from certificate',async()=>{
 const {ctx,$}=ui();
 const previous={fingerprint:'a'.repeat(64),tag:'SERVER1'};
 const presented={fingerprint:'b'.repeat(64),tag:'SERVER2'};
 for(const kind of ['certificate','service-tag']){
  const answer=ctx.reviewIdentity({address:'192.0.2.3',kind,previous,presented});
  assert.match($('trust-previous').textContent,/SERVER1/);
  assert.equal($('trust-presented').textContent.includes('SERVER2'),kind==='service-tag');
  assert.equal($('trust-dialog').returnValue,'cancel');
  $('trust-dialog').close();assert.equal(await answer,false);
 }
});
test('editing a target clears the field and requires re-entry',()=>{
 const {ctx,$}=ui();
 ctx.editProfile({name:'Test',id:'123',address:'192.0.2.3',username:'user',has_password:true});
 assert.equal($('profile-password').required,false);
 $('profile-password').value='synthetic';
 $('profile-user').value='new';$('profile-user').oninput();
 assert.equal($('profile-password').value,'');
 assert.equal($('profile-password').required,true);
});
