import {test} from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';
const source=fs.readFileSync(process.argv[2]||'../ongyeol-bank-public-preview-2026-11-30/app.mjs','utf8');
const code=source.slice(source.indexOf('function setupScrollMotion(){'));
function setup({reduced=false,supported=true,fail=false}={}){
 const parent={},events={},preferenceEvents={};let observer;
 function element(top){const classes=new Set(),styles=new Map();return {parentElement:parent,classList:{add:x=>classes.add(x),remove:x=>classes.delete(x)},style:{setProperty:(k,v)=>styles.set(k,v),removeProperty:k=>styles.delete(k)},getBoundingClientRect:()=>({top}),classes,styles};}
 const targets=[element(10),element(1200),element(1400)];
 class Observer{constructor(callback){this.callback=callback;this.watched=new Set();observer=this;}observe(el){if(fail)throw Error('unavailable');this.watched.add(el);}unobserve(el){this.watched.delete(el);}disconnect(){this.watched.clear();this.disconnected=true;}}
 const preference={matches:reduced,addEventListener:(name,fn)=>preferenceEvents[name]=fn};
 const window={innerHeight:800,matchMedia:()=>preference,addEventListener:(name,fn)=>events[name]=fn};
 if(supported)window.IntersectionObserver=Observer;
 vm.runInNewContext(code,{window,IntersectionObserver:Observer,document:{querySelectorAll:()=>targets,addEventListener:(name,fn)=>events[name]=fn}});
 return {targets,events,preferenceEvents,observer};
}
test('reduced motion starts with all content visible',()=>{const r=setup({reduced:true});assert.equal(r.observer,undefined);assert(r.targets.every(x=>!x.classes.has('scroll-reveal')));});
test('unsupported observer and failed setup leave content visible',()=>{for(const options of [{supported:false},{fail:true}]){const r=setup(options);assert(r.targets.every(x=>!x.classes.has('scroll-reveal')));}});
test('entering content stops being observed; keyboard action shows immediately',()=>{const r=setup();const [,card,action]=r.targets;assert(card.classes.has('scroll-reveal'));r.observer.callback([{target:card,isIntersecting:true}]);assert(card.classes.has('is-revealed'));assert(!r.observer.watched.has(card));r.events.focusin({target:{closest:()=>action}});assert(action.classes.has('is-revealed'));assert(action.classes.has('reveal-immediate'));});
test('changing to reduced motion or restoring the page exposes every pending section',()=>{for(const trigger of ['preference','bfcache']){const r=setup();if(trigger==='preference')r.preferenceEvents.change({matches:true});else r.events.pageshow({persisted:true});assert(r.observer.disconnected);assert(r.targets.every(x=>!x.classes.has('scroll-reveal')));}});
