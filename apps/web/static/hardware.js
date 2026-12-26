// Copyright 2026 DRACula contributors
// SPDX-License-Identifier: Apache-2.0
'use strict';

// All device text goes through textContent. Filters never make requests.
function sensorTrend(history, unit) {
 const cell=document.createElement('div');
 cell.className='sensor-trend';
 if(history.length<2){
  cell.textContent=history.length?'1 sample':'—';
  return cell;
 }
 const ns='http://www.w3.org/2000/svg';
 const chart=document.createElementNS(ns,'svg'),line=document.createElementNS(ns,'polyline');
 const low=Math.min(...history),high=Math.max(...history);
 const points=history.map((v,i)=>{
  const x=2+i*96/(history.length-1),y=low===high?14:25-22*(v-low)/(high-low);
  return x+','+y;
 });
 const description=history.length+' samples · Min '+low+' · Max '+high+' '+unit;
 cell.title=description;
 chart.setAttribute('viewBox','0 0 100 28');
 chart.setAttribute('role','img');
 chart.setAttribute('aria-label',description);
 line.setAttribute('points',points.join(' '));
 chart.append(line);cell.append(chart);
 return cell;
}

function renderHardware(root, rows, term, expanded=new Set()) {
 function node(tag,name,text){
  const el=document.createElement(tag);
  if(name)el.className=name;
  if(text!==undefined)el.textContent=text;
  return el;
 }
 const groupOf=row=>row.group.replace(/^IPMI \/ /,'');
 const groups=[...new Set(rows.map(groupOf))].sort();
 const filter=node('select','sensor-filter');
 filter.setAttribute('aria-label','Sensor group');
 filter.append(node('option','','All groups'));
 filter.firstChild.value='';
 for(const group of groups)filter.append(node('option','',group));
 if(groups.includes(root.dataset.group))filter.value=root.dataset.group;
 const levels=[['','All sensors'],['critical','Critical'],['warning','Warning'],['ok','OK'],['unavailable','Unavailable'],['unknown','Other state']];
 const statuses=node('div','sensor-counts');
 let active=root.dataset.level||'';
 const counts=new Map(levels.map(([level])=>[level,rows.filter(r=>!level||r.sensor.level===level).length]));
 if(!counts.get(active))active='';
 const wrap=node('div','table-wrap'),table=node('table','sensor-table'),head=node('thead'),heading=node('tr'),body=node('tbody');
 for(const title of ['Sensor','Reading','BMC status','Trend','Thresholds'])heading.append(node('th','',title));
 head.append(heading);table.append(head,body);wrap.append(table);
 const empty=node('p','sensor-empty','No sensors match this filter.');
 const tools=node('div','sensor-tools');
 tools.append(statuses,filter);
 const note=node('p','sensor-note','Each refresh adds a sample. Trends show up to 30 consecutive readings from this connection.');
 function update(){
  root.dataset.group=filter.value;root.dataset.level=active;
  for(const button of statuses.children)button.setAttribute('aria-pressed',String(button.dataset.level===active));
  body.replaceChildren();
  for(const row of rows){
   const s=row.sensor,group=groupOf(row);
   if(active&&active!==s.level||filter.value&&filter.value!==group)continue;
   if(![row.field,group,row.value,s.label,s.address,...s.limits].join(' ').toLowerCase().includes(term))continue;
   const tr=node('tr'),sensor=node('td','',row.field),reading=node('td','sensor-reading',row.value);
   sensor.append(node('small','',group));sensor.title=s.address;
   const status=node('td'),trend=node('td'),limits=node('td','sensor-limits');
   status.append(node('span','sensor-status '+s.level,s.label));
   trend.append(sensorTrend(s.history,s.unit));
   if(s.limits.length){
    const details=node('details');
    details.dataset.sensor=JSON.stringify([row.field,s.address]);
    details.open=expanded.has(details.dataset.sensor);
    details.append(node('summary','','View limits ('+s.limits.length+')'));
    for(const limit of s.limits)details.append(node('div','',limit));
    limits.append(details);
   }else limits.textContent='—';
   tr.append(sensor,reading,status,trend,limits);body.append(tr);
  }
  empty.hidden=body.children.length>0;
  document.getElementById('field-count').textContent=body.children.length+' of '+rows.length+' sensors';
 }
 for(const [level,title] of levels){
  if(level==='unknown'&&!counts.get(level))continue;
  const button=node('button',level);
  button.type='button';button.dataset.level=level;button.disabled=!counts.get(level);
  button.append(node('strong','',counts.get(level)),node('span','',title));
  button.onclick=()=>{active=level;update();};
  statuses.append(button);
 }
 filter.onchange=update;
 root.replaceChildren(tools,note,wrap,empty);update();
}
