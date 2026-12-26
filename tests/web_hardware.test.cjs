// Copyright 2026 DRACula contributors
// SPDX-License-Identifier: Apache-2.0
const {test}=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs'),vm=require('node:vm');

function element(tag){
 return {tag,children:[],dataset:{},value:'',get firstChild(){return this.children[0];},
  append(...nodes){this.children.push(...nodes);},
  setAttribute(name,value){this[name]=value;},
  replaceChildren(...nodes){this.children=nodes;},
  set innerHTML(value){throw Error('untrusted HTML');}};
}
const counter=element('span');
const context=vm.createContext({document:{createElement:element,createElementNS:(_,tag)=>element(tag),getElementById:()=>counter}});
vm.runInContext(fs.readFileSync('apps/web/static/hardware.js','utf8'),context);
const rows=[
 {field:'<Intake>',value:'420 RPM',group:'IPMI / Fans',sensor:{level:'critical',label:'Lower critical',limits:['Lower critical 500 RPM'],history:[460,420],unit:'RPM'}},
 {field:'Outlet',value:'Disabled',group:'IPMI / Fans',sensor:{level:'unavailable',label:'Unavailable',limits:[],history:[],unit:''}},
 {field:'CPU',value:'32 °C',group:'IPMI / Temperature',sensor:{level:'ok',label:'OK',limits:[],history:[32],unit:'°C'}},
];

test('hardware filters use actual groups, combine with status and search, and survive refresh',()=>{
 const root=element('div');
 context.renderHardware(root,rows,'');
 assert.equal(counter.textContent,'3 of 3 sensors');
 const [buttons,groups]=root.children[0].children;
 assert.deepEqual(groups.children.map(n=>n.textContent),['All groups','Fans','Temperature']);
 groups.value='Fans';groups.onchange();
 assert.equal(counter.textContent,'2 of 3 sensors');
 buttons.children[1].onclick();
 assert.equal(counter.textContent,'1 of 3 sensors');
 assert.equal(buttons.children[1]['aria-pressed'],'true');
 const body=root.children[2].firstChild.children[1];
 assert.equal(body.firstChild.firstChild.textContent,'<Intake>');
 assert.equal(body.firstChild.children[4].firstChild.children[1].textContent,'Lower critical 500 RPM');
 context.renderHardware(root,rows,'outlet');
 assert.equal(counter.textContent,'0 of 3 sensors');
 assert.equal(root.children[3].hidden,false);
 context.renderHardware(root,rows.slice(-1),'');
 assert.equal(counter.textContent,'1 of 1 sensors');
});
test('trend only plots real sample pairs and gives a text range for constant values',()=>{
 assert.equal(context.sensorTrend([],'').textContent,'—');
 assert.equal(context.sensorTrend([0],'W').textContent,'1 sample');
 const chart=context.sensorTrend([10,10],'W').firstChild;
 assert.equal(chart.firstChild.points,'2,14 98,14');
 assert.match(chart['aria-label'],/Min 10 · Max 10 W/);
 assert.equal(context.sensorTrend([-1,0,1],'°C').firstChild.firstChild.points,'2,25 50,14 98,3');
});

function timerHarness(){
 const source=fs.readFileSync('apps/web/static/app.js','utf8');
 const elements={},timers=new Map(),requests=[],events={};
 let seq=0;
 const $=id=>elements[id]??={checked:false,hidden:true};
 const device={id:'demo',connected:true};
 const state={device:device.id,page:'hardware',settingsBusy:false,drafts:new Map(),capabilities:{pages:['hardware','overview']}};
 const document={hidden:false,querySelector:()=>null,addEventListener:(event,fn)=>events[event]=fn};
 const ctx=vm.createContext({$,state,document,window:document,current:()=>device,
  show:(id,on)=>$(id).hidden=!on,text:(id,value)=>$(id).textContent=value,
  setInterval(fn,delay){assert.equal(delay,60000);timers.set(++seq,fn);return seq;},
  clearInterval:id=>timers.delete(id),
  loadPage:()=>ctx.readHardware(state.device),
  api:path=>new Promise(resolve=>requests.push({resolve,path}))});
 vm.runInContext(source.slice(source.indexOf('let autoDevice'),source.indexOf('function toast')),ctx);
 vm.runInContext(source.slice(source.indexOf("$('auto-refresh').onchange"),source.indexOf("$('activity').onclick")),ctx);
 ctx.scheduleHardware();
 return {ctx,state,requests,timers,device,events,document,$,tick:()=>{for(const timer of timers.values())timer();},
  toggle:on=>{$('auto-refresh').checked=on;$('auto-refresh').onchange();}};
}
test('only the visible overview schedules one 60 second timer, opt-in ends on disconnect',()=>{
 const h=timerHarness();
 assert.equal(h.timers.size,0);assert.equal(h.$('auto-refresh').checked,false);
 assert.equal(h.$('auto-refresh-control').hidden,false);
 h.toggle(true);h.toggle(true);assert.equal(h.timers.size,1);
 h.document.hidden=true;h.events.visibilitychange();assert.equal(h.timers.size,0);
 h.document.hidden=false;h.events.visibilitychange();assert.equal(h.timers.size,1);
 h.state.page='overview';h.ctx.scheduleHardware();assert.equal(h.timers.size,0);
 assert.equal(h.$('auto-refresh-control').hidden,true);
 h.state.page='hardware';h.ctx.scheduleHardware();assert.equal(h.timers.size,1);
 h.toggle(false);assert.equal(h.timers.size,0);
 h.toggle(true);h.ctx.stopHardware();h.ctx.scheduleHardware();
 assert.equal(h.timers.size,0);assert.equal(h.$('auto-refresh').checked,false);
 h.toggle(true);h.events.pagehide();assert.equal(h.timers.size,0);
});
test('hardware timer skips unfinished reads, drafts, dialogs, hidden pages and stale devices',async()=>{
 const h=timerHarness();h.toggle(true);
 h.tick();h.tick();const read=h.ctx.readHardware('demo');
 assert.equal(h.requests.length,1);assert.equal(h.requests[0].path,'/devices/demo/pages/hardware');
 h.requests[0].resolve({});await read;
 h.state.settingsBusy=true;h.tick();h.state.settingsBusy=false;
 h.state.drafts.set('draft',1);h.tick();h.state.drafts.clear();
 h.document.querySelector=()=>({});h.tick();h.document.querySelector=()=>null;
 h.document.hidden=true;h.tick();h.document.hidden=false;
 h.device.connected=false;h.tick();h.device.connected=true;
 h.state.page='power';h.tick();h.state.page='hardware';
 h.state.device='different';h.tick();h.state.device='demo';
 assert.equal(h.requests.length,1);
 h.tick();assert.equal(h.requests.length,2);
 h.toggle(false);h.requests[1].resolve({});h.tick();assert.equal(h.requests.length,2);
});
