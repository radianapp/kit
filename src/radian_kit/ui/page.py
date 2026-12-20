# ruff: noqa: E501, RUF001
"""Halaman Visual Board (satu berkas, tanpa CDN/bundler). Gaya mengikuti token Dasa UI v3 (kelas ``btn--*``)."""

from __future__ import annotations

from html import escape

from radian_kit.ui.brand import logo_data_uri

CSS = r"""
:root{--bg:#F8FAFE;--surface:#FFFFFF;--surface2:#EFF1F5;--ink:#00092C;--muted:#414753;--subtle:#595E6B;--line:#E2E8F0;
--primary:#086AD8;--on-primary:#fff;--primary-c:#EDF0FF;--on-primary-c:#001A40;--cta:#C94300;--on-cta:#fff;
--ok:#065F46;--ok-c:#ECFDF5;--warn:#78350F;--warn-c:#FEF3C7;--bad:#7F1D1D;--bad-c:#FEE2E2;--bad-solid:#DC2626;
--r:12px;--rl:16px;--rs:8px;--gap:8px;--t:120ms ease-out}
:root[data-theme=dark]{--bg:#05081C;--surface:#0E1530;--surface2:#161F42;--ink:#F1F5F9;--muted:#CBD5E1;--subtle:#94A3B8;--line:#1E293B;
--primary:#5B9BF0;--on-primary:#05081C;--primary-c:#10284E;--on-primary-c:#93C5FD;--cta:#E4571A;
--ok:#6EE7B7;--ok-c:#064E3B;--warn:#FCD34D;--warn-c:#451A03;--bad:#FCA5A5;--bad-c:#450A0A;--bad-solid:#F87171}
@media (prefers-color-scheme:dark){:root:not([data-theme=light]){--bg:#05081C;--surface:#0E1530;--surface2:#161F42;--ink:#F1F5F9;
--muted:#CBD5E1;--subtle:#94A3B8;--line:#1E293B;--primary:#5B9BF0;--on-primary:#05081C;--primary-c:#10284E;--on-primary-c:#93C5FD;
--cta:#E4571A;--ok:#6EE7B7;--ok-c:#064E3B;--warn:#FCD34D;--warn-c:#451A03;--bad:#FCA5A5;--bad-c:#450A0A;--bad-solid:#F87171}}
*{box-sizing:border-box}body{margin:0;font:14px/20px Inter,"Segoe UI",system-ui,sans-serif;background:var(--bg);color:var(--ink);
display:grid;grid-template-columns:200px 1fr;min-height:100vh}
h1,h2,h3,.brand,.btn--cta{font-family:"Plus Jakarta Sans",Inter,"Segoe UI",system-ui,sans-serif}
.rail{background:var(--surface);border-right:1px solid var(--line);padding:20px 12px;display:flex;flex-direction:column;
justify-content:space-between;position:sticky;top:0;height:100vh}
.burger{all:unset;cursor:pointer;width:32px;height:32px;display:grid;place-items:center;border-radius:var(--rs);color:var(--muted);flex:none}
.burger:hover{background:var(--surface2);color:var(--ink)}.burger:focus-visible{outline:2px solid var(--primary)}
.brand{display:flex;align-items:center;gap:8px;padding:0 0 24px;font-size:18px;font-weight:700;letter-spacing:-.2px}
.brand i{width:32px;height:32px;border-radius:var(--rs);background:var(--primary);color:var(--on-primary);display:grid;place-items:center}.brand .logo{width:32px;height:32px;border-radius:9px;flex:none}
.rail nav{display:flex;flex-direction:column;gap:4px}
.nav-i{all:unset;box-sizing:border-box;cursor:pointer;display:flex;align-items:center;gap:10px;padding:10px 10px;font-size:13px;white-space:nowrap;border-radius:9999px;
color:var(--muted);font-weight:500;transition:background var(--t),color var(--t)}
.nav-i:hover{background:var(--surface2);color:var(--ink)}.nav-i:focus-visible{outline:2px solid var(--primary)}
.nav-i[aria-current=page]{background:var(--primary-c);color:var(--primary)}
.theme{border-top:1px solid var(--line);padding:14px 8px 0;display:flex;align-items:center;justify-content:space-between;color:var(--muted);font-size:12px}
.theme span{display:flex;align-items:center;gap:8px}
.sw{all:unset;cursor:pointer;width:40px;height:20px;border-radius:9999px;background:var(--surface2);border:1px solid var(--line);padding:2px;
display:inline-flex;align-items:center;box-sizing:border-box}.sw:focus-visible{outline:2px solid var(--primary)}
.sw b{width:14px;height:14px;border-radius:50%;background:var(--surface);border:1px solid var(--line);transition:transform var(--t)}
.sw[aria-checked=true]{background:var(--primary-c)}.sw[aria-checked=true] b{transform:translateX(20px);background:var(--primary)}
main{padding:28px 32px;min-width:0;display:flex;flex-direction:column;gap:20px}
.head{display:flex;flex-wrap:wrap;align-items:center;justify-content:space-between;gap:16px}
h1{margin:0;font-size:24px;line-height:32px;letter-spacing:-.3px}.sub{margin:4px 0 0;color:var(--muted)}
h2{margin:0;font-size:18px;line-height:26px;letter-spacing:-.2px}h3{margin:12px 0 6px;font-size:15px}
.btn{font:inherit;font-weight:500;cursor:pointer;border:1px solid var(--line);background:var(--surface);color:var(--ink);height:40px;
padding:0 20px;border-radius:9999px;display:inline-flex;align-items:center;gap:8px;transition:background var(--t),opacity var(--t)}
.btn:hover{background:var(--surface2)}.btn:focus-visible,input:focus-visible,select:focus-visible{outline:2px solid var(--primary);outline-offset:2px}
.btn:disabled{opacity:.5;cursor:not-allowed}.btn--primary{background:var(--primary);color:var(--on-primary);border-color:var(--primary)}
.btn--primary:hover{background:var(--primary);opacity:.9}.btn--cta{background:var(--cta);color:var(--on-cta);border-color:var(--cta);
font-weight:700;padding:0 24px}.btn--cta:hover{background:var(--cta);opacity:.9}.btn--danger{color:var(--bad-solid)}
.btn--ghost{border-color:transparent;background:transparent;height:28px;padding:0 8px}.btn--sm{height:32px;padding:0 14px}
.row{display:flex;gap:var(--gap);align-items:center;flex-wrap:wrap}.grow{flex:1}.muted{color:var(--muted)}
.mono{font-family:"JetBrains Mono",Consolas,monospace;font-size:12px;font-weight:600}
.grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(300px,1fr));gap:16px}
.card{background:var(--surface);border:1px solid var(--line);border-radius:var(--rl);padding:16px;display:flex;flex-direction:column;gap:8px;
transition:border-color var(--t),background var(--t)}.card[draggable=true]{cursor:grab}
.card.sel{outline:2px solid var(--primary);background:var(--primary-c)}
.badge{font-size:12px;line-height:16px;padding:2px 10px;border-radius:9999px;background:var(--surface2);color:var(--muted);white-space:nowrap;font-weight:500}
.badge.ok{background:var(--ok-c);color:var(--ok)}.badge.warn{background:var(--warn-c);color:var(--warn)}.badge.bad{background:var(--bad-c);color:var(--bad)}
.banner{padding:10px 14px;border-radius:var(--r);background:var(--bad-c);color:var(--bad)}
.empty{padding:48px 24px;text-align:center;border:2px dashed var(--line);border-radius:var(--rl);background:var(--surface)}
.skeleton{height:96px;border-radius:var(--rl);background:linear-gradient(90deg,var(--line),var(--surface),var(--line));
background-size:200% 100%;animation:sk 1.2s infinite}@keyframes sk{to{background-position:-200% 0}}
.filters{background:var(--surface);border:1px solid var(--line);border-radius:var(--rl);padding:14px;display:flex;flex-wrap:wrap;gap:12px;align-items:center}
.chip{all:unset;box-sizing:border-box;cursor:pointer;height:28px;padding:0 12px;border-radius:9999px;border:1px solid var(--line);background:var(--surface);
color:var(--muted);font-size:12px;font-weight:500;display:inline-flex;align-items:center;transition:background var(--t)}
.chip:hover{background:var(--surface2);color:var(--ink)}.chip:focus-visible{outline:2px solid var(--primary)}
.chip[aria-pressed=true]{background:var(--primary-c);border-color:var(--primary);color:var(--on-primary-c)}
.search{position:relative;display:flex;align-items:center;flex:1;min-width:180px}.search svg{position:absolute;left:12px;color:var(--subtle)}
.search input{width:100%;height:36px;padding:0 12px 0 36px;border-radius:9999px;background:var(--bg)}
.catalog{display:grid;grid-template-columns:minmax(0,1fr) 380px;gap:16px;align-items:start}.grid--sm{grid-template-columns:repeat(auto-fill,minmax(260px,1fr))}
.catalog aside{position:sticky;top:16px}.kv{display:flex;gap:8px;align-items:center}.kv>span:first-child{min-width:64px}.kv .mono{word-break:break-all}
.panel h3{margin:4px 0}.panel ul{margin:0;padding-left:18px}.banner.warn{background:var(--warn-c);color:var(--warn)}details.box{background:var(--surface);border:1px solid var(--line);border-radius:var(--r);padding:10px 16px}
.board{display:grid;grid-template-columns:280px minmax(0,1fr) 320px;gap:16px;align-items:start}
.panel{background:var(--surface);border:1px solid var(--line);border-radius:var(--rl);padding:16px;display:flex;flex-direction:column;gap:12px}
.panel .card{background:var(--bg)}.panel .card.sel{background:var(--primary-c)}
.zone{min-height:84px;border:2px dashed var(--line);border-radius:var(--r);padding:12px;margin-bottom:12px;display:flex;flex-direction:column;gap:8px}
.zone.over{border-color:var(--primary);background:var(--primary-c)}.zone h3{margin:0;font-size:13px;color:var(--muted)}
.bar{position:sticky;bottom:0;background:var(--surface);border:1px solid var(--line);border-radius:var(--rl);padding:12px 16px;min-height:64px}
input,select{font:inherit;height:36px;padding:0 12px;border:1px solid var(--line);border-radius:var(--rs);background:var(--bg);color:var(--ink);min-width:0}
select{border-radius:9999px}.field__label{display:block;font-size:12px;font-weight:500;color:var(--muted);margin:10px 0 4px}
.modal-backdrop{position:fixed;inset:0;background:rgba(0,9,44,.5);display:grid;place-items:center;padding:16px;z-index:9}
.modal{background:var(--surface);border-radius:var(--rl);max-width:760px;width:100%;max-height:88vh;overflow:auto;padding:24px}
select.w100,input.w100{width:100%;border-radius:var(--rs)}.center{justify-content:center}.end{justify-content:flex-end;margin-top:12px}.pre{white-space:pre-wrap}
pre{background:var(--bg);padding:12px;border-radius:var(--r);overflow:auto;max-height:320px;font:12px/18px "JetBrains Mono",Consolas,monospace;white-space:pre-wrap}
.toast{position:fixed;right:16px;bottom:16px;background:var(--ink);color:var(--bg);padding:10px 16px;border-radius:9999px;z-index:10}
table{border-collapse:collapse;width:100%;background:var(--surface);border-radius:var(--r)}td,th{text-align:left;padding:10px 12px;border-bottom:1px solid var(--line)}
@media (max-width:1279px){.board{grid-template-columns:280px 1fr}.board aside.inspector{position:fixed;right:0;top:0;bottom:0;width:320px;
display:none;border-radius:0;z-index:8;overflow:auto}.board aside.inspector.open{display:flex}}
body.rc{grid-template-columns:64px 1fr}body.rc .rail{padding:20px 8px}body.rc .brand i,body.rc .brand .logo,body.rc .brand .nm,body.rc .t{display:none}
body.rc .nav-i{justify-content:center;padding:10px 0}body.rc .theme{flex-direction:column;gap:8px;padding:12px 0 0}body.rc .brand{justify-content:center;padding-bottom:16px}
.kicker{font-size:11px;font-weight:700;letter-spacing:.08em;text-transform:uppercase;color:var(--primary)}
.ed{display:flex;height:50vh;min-height:260px;border:1px solid var(--line);border-radius:var(--rs);background:var(--surface);font:13px/1.55 ui-monospace,Consolas,monospace;overflow:hidden}
.ed-g{margin:0;max-height:none;border-radius:0;padding:8px 8px 24px 10px;text-align:right;color:var(--muted);background:var(--surface2);overflow:hidden;user-select:none;min-width:38px;font:inherit}
.ed-w{position:relative;flex:1;min-width:0}
.ed-h,.ed-t{position:absolute;inset:0;margin:0;max-height:none;border-radius:0;background:none;padding:8px 10px 24px;font:inherit;white-space:pre;overflow:auto;border:0;tab-size:2;letter-spacing:0;word-spacing:0}
.ed-h{pointer-events:none;overflow:hidden;color:var(--ink)}
.ed-t{background:transparent;color:transparent;caret-color:var(--ink);resize:none;outline:none;width:100%;height:100%}
.ed-t:focus-visible{outline:2px solid var(--primary);outline-offset:-2px}
.ed .k{color:#7c3aed}.ed .s{color:#0f766e}.ed .c{color:#6b7280;font-style:italic}.ed .n{color:#b45309}.ed .t{color:#1d4ed8}.ed .a{color:#be185d}
[data-theme=dark] .ed .k{color:#c4b5fd}[data-theme=dark] .ed .s{color:#5eead4}[data-theme=dark] .ed .n{color:#fbbf24}[data-theme=dark] .ed .t{color:#93c5fd}[data-theme=dark] .ed .a{color:#f9a8d4}
.modal.xl{max-width:min(1120px,96vw)}.xgrid{display:grid;grid-template-columns:230px 1fr;gap:12px}.xtree{border:1px solid var(--line);border-radius:var(--rs);max-height:56vh;overflow:auto;padding:6px;background:var(--surface2)}
.xtree button{display:block;width:100%;text-align:left;background:none;border:0;padding:4px 6px;border-radius:6px;font:12px ui-monospace,Consolas,monospace;color:var(--ink);cursor:pointer;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.xtree button:hover{background:var(--surface)}.xtree button[aria-current=true]{background:var(--primary);color:#fff}.xtree .xd{padding:4px 6px;font:600 12px ui-monospace,Consolas,monospace;color:var(--muted)}
.stack{display:grid;gap:8px}.hidden{display:none!important}.ai-out{max-height:360px;white-space:pre-wrap}.banner.ok{background:var(--ok-c);color:var(--ok)}.badge.ok{background:var(--ok-c);color:var(--ok)}.pathrow{margin:0 0 6px}.path{word-break:break-all;overflow-wrap:anywhere;font-size:12px;padding:2px 0}
@media(max-width:760px){.xgrid{grid-template-columns:1fr}.xtree{max-height:22vh}}
.detail{background:var(--surface2);border-left:4px solid var(--primary)}.detail .lbl{margin:8px 0 2px;font-size:11px;font-weight:600;letter-spacing:.06em;text-transform:uppercase;color:var(--muted)}
.detail .badge{background:var(--surface);border:1px solid var(--line)}.detail .val{background:var(--surface);border:1px solid var(--line);border-radius:var(--rs);padding:8px 10px;margin:0}.detail ul.val{padding:8px 10px 8px 28px}
@media (max-width:1100px){.catalog{grid-template-columns:1fr}.catalog aside{position:static}}
@media (max-width:959px){body.rc{grid-template-columns:1fr}body.rc .rail nav{display:none}body{grid-template-columns:1fr}.rail{position:static;height:auto;flex-direction:row;align-items:center;overflow:auto;
border-right:0;border-bottom:1px solid var(--line);padding:8px}.rail nav{flex-direction:row}.brand,.theme span{display:none}
.theme{border:0;padding:0}main{padding:16px}.board{grid-template-columns:1fr}}
"""

JS = r"""
'use strict';
const TOKEN=document.querySelector('meta[name=rk-token]').content;
const $=(s,r=document)=>r.querySelector(s);
const h=(tag,attrs={},...kids)=>{const e=document.createElement(tag);
 for(const[k,v]of Object.entries(attrs||{})){if(v===false||v==null)continue;
  if(k.startsWith('on'))e.addEventListener(k.slice(2),v);else if(k==='class')e.className=v;else e.setAttribute(k,v===true?'':v);}
 for(const c of kids.flat())if(c!=null&&c!==false)e.append(c.nodeType?c:document.createTextNode(String(c)));return e;};
async function api(path,body){
 const opt={headers:{'X-Session-Token':TOKEN}};
 if(body!==undefined){opt.method='POST';opt.headers['Content-Type']='application/json';opt.body=JSON.stringify(body);}
 const r=await fetch(path,opt);let d={};try{d=await r.json();}catch(e){}
 if(!r.ok)throw new Error((d.error&&d.error.message)||('Gagal ('+r.status+')'));return d;}
const S={pq:'',pf:'all',view:'projects',projects:[],pid:null,recipe:null,catalog:[],cats:[],sel:null,adds:[],removes:[],params:{},
 q:'',ws:'',cat:'',err:null,loading:false,wsl:null,presets:[]};
const BADGE={healthy:'ok',modified_local:'warn',needs_attention:'warn',missing:'bad'};
const TRUST={local:'Milik Saya',official:'Resmi',community:'Komunitas'};
function toast(m){const t=h('div',{class:'toast',role:'status'},m);document.body.append(t);setTimeout(()=>t.remove(),3000);}
function setTheme(t){try{localStorage.setItem('rk-theme',t)}catch(e){}
 if(t==='auto')document.documentElement.removeAttribute('data-theme');else document.documentElement.dataset.theme=t;}
try{setTheme(localStorage.getItem('rk-theme')||'auto')}catch(e){}

function nav(v){S.view=v;S.err=null;if(v==='catalog'||v==='settings')S.wsl=null;if(v==='settings'){S.ai=undefined;S.mcp=undefined;}render();}
const IC={folder:'M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z',
 board:'M4 4h7v7H4zM13 4h7v4h-7zM13 10h7v10h-7zM4 13h7v7H4z',widgets:'M4 4h6v6H4zM14 4h6v6h-6zM4 14h6v6H4zM17 14v6M14 17h6',
 tune:'M4 7h10M18 7h2M4 17h2M10 17h10M14 4v6M6 14v6',search:'M11 4a7 7 0 1 0 0 14 7 7 0 0 0 0-14zM21 21l-5-5',plus:'M12 5v14M5 12h14',
 cube:'M12 3l8 4.5v9L12 21l-8-4.5v-9zM12 12l8-4.5M12 12v9M12 12L4 7.5',
 sun:'M12 8a4 4 0 1 0 0 8 4 4 0 0 0 0-8zM12 2v2M12 20v2M2 12h2M20 12h2M5 5l1.5 1.5M17.5 17.5L19 19M5 19l1.5-1.5M17.5 6.5L19 5',
 moon:'M20 14A8 8 0 1 1 10 4a6.5 6.5 0 0 0 10 10z',menu:'M4 6h16M4 12h16M4 18h16'};
function ico(n,sz=18){const NS='http://www.w3.org/2000/svg',s=document.createElementNS(NS,'svg');
 for(const[k,v]of Object.entries({width:sz,height:sz,viewBox:'0 0 24 24',fill:'none',stroke:'currentColor','stroke-width':2,'stroke-linecap':'round','stroke-linejoin':'round','aria-hidden':'true'}))s.setAttribute(k,v);
 const p=document.createElementNS(NS,'path');p.setAttribute('d',IC[n]);s.append(p);return s;}
const isDark=()=>document.documentElement.dataset.theme?document.documentElement.dataset.theme==='dark':matchMedia('(prefers-color-scheme:dark)').matches;
const railOpen=()=>{try{return localStorage.getItem('rk-rail')!=='min'}catch(e){return true}};
function applyRail(){document.body.classList.toggle('rc',!railOpen());}
function toggleRail(){try{localStorage.setItem('rk-rail',railOpen()?'min':'open')}catch(e){}applyRail();render();}
function head(title,sub,...actions){return h('header',{class:'head'},h('div',{},h('h1',{},title),sub?h('p',{class:'sub'},sub):null),h('div',{class:'row'},...actions));}
function render(){
 applyRail();const n=$('.rail');n.replaceChildren(h('div',{},h('div',{class:'brand'},h('button',{class:'burger','aria-label':'Ciutkan atau buka menu','aria-expanded':railOpen()?'true':'false',onclick:toggleRail},ico('menu',20)),h('img',{class:'logo',src:document.querySelector('link[rel=icon]').href,alt:'','aria-hidden':'true'}),h('span',{class:'nm'},'radian-kit')),h('nav',{'aria-label':'Navigasi utama'},
  ...[['projects','Proyek Saya','folder'],['board','Papan Perakitan','board'],['catalog','Katalog & Workspace','widgets'],['settings','Pengaturan & AI','tune']]
  .map(([k,l,i])=>h('button',{class:'nav-i',title:l,'aria-current':S.view===k||(k==='projects'&&S.view==='health')?'page':false,onclick:()=>nav(k)},ico(i,20),h('span',{class:'t'},l))))),
  h('div',{class:'theme'},h('span',{},ico(isDark()?'moon':'sun'),h('b',{class:'t'},isDark()?'Mode Gelap':'Mode Terang')),
   h('button',{class:'sw',role:'switch','aria-checked':isDark()?'true':'false','aria-label':'Ubah tema terang/gelap',onclick:()=>{setTheme(isDark()?'light':'dark');render();}},h('b',{}))));
 const m=$('main');m.replaceChildren();
 if(S.err)m.append(h('div',{class:'banner',role:'alert'},S.err));
 ({projects:vProjects,health:vHealth,board:vBoard,catalog:vCatalog,settings:vSettings})[S.view](m);}
async function guard(fn){try{S.err=null;return await fn();}catch(e){S.err=e.message;render();}}
async function loadProjects(){S.loading=true;render();
 await guard(async()=>{S.projects=(await api('/api/projects')).projects;});S.loading=false;render();}
/* ---- 1. Proyek Saya ---- */
function vProjects(m){
 m.append(head('Proyek Saya','Kelola proyek lokal yang terhubung dengan radian-kit dan pantau status komponennya.',
  h('button',{class:'btn',onclick:checkAll},'Periksa Semua'),
  h('button',{class:'btn btn--cta',onclick:newProjectDialog},ico('plus'),'Buat Proyek Baru')));
 if(S.loading)return m.append(h('div',{class:'grid'},h('div',{class:'skeleton'}),h('div',{class:'skeleton'}),h('div',{class:'skeleton'})));
 if(!S.projects.length)return m.append(h('div',{class:'empty'},h('h2',{},'Belum ada proyek yang dikelola'),
  h('p',{class:'muted'},'Mulai dari template resmi, atau hubungkan proyek lama lewat: radian-kit init --adopt'),
  h('div',{class:'row center'},h('button',{class:'btn btn--cta',onclick:newProjectDialog},ico('plus'),'Buat Proyek Pertama'))));
 const F=[['all','Semua',()=>true],['ok','Sehat',p=>p.health==='healthy'],['warn','Perlu perhatian',p=>p.health==='modified_local'||p.health==='needs_attention'],
  ['bad','Hilang',p=>p.health==='missing']];
 const fn=(F.find(x=>x[0]===S.pf)||F[0])[2],q=S.pq.toLowerCase();
 const list=S.projects.filter(p=>fn(p)&&(!q||(p.name+' '+p.root_path+' '+p.template).toLowerCase().includes(q)));
 m.append(h('section',{class:'filters','aria-label':'Filter proyek'},h('label',{class:'search'},ico('search'),
   h('input',{type:'search',placeholder:'Cari proyek lokal...','aria-label':'Cari proyek lokal',value:S.pq,
    onchange:e=>{S.pq=e.target.value;render();}})),
  h('div',{class:'row',role:'group','aria-label':'Filter status proyek'},F.map(([k,l,f])=>h('button',{class:'chip','aria-pressed':S.pf===k?'true':'false',
   onclick:()=>{S.pf=k;render();}},l+' ',h('span',{class:'mono'},S.projects.filter(f).length))))));
 if(!list.length)return m.append(h('div',{class:'empty'},'Tidak ada proyek yang cocok dengan filter.'));
 m.append(h('div',{class:'grid'},list.map(p=>h('div',{class:'card'},
  h('div',{class:'row'},h('h2',{class:'grow'},p.name),h('span',{class:'badge '+(BADGE[p.health]||'')},p.health_label)),
  h('div',{class:'muted'},p.template+' · '+p.objects+' komponen'),h('div',{class:'mono muted'},p.root_path),
  h('div',{class:'row'},h('button',{class:'btn btn--primary btn--sm',disabled:p.health==='missing',onclick:()=>openBoard(p.id)},'Buka Papan Proyek'),
   h('button',{class:'btn btn--sm',disabled:p.health==='missing',onclick:()=>openHealth(p.id)},'Periksa Proyek'),
   p.health==='missing'?h('button',{class:'btn btn--danger btn--sm',onclick:()=>forget(p.id)},'Hapus dari daftar'):null)))));}
async function forget(id){await guard(async()=>{await api('/api/projects/'+id+'/forget',{});await loadProjects();});}
async function checkAll(){await guard(async()=>{for(const p of S.projects)if(p.health!=='missing')await api('/api/projects/'+p.id+'/verify',{});
 toast('Semua proyek diperiksa');await loadProjects();});}
async function newProjectDialog(){
 let tpl=[],pre=[];await guard(async()=>{tpl=(await api('/api/catalog')).objects.filter(o=>o.type==='template');pre=(await api('/api/presets')).presets;});
 const path=h('input',{placeholder:'C:\\kerja\\proyek-baru',class:'w100'}),name=h('input',{placeholder:'Nama proyek (opsional)',class:'w100'});
 const t=h('select',{class:'w100'},tpl.map(o=>h('option',{value:o.object_id},o.title+' ('+o.trust_label+')')));
 const full=pre.filter(x=>x.template);let chosen=null;
 const note=h('p',{class:'muted'},'');
 const p=h('select',{class:'w100',onchange:e=>{chosen=full.find(x=>x.id===e.target.value)||null;
  if(chosen){t.value=chosen.template.replace(/@[^@]+$/,'');note.textContent='Komponen: '+chosen.slugs.join(', ');}else note.textContent='';}},
  h('option',{value:''},'Tanpa preset (hanya template)'),full.map(x=>h('option',{value:x.id},x.title+' — '+x.summary)));
 modal('Proyek Baru',h('div',{},h('label',{class:'field__label'},'Lokasi folder (baru, kosong, atau berisi dokumen Blueprint)'),path,h('label',{class:'field__label'},'Nama'),name,
  h('label',{class:'field__label'},'Preset (paket template + komponen)'),p,note,h('label',{class:'field__label'},'Template Utama'),t),
  [h('button',{class:'btn btn--cta',onclick:async()=>{closeModal();
    await guard(async()=>previewModal(await api('/api/projects/init',{path:path.value,name:name.value,template:t.value,
     add:chosen?chosen.refs.filter(r=>!r.startsWith(t.value)):[]})));}},'Pratinjau Perubahan')]);}
/* ---- 4. Kesehatan ---- */
async function openHealth(id){S.pid=id;S.view='health';S.health=null;S.audit=[];S.hloading=true;render();
 await guard(async()=>{S.audit=(await api('/api/projects/'+id+'/audit')).events;S.health=await api('/api/projects/'+id+'/verify',{});});
 S.hloading=false;render();}
function vHealth(m){const p=S.projects.find(x=>x.id===S.pid);
 m.append(head('Kesehatan: '+(p?p.name:''),'Status komponen, variabel lingkungan, dan riwayat audit proyek.',
  h('button',{class:'btn',onclick:()=>openHealth(S.pid)},'Periksa Ulang')));
 if(S.hloading)return m.append(h('div',{class:'skeleton'}),h('p',{class:'muted'},'Memindai berkas dan kecocokan versi…'));
 const v=S.health;if(!v)return;
 m.append(h('div',{class:'card'},h('span',{class:'badge '+(BADGE[v.health_status]||'')},v.health_label),h('p',{},v.human_summary)));
 if(v.empty)m.append(h('div',{class:'empty'},h('p',{},'Proyek ini belum memiliki komponen.'),
  h('button',{class:'btn btn--cta',onclick:()=>openBoard(S.pid)},'Buka Papan Proyek')));
 else m.append(h('table',{},h('tr',{},h('th',{},'Komponen'),h('th',{},'Status')),
  Object.entries(v.object_status).map(([k,s])=>h('tr',{},h('td',{},k),h('td',{},s)))));
 if(v.missing_env_keys&&v.missing_env_keys.length)m.append(h('p',{},'Variabel lingkungan belum diisi: '+v.missing_env_keys.join(', ')));
 m.append(h('h3',{},'Riwayat Audit'),S.audit.length?h('table',{},S.audit.map(e=>h('tr',{},h('td',{},e.created_at),
  h('td',{},e.actor),h('td',{},e.action+' / '+e.status),h('td',{},e.summary)))):h('p',{class:'muted'},'Belum ada riwayat.'));}
/* ---- 2. Papan ---- */
async function openBoard(id){S.pid=id;S.adds=[];S.removes=[];S.params={};S.sel=null;S.view='board';S.loading=true;render();
 await guard(async()=>{S.recipe=await api('/api/projects/'+id+'/recipe');await loadCatalog();S.presets=(await api('/api/presets')).presets;});
 S.loading=false;render();}
async function loadCatalog(){const q=new URLSearchParams({q:S.q,workspace:S.ws,category:S.cat});
 const d=await api('/api/catalog?'+q);S.catalog=d.objects;S.cats=d.categories;}
const ZONES=[['Template Utama','Template Utama'],['Fitur','Fitur Terpasang'],['Halaman UI','Halaman & UI'],['Perintah','Perintah Kerja']];
const idOf=r=>{const m=/^(@[^/]+\/[^@]+)/.exec(r);return m?m[1]:r;};
const bySlug=r=>S.catalog.find(o=>o.object_id===idOf(r));
function addRef(oid){if(S.adds.includes(oid)||(S.recipe&&S.recipe.objects.some(o=>idOf(o.ref)===oid)))return;
 S.removes=S.removes.filter(x=>x!==oid);S.adds.push(oid);render();}
function dropRef(oid){if(S.adds.includes(oid))S.adds=S.adds.filter(x=>x!==oid);else if(!S.removes.includes(oid))S.removes.push(oid);render();}
function vBoard(m){
 if(S.loading)return m.append(h('div',{class:'skeleton'}),h('p',{class:'muted'},'Cek Kecocokan…'));
 const p=S.projects.find(x=>x.id===S.pid);
 if(!S.recipe||!S.recipe.managed)return m.append(h('div',{class:'empty'},h('p',{},'Pilih proyek dari Proyek Saya untuk membuka papan.'),
  h('button',{class:'btn btn--cta',onclick:()=>nav('projects')},'Ke Proyek Saya')));
 m.append(head('Papan Perakitan: '+(p?p.name:S.recipe.name),'Seret kartu dari katalog ke zona yang sesuai, lalu pratinjau sebelum diterapkan.',
  h('select',{'aria-label':'Preset',onchange:e=>{(e.target.value?e.target.value.split(','):[]).forEach(addRef);}},
   h('option',{value:''},'Gunakan Preset…'),(S.presets||[]).map(x=>h('option',{value:x.refs.filter(r=>!(S.catalog.find(o=>o.object_id===idOf(r))||{}).type||(S.catalog.find(o=>o.object_id===idOf(r))||{}).type!=='template').join(',')},x.title)))));
 const objs=S.catalog.filter(o=>o.type!=='template');
 const chip=(on,l,fn)=>h('button',{class:'chip','aria-pressed':on?'true':'false',onclick:fn},l);
 const catalog=h('section',{class:'panel','aria-label':'Katalog Objek'},
  h('div',{class:'row'},h('h2',{class:'grow'},'Katalog Objek'),h('span',{class:'badge'},objs.length+' tersedia')),
  h('label',{class:'search'},ico('search'),h('input',{type:'search',placeholder:'Cari fitur, halaman, perintah...','aria-label':'Cari objek',value:S.q,
   onchange:async e=>{S.q=e.target.value;await guard(loadCatalog);render();}})),
  h('div',{class:'row',role:'group','aria-label':'Filter sumber workspace'},['local','official','community'].map(t=>chip(S.ws===t,TRUST[t],
   async()=>{S.ws=S.ws===t?'':t;await guard(loadCatalog);render();}))),
  h('div',{class:'row',role:'group','aria-label':'Kategori objek'},[chip(!S.cat,'Semua',async()=>{S.cat='';await guard(loadCatalog);render();}),
   ...S.cats.map(c=>chip(S.cat===c,c,async()=>{S.cat=S.cat===c?'':c;await guard(loadCatalog);render();}))]),
  objs.length?objs.map(o=>cardEl(o,true)):h('p',{class:'muted'},'Tidak ada objek yang cocok.'));
 const installed=S.recipe.objects.map(o=>o.ref),
  entries=[...installed.map(r=>({id:idOf(r),ref:r,state:S.removes.includes(idOf(r))?'remove':'ok'})),...S.adds.map(a=>({id:a,ref:a,state:'add'}))];
 const zones=ZONES.map(([tab,label])=>h('div',{class:'zone',ondragover:e=>{e.preventDefault();e.currentTarget.classList.add('over')},
   ondragleave:e=>e.currentTarget.classList.remove('over'),ondrop:e=>{e.preventDefault();const o=e.dataTransfer.getData('text/plain');
    const obj=S.catalog.find(x=>x.object_id===o);if(obj&&obj.tab!==tab)return toast('Kartu ini milik zona '+obj.tab);addRef(o);}},
   h('h3',{},label),(tab==='Template Utama'?[h('div',{class:'card'},h('strong',{},S.recipe.template),h('span',{class:'muted'},'Dipilih saat proyek dibuat'))]:[]),
   entries.filter(e=>{const o=bySlug(e.id);return o&&o.tab===tab}).map(e=>h('div',{class:'card'+(S.sel===e.id?' sel':''),draggable:true,
    ondragstart:ev=>ev.dataTransfer.setData('text/plain',e.id),onclick:()=>{S.sel=e.id;render();}},
    h('div',{class:'row'},h('strong',{class:'grow'},bySlug(e.id).title),
     e.state==='add'?h('span',{class:'badge ok'},'Akan dipasang'):e.state==='remove'?h('span',{class:'badge bad'},'Akan dicabut'):h('span',{class:'badge'},'Terpasang'),
     h('button',{class:'btn btn--ghost','aria-label':'Keluarkan',onclick:ev=>{ev.stopPropagation();dropRef(e.id)}},'×'))))));
 const insp=h('aside',{class:'inspector panel detail'+(S.sel?' open':'')},h('div',{class:'kicker'},'Keterangan objek'),inspector(),S.sel?h('button',{class:'btn',onclick:()=>{S.sel=null;render();}},'Tutup'):null);
 const n=S.adds.length+S.removes.length;
 m.append(h('div',{class:'board'},catalog,h('section',{'aria-label':'Kanvas Perakitan'},zones),insp),
  h('div',{class:'bar row',role:'region','aria-label':'Bilah aksi'},h('span',{class:'grow'},n?n+' perubahan menunggu (+'+S.adds.length+' / −'+S.removes.length+')':'Belum ada perubahan'),
   h('button',{class:'btn btn--cta',disabled:!n,onclick:previewChange},'Pratinjau & Terapkan')));}
function cardEl(o,drag,pick){return h('div',{class:'card'+((pick?S.cdet&&S.cdet.object_id===o.object_id:S.sel===o.object_id)?' sel':''),draggable:drag,tabindex:pick?'0':false,
 ondragstart:e=>e.dataTransfer.setData('text/plain',o.object_id),onclick:()=>{if(pick)pick(o);else{S.sel=o.object_id;render();}},onkeydown:e=>{if(pick&&e.key==='Enter')pick(o);}},
 h('div',{class:'row'},h('strong',{class:'grow'},o.title),h('span',{class:'badge'},o.trust_label)),
 h('div',{class:'muted'},o.summary),h('div',{class:'row'},h('span',{class:'badge'},o.edit_label),h('span',{class:'badge'},o.category),
  drag?h('button',{class:'btn',onclick:e=>{e.stopPropagation();addRef(o.object_id)}},'Tambah'):null));}
function inspector(){const o=S.catalog.find(x=>x.object_id===S.sel);
 if(!o)return h('p',{class:'muted'},'Klik sebuah kartu untuk melihat penjelasannya.');
 return h('div',{},h('h3',{},o.title),h('p',{},o.summary),h('p',{class:'muted'},o.quick_start),
  o.requires.length?h('p',{},'Prasyarat otomatis: '+o.requires.join(', ')):null,
  o.parameters.map(p=>h('div',{},h('label',{class:'field__label'},p.label),
   h('input',{value:S.params[p.name]??p.default??'',class:'w100',onchange:e=>{S.params[p.name]=e.target.value}}))),
  o.has_design?h('button',{class:'btn',onclick:()=>designPreview(o.ref)},'Pratinjau DESIGN.md'):null);}
/* ---- 3. Pratinjau & terapkan ---- */
function modal(title,body,actions=[]){closeModal();const b=h('div',{class:'modal-backdrop',id:'modal',onclick:e=>{if(e.target===b)closeModal()}},
 h('div',{class:'modal',role:'dialog','aria-modal':'true','aria-label':title},h('h2',{},title),body,
  h('div',{class:'row end'},h('button',{class:'btn',onclick:closeModal},'Tutup'),...actions)));
 document.body.append(b);return b;}
function closeModal(){const m=$('#modal');if(m)m.remove();}
async function previewChange(){const params={};for(const[k,v]of Object.entries(S.params))if(v!=='')params[k]=v;
 await guard(async()=>previewModal(await api('/api/projects/'+S.pid+'/plan',{add:S.adds,remove:S.removes,params})));}
function previewModal(plan){
 const body=h('div',{});
 if(plan.empty)body.append(h('p',{},'Proyek Anda sudah sesuai dengan rancangan saat ini — tidak ada perubahan yang perlu diterapkan.'));
 else{body.append(h('p',{class:'pre'},plan.human_summary));
  if(plan.community_warning)body.append(h('div',{class:'banner'},plan.community_warning));
  if(plan.status!=='ok')body.append(h('div',{class:'banner'},'Rencana diblokir: '+[...plan.missing_deps.map(d=>'butuh '+d),
   ...plan.conflicts.map(c=>c.message),...plan.blocked_hooks.map(x=>'hook belum disetujui: '+x)].join('; ')));
  body.append(h('details',{},h('summary',{},'Lihat Detail Kode (Diff)'),h('pre',{},plan.diff||'(tidak ada diff)')));}
 const apply=h('button',{class:'btn btn--cta',disabled:plan.empty||plan.status!=='ok',onclick:()=>doApply(plan,body,apply)},'Terapkan Sekarang');
 modal('Pratinjau Perubahan',body,[apply]);}
async function doApply(plan,body,btn){btn.disabled=true;body.replaceChildren(h('div',{class:'skeleton'}),
 h('p',{},'Menyiapkan kerangka → Memasang fitur → Mencatat audit…'));
 try{const r=await api('/api/apply',{plan_id:plan.plan_id});body.replaceChildren(h('p',{},'Selesai! '+r.human_summary.split('\n')[0]),
  h('div',{class:'row'},h('button',{class:'btn btn--primary',onclick:async()=>{closeModal();await loadProjects();if(r.project_id)openHealth(r.project_id);}},'Buka Status Proyek'),
   h('button',{class:'btn',onclick:()=>copy(r.agent_command)},'Salin Perintah untuk AI Agent')));S.adds=[];S.removes=[];
 }catch(e){body.replaceChildren(h('div',{class:'banner',role:'alert'},e.message),
  h('p',{class:'muted'},'Berkas proyek dipulihkan otomatis ke kondisi sebelumnya bila penerapan terhenti di tengah jalan.'));}}
function copy(t){(navigator.clipboard?navigator.clipboard.writeText(t):Promise.reject()).then(()=>toast('Disalin'),()=>toast(t));}
async function designPreview(ref){await guard(async()=>{const d=await api('/api/catalog/design?ref='+encodeURIComponent(ref));modal('Pratinjau DESIGN.md',h('pre',{},d.markdown));});}
/* ---- 5. Katalog & Workspace ---- */
/* ---- Penjelajah & editor objek ---- */
const esc=t=>t.replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;');
const STR=/"(?:[^"\\\n]|\\.)*"|'(?:[^'\\\n]|\\.)*'/.source;
const HL={
 python:[[/#.*/.source,'c'],[/"{3}[\s\S]*?"{3}|'{3}[\s\S]*?'{3}/.source,'s'],[STR,'s'],[/\b(?:def|class|import|from|return|if|elif|else|for|while|in|not|and|or|is|None|True|False|with|as|try|except|finally|raise|pass|lambda|yield|async|await)\b/.source,'k'],[/\b\d+(?:\.\d+)?\b/.source,'n']],
 yaml:[[/#.*/.source,'c'],[STR,'s'],[/^[ \t-]*[\w.\/@-]+(?=:)/.source,'t'],[/\b(?:true|false|null)\b/.source,'k'],[/\b\d+(?:\.\d+)*\b/.source,'n']],
 html:[[/<!--[\s\S]*?-->/.source,'c'],[/\{%[\s\S]*?%\}|\{\{[\s\S]*?\}\}|\{#[\s\S]*?#\}/.source,'a'],[/<\/?[\w:-]+|\/?>/.source,'t'],[STR,'s'],[/[\w:@.-]+(?==)/.source,'k']],
 css:[[/\/\*[\s\S]*?\*\//.source,'c'],[STR,'s'],[/[\w-]+(?=\s*:)/.source,'k'],[/#[0-9a-fA-F]{3,8}\b|\b\d+(?:\.\d+)?(?:px|rem|em|%|vh|vw)?/.source,'n']],
 js:[[/\/\/.*|\/\*[\s\S]*?\*\//.source,'c'],[STR+'|`[^`]*`','s'],[/\b(?:const|let|var|function|return|if|else|for|while|of|in|new|class|import|export|from|async|await|try|catch|throw|true|false|null|undefined)\b/.source,'k'],[/\b\d+(?:\.\d+)?\b/.source,'n']],
 json:[[STR,'s'],[/\b(?:true|false|null)\b/.source,'k'],[/-?\b\d+(?:\.\d+)?\b/.source,'n']],
 toml:[[/#.*/.source,'c'],[STR,'s'],[/^\s*\[[^\]\n]+\]/.source,'t'],[/\b(?:true|false)\b/.source,'k'],[/\b\d+(?:\.\d+)*\b/.source,'n']],
 md:[[/^#{1,6} .*/.source,'k'],[/`[^`\n]+`/.source,'s'],[/\*\*[^*\n]+\*\*/.source,'a']]};
function highlight(code,lang){const rules=HL[lang];if(!rules)return esc(code);
 const re=new RegExp(rules.map(r=>'('+r[0]+')').join('|'),'gm');let out='',last=0,m;
 while((m=re.exec(code))){if(m[0]===''){re.lastIndex++;continue;}
  const i=m.slice(1).findIndex(x=>x!==undefined);out+=esc(code.slice(last,m.index))+'<span class="'+rules[i][1]+'">'+esc(m[0])+'</span>';last=m.index+m[0].length;}
 return out+esc(code.slice(last));}
function codeEditor(initial,lang,readonly,onchange){
 const gut=h('pre',{class:'ed-g','aria-hidden':'true'}),hl=h('pre',{class:'ed-h','aria-hidden':'true'}),
  ta=h('textarea',{class:'ed-t',spellcheck:'false',wrap:'off','aria-label':'Isi berkas'});
 ta.value=initial;ta.readOnly=readonly;
 const paint=()=>{const v=ta.value;hl.innerHTML=highlight(v,lang)+'\n\n';gut.textContent=Array.from({length:v.split('\n').length},(_,i)=>i+1).join('\n');};
 const sync=()=>{hl.scrollTop=ta.scrollTop;hl.scrollLeft=ta.scrollLeft;gut.scrollTop=ta.scrollTop;};
 ta.addEventListener('input',()=>{paint();if(onchange)onchange(ta.value);});
 ta.addEventListener('scroll',sync);
 ta.addEventListener('keydown',e=>{if(e.key==='Tab'&&!readonly&&!e.shiftKey){e.preventDefault();ta.setRangeText('  ',ta.selectionStart,ta.selectionEnd,'end');ta.dispatchEvent(new Event('input'));}});
 paint();return {el:h('div',{class:'ed'},gut,h('div',{class:'ed-w'},hl,ta)),ta};}
const verless=r=>r.replace(/@[\d][^/]*$/,'');
async function openExplorer(d,pick){
 const E={id:d.object_id,title:d.title,editable:d.editable,path:null,orig:'',cur:'',tree:null,ed:null};
 try{E.tree=await api('/api/catalog/object/tree?ref='+encodeURIComponent(E.id));}catch(e){return toast(e.message);}
 E.editable=E.tree.editable;
 const treeEl=h('div',{class:'xtree',role:'tree','aria-label':'Berkas objek'}),pane=h('div',{}),msg=h('div',{});
 const dirty=()=>E.path&&E.cur!==E.orig;
 const saveBtn=h('button',{class:'btn btn--cta',disabled:true,onclick:save},'Simpan');
 const setMsg=(t,cls)=>msg.replaceChildren(t?h('div',{class:'banner '+(cls||'')},t):'');
 const upd=()=>{saveBtn.disabled=!(E.editable&&dirty());saveBtn.textContent=dirty()?'Simpan *':'Simpan';};
 function drawTree(){const items=[...E.tree.dirs.map(p=>({p,dir:1})),...E.tree.files.map(f=>({p:f.path}))].sort((a,b)=>a.p<b.p?-1:1);
  treeEl.replaceChildren(...items.map(it=>{const dep=it.p.split('/').length-1,name=it.p.split('/').pop(),pad='\u00a0\u00a0'.repeat(dep);
   return it.dir?h('div',{class:'xd'},pad+name+'/'):h('button',{role:'treeitem','aria-current':E.path===it.p?'true':'false',title:it.p,onclick:()=>openFile(it.p)},pad+name);}));}
 async function openFile(path){if(dirty()&&!confirm('Perubahan di '+E.path+' belum disimpan. Buang?'))return;
  setMsg('');let f;try{f=await api('/api/catalog/object/file?ref='+encodeURIComponent(E.id)+'&path='+encodeURIComponent(path));}
  catch(e){E.path=path;E.orig=E.cur='';pane.replaceChildren(h('p',{class:'muted'},path),h('div',{class:'banner warn'},e.message));drawTree();upd();return;}
  E.path=f.path;E.orig=E.cur=f.content;
  E.ed=codeEditor(f.content,f.language,!E.editable,v=>{E.cur=v;upd();});
  pane.replaceChildren(h('div',{class:'row'},h('span',{class:'mono grow path'},f.path),h('span',{class:'badge'},f.language),h('span',{class:'muted'},f.size+' byte')),E.ed.el);
  drawTree();upd();}
 async function save(){setMsg('');try{const r=await api('/api/catalog/object/file',{ref:E.id,path:E.path,content:E.cur});
   E.orig=E.cur;upd();toast('Tersimpan; katalog disinkronkan');
   if(r.errors&&r.errors.length)setMsg('Disimpan, tetapi ada catatan sinkron: '+r.errors.map(x=>x.message).join('; '),'warn');
   const f=await api('/api/catalog/object/tree?ref='+encodeURIComponent(E.id));E.tree=f;drawTree();
   await guard(loadCatalog);try{S.cdet=await api('/api/catalog/object?ref='+encodeURIComponent(E.id));}catch(e){}render();}
  catch(e){setMsg(e.message);}}
 const acts=[saveBtn];
 if(!E.editable)acts.unshift(h('button',{class:'btn',onclick:async()=>{closeModal();await forkObject(d);}},'Salin ke @local & Ubah'));
 const b=modal('Berkas objek: '+E.title,h('div',{},
  h('p',{class:'muted'},E.editable?'Objek milik Anda: pilih berkas, ubah, lalu Simpan. Katalog diperbarui otomatis.':'Hanya baca. Objek resmi/komunitas tidak diubah langsung; salin ke @local untuk mengubahnya.'),
  msg,h('div',{class:'xgrid'},treeEl,pane)),acts);
 b.firstChild.classList.add('xl');drawTree();
 const first=pick||(E.tree.files.find(f=>f.path==='kit-object.yaml')||E.tree.files[0]||{}).path;if(first)await openFile(first);}
async function forkObject(d){let r;await guard(async()=>{r=await api('/api/catalog/object/fork',{ref:d.ref});});
 if(!r)return;toast('Salinan dibuat: '+r.ref);S.wsl=null;await guard(loadCatalog);
 let nd=null;await guard(async()=>{nd=await api('/api/catalog/object?ref='+encodeURIComponent(r.ref));S.cdet=nd;});render();if(nd)openExplorer(nd);}
function newObjectDialog(){const loc=S.wsl.filter(w=>w.trust==='local'&&w.type==='directory');
 if(!loc.length){return modal('Objek Baru',h('div',{},h('p',{},'Objek baru dibuat di workspace milik Anda, tetapi belum ada.'),
  h('p',{class:'muted'},'Buka tab Workspace, tambahkan folder Anda (mis. C:\\kerja\\kit-saya) dengan kepercayaan Milik Saya, lalu kembali ke sini.')));}
 const slug=h('input',{class:'w100',placeholder:'toko-kategori','aria-label':'Slug'}),title=h('input',{class:'w100',placeholder:'Judul (opsional)','aria-label':'Judul'}),
  type=h('select',{class:'w100','aria-label':'Jenis'},[['ui-copy','Halaman/komponen UI (Salin-Milik)'],['package','Paket fitur (Terkelola)'],['template','Template utama'],['command','Perintah']].map(([v,l])=>h('option',{value:v},l))),
  wsel=h('select',{class:'w100','aria-label':'Workspace'},loc.map(w=>h('option',{value:w.namespace},'@'+w.namespace+' ('+(w.path||w.source)+')'))),err=h('div',{});
 modal('Objek Baru',h('div',{class:'stack'},h('p',{class:'muted'},'Membuat kerangka objek yang valid; isinya bisa Anda ubah di penjelajah berkas.'),
  h('label',{class:'field__label'},'Slug (huruf kecil-dan-tanda-hubung)'),slug,h('label',{class:'field__label'},'Judul'),title,h('label',{class:'field__label'},'Jenis'),type,
  h('label',{class:'field__label'},'Workspace'),wsel,err),
  [h('button',{class:'btn btn--cta',onclick:async()=>{err.replaceChildren();let r;
   try{r=await api('/api/objects/new',{slug:slug.value.trim(),type:type.value,title:title.value.trim()||null,workspace:wsel.value});}
   catch(e){return err.replaceChildren(h('div',{class:'banner'},e.message));}
   closeModal();toast('Objek dibuat: '+r.ref);S.wsl=null;await guard(loadCatalog);let nd=null;
   await guard(async()=>{nd=await api('/api/catalog/object?ref='+encodeURIComponent(r.ref));S.cdet=nd;});render();if(nd)openExplorer(nd);}},'Buat Objek')]);}
async function pickObject(o){await guard(async()=>{S.cdet=await api('/api/catalog/object?ref='+encodeURIComponent(o.ref));});render();}
function vCatalog(m){m.append(head('Katalog & Workspace','Jelajahi objek dari semua workspace dan kelola sumbernya.'));
 if(S.wsl===null){S.wsl=[];S.loading=true;
  guard(async()=>{S.wsl=(await api('/api/workspaces')).workspaces;await loadCatalog();}).then(()=>{S.loading=false;render();});
  return m.append(h('div',{class:'skeleton'}));}
 m.append(h('details',{class:'box'},h('summary',{},'Apa itu Katalog, Workspace, dan Objek?'),
  h('p',{},h('b',{},'Workspace'),' = folder (atau repo Git) berisi kumpulan objek, dengan namespace seperti @official atau @local. ',
   h('b',{},'Objek'),' = satu paket siap pasang (template, fitur, halaman UI, atau perintah) berupa folder berisi kit-object.yaml dan berkasnya. ',
   h('b',{},'Katalog'),' = daftar gabungan semua objek dari semua workspace yang terdaftar. Ubah objek lewat berkasnya, lalu Sinkronkan workspace.')));
 m.append(h('div',{class:'row',role:'tablist','aria-label':'Bagian katalog'},
  [['objects','Objek ('+S.catalog.length+')'],['workspaces','Workspace ('+S.wsl.length+')']].map(([k,l])=>
   h('button',{class:'chip',role:'tab','aria-pressed':(S.ctab||'objects')===k?'true':'false',onclick:()=>{S.ctab=k;render();}},l))));
 (S.ctab||'objects')==='objects'?catalogObjects(m):catalogWorkspaces(m);}
function catalogObjects(m){
 const chip=(on,l,fn)=>h('button',{class:'chip','aria-pressed':on?'true':'false',onclick:fn},l);
 m.append(h('section',{class:'filters'},h('label',{class:'search'},ico('search'),h('input',{type:'search',placeholder:'Cari objek...','aria-label':'Cari objek',value:S.q,
   onchange:async e=>{S.q=e.target.value;await guard(loadCatalog);render();}})),
  h('div',{class:'row',role:'group','aria-label':'Kategori'},[chip(!S.cat,'Semua',async()=>{S.cat='';await guard(loadCatalog);render();}),
   ...S.cats.map(c=>chip(S.cat===c,c,async()=>{S.cat=S.cat===c?'':c;await guard(loadCatalog);render();}))]),
  h('button',{class:'btn',onclick:newObjectDialog},ico('plus'),'Objek Baru')));
 const list=S.catalog.length?h('div',{class:'grid grid--sm'},S.catalog.map(o=>cardEl(o,false,pickObject))):h('div',{class:'empty'},'Tidak ada objek yang cocok.');
 m.append(h('div',{class:'catalog'},list,objectPanel()));}
function copyRow(label,val){return h('div',{class:'pathrow'},h('div',{class:'row'},h('span',{class:'muted grow'},label),
 h('button',{class:'btn btn--ghost btn--sm','aria-label':'Salin '+label,onclick:()=>copy(val)},'Salin')),h('div',{class:'mono path'},val));}
function objectPanel(){const d=S.cdet;
 if(!d)return h('aside',{class:'panel detail'},h('div',{class:'kicker'},'Keterangan objek'),h('p',{class:'muted'},'Klik sebuah kartu untuk melihat isi, prasyarat, lokasi folder, dan cara mengubahnya.'));
 const sec=(t,...k)=>h('div',{},h('div',{class:'lbl'},t),...k);
 const wiring=Object.entries(d.wiring).map(([k,v])=>h('li',{},k+': '+(Array.isArray(v)?v.map(x=>typeof x==='object'?JSON.stringify(x):x).join(', '):JSON.stringify(v))));
 return h('aside',{class:'panel detail','aria-label':'Keterangan objek'},
  h('div',{class:'row'},h('div',{class:'kicker grow'},'Keterangan objek'),h('button',{class:'btn btn--ghost','aria-label':'Tutup detail',onclick:()=>{S.cdet=null;render();}},'×')),
  h('h2',{},d.title),
  h('div',{class:'row'},h('span',{class:'badge'},d.trust_label),h('span',{class:'badge'},d.edit_label),h('span',{class:'badge'},d.type)),
  h('p',{},d.summary),d.quick_start?sec('Cara pakai',h('p',{class:'val'},d.quick_start)):null,
  d.requires.length?sec('Prasyarat (dipasang otomatis)',h('p',{class:'mono val'},d.requires.join(', '))):null,
  d.parameters.length?sec('Parameter',h('ul',{class:'val'},d.parameters.map(p=>h('li',{},p.label+' ('+p.name+', bawaan: '+(p.default??'-')+')')))):null,
  d.files.length?sec('Berkas yang disalin ke proyek ('+d.files.length+')',h('ul',{class:'mono val'},d.files.map(f=>h('li',{},f.dest)))):null,
  d.template_source?sec('Template',h('p',{class:'mono val'},d.template_source)):null,
  d.packages.length?sec('Paket yang ditambahkan',h('p',{class:'mono val'},d.packages.join(', '))):null,
  wiring.length?sec('Wiring terkelola',h('ul',{class:'val'},wiring)):null,
  d.env.length?sec('Variabel lingkungan',h('p',{class:'mono val'},d.env.join(', '))):null,
  d.has_migrations?h('div',{class:'banner warn'},'Membawa tabel database baru: jalankan migrate setelah memasang.'):null,
  sec('Lokasi',h('div',{class:'val'},copyRow('folder',d.folder),copyRow('manifest',d.manifest_file))),
  sec('Cara mengubah',h('p',{class:'val'},d.how_to_edit)),
  h('div',{class:'row'},h('button',{class:'btn btn--cta',onclick:()=>openExplorer(d)},'Buka Berkas & Kode'),
   d.editable?null:h('button',{class:'btn',onclick:()=>forkObject(d)},'Salin ke @local & Ubah'),
   h('button',{class:'btn',onclick:()=>analyzeDialog(d)},'Analisis dengan AI'),
   d.has_design?h('button',{class:'btn',onclick:()=>designPreview(d.ref)},'Pratinjau DESIGN.md'):null));}
function catalogWorkspaces(m){
 const src=h('input',{placeholder:'URL Git atau folder lokal',class:'grow','aria-label':'Sumber workspace'});
 m.append(h('p',{class:'muted'},'Workspace yang terdaftar. Sinkronkan setelah Anda mengubah berkas objek agar katalog mengikuti.'));
 m.append(S.wsl.length?h('table',{},h('tr',{},['Namespace','Kepercayaan','Objek','Sinkron terakhir','Lokasi',''].map(t=>h('th',{},t))),
  S.wsl.map(w=>h('tr',{},h('td',{class:'mono'},'@'+w.namespace),h('td',{},w.trust_label),h('td',{},String(w.objects)),
   h('td',{},w.last_synced_at||'Belum disinkronkan'),h('td',{class:'mono'},w.path||w.source),
   h('td',{},h('button',{class:'btn btn--sm',onclick:async e=>{e.target.disabled=true;e.target.textContent='Menyinkronkan…';
    await guard(async()=>{const r=await api('/api/workspaces/'+w.namespace+'/sync',{});toast(r.indexed+' objek terindeks');S.wsl=null;});render();}},'Sinkronkan'))))):
  h('div',{class:'empty'},h('p',{},'Belum ada workspace.'),h('p',{class:'muted'},'Tambahkan folder atau repo Git berisi objek.')));
 m.append(h('div',{class:'row'},src,h('button',{class:'btn',onclick:async()=>{await guard(async()=>{await api('/api/workspaces',{source:src.value});toast('Workspace ditambahkan');S.wsl=null;});render();}},'Tambah Workspace')));}
/* ---- Preset ---- */
function presetPanel(){
 if(S.psl===undefined){S.psl=null;guard(async()=>{const d=await api('/api/presets');S.psl=d.presets;S.pmiss=d.missing;}).then(render);}
 const box=h('div',{},h('h3',{},'Preset Proyek'),h('p',{class:'muted'},'Preset = Template Utama + komponen awal. Pakai di terminal: kit init . --preset <id>'));
 if(!S.psl)return(box.append(h('div',{class:'skeleton'})),box);
 box.append(h('table',{},h('tr',{},h('th',{},'Id'),h('th',{},'Judul'),h('th',{},'Template'),h('th',{},'Komponen'),h('th',{},'')),
  S.psl.map(x=>h('tr',{},h('td',{class:'mono'},x.id),h('td',{},x.title,x.builtin?h('span',{class:'badge'},'bawaan'):null),h('td',{},x.template_slug||'-'),
   h('td',{},x.slugs.join(', ')),h('td',{},h('button',{class:'btn btn--sm',onclick:()=>presetDialog(x)},x.builtin?'Salin & Ubah':'Ubah'),
    x.builtin?null:h('button',{class:'btn btn--danger btn--sm',onclick:async()=>{await guard(async()=>{await api('/api/presets/'+x.id+'/delete',{});S.psl=undefined;});render();}},'Hapus'))))));
 if(S.pmiss&&S.pmiss.length)box.append(h('p',{class:'muted'},'Disembunyikan karena komponennya belum ada di katalog: '+S.pmiss.join(', ')+'. Daftarkan workspace yang memuatnya.'));
 box.append(h('div',{class:'row'},h('button',{class:'btn',onclick:()=>presetDialog(null)},ico('plus'),'Preset Baru')));
 return box;}
async function presetDialog(src){
 let all=[];await guard(async()=>{all=(await api('/api/catalog')).objects;});
 const tpls=all.filter(o=>o.type==='template'),comps=all.filter(o=>o.type!=='template');
 const id=h('input',{class:'w100',placeholder:'nama-preset',value:src&&!src.builtin?src.id:''}),title=h('input',{class:'w100',value:src?src.title:''}),
  sum=h('input',{class:'w100',value:src?src.summary:''});
 const t=h('select',{class:'w100'},h('option',{value:''},'Tanpa template (komponen saja)'),
  tpls.map(o=>h('option',{value:o.slug,selected:src&&src.template_slug===o.slug},o.title)));
 const boxes=comps.map(o=>h('input',{type:'checkbox',value:o.slug,checked:!!(src&&src.slugs.includes(o.slug))}));
 modal(src?'Ubah Preset':'Preset Baru',h('div',{},h('label',{class:'field__label'},'Id (huruf kecil, angka, tanda hubung)'),id,
  h('label',{class:'field__label'},'Judul'),title,h('label',{class:'field__label'},'Ringkasan'),sum,h('label',{class:'field__label'},'Template Utama'),t,
  h('label',{class:'field__label'},'Komponen'),h('div',{},comps.map((o,i)=>h('label',{class:'row'},boxes[i],o.title+' ('+o.slug+')')))),
  [h('button',{class:'btn btn--cta',onclick:async()=>{await guard(async()=>{await api('/api/presets',{id:id.value,title:title.value,summary:sum.value,
   template:t.value,slugs:boxes.filter(b=>b.checked).map(b=>b.value)});closeModal();S.psl=undefined;toast('Preset disimpan');});render();}},'Simpan Preset')]);}
/* ---- Koneksi AI (BYOK), analisis objek, dan MCP ---- */
function aiPanel(){
 if(S.ai===undefined){S.ai=null;guard(async()=>{S.ai=await api('/api/ai');}).then(()=>{if(S.view==='settings')render();});}
 const box=h('section',{class:'box',id:'ai-box'},h('h3',{},'Koneksi AI (opsional)'),
  h('p',{class:'muted'},'AI hanya membantu menjelaskan objek. Inti radian-kit (pasang, hapus, verifikasi) tidak pernah memanggil AI. API Key yang Anda tempel disimpan terenkripsi di komputer ini dan tidak pernah ditampilkan lagi.'));
 if(!S.ai){box.append(h('div',{class:'skeleton'}));return box;}
 const act=async(fn,ok)=>{await guard(async()=>{S.ai=await fn();if(ok)toast(ok);});render();};
 box.append(h('div',{class:'row'},h('button',{class:'chip','aria-pressed':S.ai.active?'false':'true',onclick:()=>act(()=>api('/api/ai/active',{id:null}),'AI dimatikan')},'Matikan AI'),
  h('button',{class:'btn',onclick:()=>aiDialog()},ico('plus'),'Tambah Profil AI')));
 box.append(S.ai.profiles.length?h('div',{class:'stack'},S.ai.profiles.map(p=>h('div',{class:'panel'},
   h('div',{class:'row'},h('b',{class:'grow'},p.name),p.id===S.ai.active?h('span',{class:'badge ok'},'Aktif'):null,h('span',{class:'badge'},p.local?'Lokal (Ollama)':'OpenAI Kompatibel')),
   h('p',{class:'muted'},p.model+' · '+(p.host||'-')+' · '+p.key_status),
   h('div',{class:'row'},
    p.id===S.ai.active?null:h('button',{class:'btn btn--sm',onclick:()=>act(()=>api('/api/ai/active',{id:p.id}),'Profil aktif: '+p.name)},'Pakai'),
    h('button',{class:'btn btn--sm',onclick:async e=>{e.target.disabled=true;e.target.textContent='Menguji…';
     try{const r=await api('/api/ai/test',{id:p.id});toast('Terhubung ('+r.ms+' ms): '+r.reply);}catch(x){toast(x.message);}e.target.disabled=false;e.target.textContent='Uji Koneksi';}},'Uji Koneksi'),
    h('button',{class:'btn btn--sm',onclick:()=>aiDialog(p)},'Ubah'),
    h('button',{class:'btn btn--sm btn--ghost',onclick:()=>{if(confirm('Hapus profil '+p.name+'?'))act(()=>api('/api/ai/profiles/'+p.id+'/delete',{}),'Profil dihapus');}},'Hapus'))))):
  h('p',{class:'muted'},'Belum ada profil. AI nonaktif.'));
 return box;}
function aiDialog(p){const e=p||{kind:'byok',base_url:'https://api.openai.com/v1',model:'',name:'',id:''};
 const kind=h('select',{class:'w100','aria-label':'Jenis'},[['byok','OpenAI Kompatibel (API Key)'],['ollama','Ollama lokal (komputer ini)']].map(([v,l])=>h('option',{value:v,selected:e.kind===v},l)));
 const inp=(ph,v,l)=>h('input',{class:'w100',placeholder:ph,value:v||'','aria-label':l});
 const name=inp('OpenAI pribadi',e.name,'Nama'),id=inp('openai',e.id,'Id'),model=inp('gpt-4o-mini',e.model,'Model'),url=inp('https://api.openai.com/v1',e.base_url,'Base URL'),
  key=h('input',{class:'w100',type:'password',autocomplete:'off',placeholder:p&&p.key_ready?'(tersimpan; kosongkan bila tidak diganti)':'sk-...',value:'','aria-label':'API Key'});
 if(p)id.disabled=true;
 const pick=h('select',{class:'w100 hidden','aria-label':'Pilih model'}),status=h('div',{});
 pick.addEventListener('change',()=>{if(pick.value)model.value=pick.value;});
 const probe=h('button',{class:'btn',type:'button'},'Uji & Muat Model');
 probe.onclick=async()=>{probe.disabled=true;probe.textContent='Menguji…';status.replaceChildren();
  try{const r=await api('/api/ai/probe',{kind:kind.value,id:id.value.trim(),base_url:kind.value==='byok'?url.value.trim():'',api_key:kind.value==='byok'?key.value:''});
   if(r.base_url_changed)url.value=r.base_url;
   pick.replaceChildren(h('option',{value:''},r.count?'Pilih model ('+r.count+')…':'Tidak ada model'),...r.models.map(m=>h('option',{value:m,selected:m===model.value},m)));
   pick.classList.toggle('hidden',!r.count);
   if(r.count&&!r.models.includes(model.value)){model.value=r.models[0];pick.value=r.models[0];}
   status.replaceChildren(h('div',{class:'banner ok'},'Terhubung ke '+r.host+' ('+r.ms+' ms). '+r.count+' model tersedia.'+(r.base_url_changed?' Base URL disesuaikan menjadi '+r.base_url+'.':'')));}
  catch(x){pick.classList.add('hidden');status.replaceChildren(h('div',{class:'banner'},x.message));}
  probe.disabled=false;probe.textContent='Uji & Muat Model';};
 const err=h('div',{}),byok=h('div',{class:'stack'},h('label',{class:'field__label'},'Base URL (https; OpenAI, OpenRouter, Groq, LiteLLM, dll.)'),url,
  h('label',{class:'field__label'},'API Key'),key,
  h('p',{class:'muted'},'Tempel API Key langsung. Disimpan terenkripsi di komputer ini (Windows: DPAPI, hanya akun Anda yang bisa membukanya) dan tidak pernah ditampilkan lagi.'));
 const sync=()=>{byok.style.display=kind.value==='byok'?'':'none';};kind.addEventListener('change',sync);
 const warn=h('div',{class:'banner warn'},'Saat Anda memakai "Analisis dengan AI", isi manifest (dan berkas yang Anda pilih) dikirim ke penyedia yang Anda pilih. Anda selalu melihat pratinjau dan diminta persetujuan dulu. Ollama lokal tidak mengirim data keluar komputer.');
 modal(p?'Ubah Profil AI':'Tambah Profil AI',h('div',{class:'stack'},
  h('label',{class:'field__label'},'Jenis'),kind,h('label',{class:'field__label'},'Nama tampilan'),name,h('label',{class:'field__label'},'Id (huruf kecil-dan-tanda-hubung)'),id,
  byok,h('div',{class:'row'},probe),status,
  h('label',{class:'field__label'},'Model'),pick,model,warn,err),
  [h('button',{class:'btn btn--cta',onclick:async()=>{err.replaceChildren();const k=kind.value;
    try{S.ai=await api('/api/ai/profiles',{id:id.value.trim(),name:name.value.trim()||id.value.trim(),kind:k,model:model.value.trim(),
      base_url:k==='byok'?url.value.trim():'',api_key_env:(p&&p.api_key_env)||'',api_key:k==='byok'?key.value:''});}
    catch(x){return err.replaceChildren(h('div',{class:'banner'},x.message));}
    closeModal();toast('Profil disimpan');render();}},'Simpan Profil')]);sync();}
async function analyzeDialog(d){
 const files=h('input',{type:'checkbox','aria-label':'Sertakan isi berkas'}),consent=h('input',{type:'checkbox','aria-label':'Saya setuju data dikirim'}),
  info=h('div',{}),det=h('div',{}),out=h('div',{}),go=h('button',{class:'btn btn--cta'},'Kirim ke AI');
 let pv=null;
 const load=async()=>{try{pv=await api('/api/ai/analyze',{ref:d.ref,preview:true,include_files:files.checked});}
  catch(e){info.replaceChildren(h('div',{class:'banner warn'},e.message),h('div',{class:'row'},h('button',{class:'btn',onclick:()=>{closeModal();nav('settings');}},'Buka Pengaturan & AI')));go.disabled=true;det.replaceChildren();return;}
  go.disabled=false;
  info.replaceChildren(h('p',{},pv.local?'Diproses oleh Ollama di komputer ini ('+pv.model+'). Tidak ada data keluar.':'Akan dikirim ke '+pv.host+' (model '+pv.model+'): '+pv.chars+' karakter dari '+pv.files.length+' berkas.'));
  det.replaceChildren(h('details',{class:'box'},h('summary',{},'Lihat persis yang dikirim ('+pv.files.map(f=>f.path).join(', ')+')'),h('pre',{},pv.prompt)));
  consent.disabled=pv.local;consentRow.style.display=pv.local?'none':'';};
 const consentRow=h('label',{class:'row'},consent,h('span',{},'Saya sudah memeriksa pratinjau dan setuju data ini dikirim ke penyedia AI.'));
 files.addEventListener('change',load);
 go.addEventListener('click',async()=>{out.replaceChildren();go.disabled=true;go.textContent='Menganalisis…';
  try{const r=await api('/api/ai/analyze',{ref:d.ref,include_files:files.checked,consent:consent.checked});out.replaceChildren(h('h3',{},'Hasil analisis AI'),h('pre',{class:'ai-out'},r.answer),h('p',{class:'muted'},'Jawaban AI bisa keliru; periksa kembali sebelum dipakai.'));}
  catch(e){out.replaceChildren(h('div',{class:'banner'},e.message));}
  go.disabled=false;go.textContent='Kirim ke AI';});
 modal('Analisis dengan AI: '+d.title,h('div',{class:'stack'},h('p',{class:'muted'},'AI membantu menjelaskan cara kerja objek ini. Periksa dulu apa yang akan dikirim.'),
  h('label',{class:'row'},files,h('span',{},'Sertakan juga isi berkas objek (maks. 8 berkas, tanpa .env/kunci)')),info,det,consentRow,out),[go]).firstChild.classList.add('xl');
 await load();}
function mcpPanel(){
 if(S.mcp===undefined){S.mcp=null;guard(async()=>{S.mcp=await api('/api/mcp');}).then(()=>{if(S.view==='settings')render();});}
 const box=h('section',{class:'box'},h('h3',{},'MCP untuk AI coding agent'));
 if(!S.mcp){box.append(h('div',{class:'skeleton'}));return box;}
 const m=S.mcp,ci=S.mcpc||m.clients[0].id,cl=m.clients.find(c=>c.id===ci);
 const res=h('div',{});
 box.append(h('div',{class:'stack'},h('p',{},'MCP (Model Context Protocol) adalah cara agen AI seperti Claude Code atau Cursor memakai radian-kit sebagai alat. Tombol di bawah hanya menyalin pengaturan; pengaturan itu perlu Anda tempel sekali ke agen AI Anda.'),
  h('ol',{},m.flow.map(x=>h('li',{},x))),
  h('div',{class:'row',role:'tablist','aria-label':'Klien MCP'},m.clients.map(c=>h('button',{class:'chip',role:'tab','aria-pressed':c.id===ci?'true':'false',onclick:()=>{S.mcpc=c.id;render();}},c.name))),
  h('p',{},cl.how),h('pre',{},cl.text),
  h('div',{class:'row'},h('button',{class:'btn',onclick:()=>copy(cl.text)},'Salin untuk '+cl.name),
   h('button',{class:'btn btn--cta',onclick:async e=>{e.target.disabled=true;e.target.textContent='Menguji…';res.replaceChildren();
    try{const r=await api('/api/mcp/test',{});res.replaceChildren(h('div',{class:'banner ok'},'Server MCP berjalan: '+r.tools.length+' alat tersedia ('+r.tools.join(', ')+').'));}
    catch(x){res.replaceChildren(h('div',{class:'banner'},x.message));}e.target.disabled=false;e.target.textContent='Uji MCP';}},'Uji MCP')),res,
  m.on_path?null:h('div',{class:'banner warn'},'Perintah radian-kit belum ada di PATH; pengaturan di atas memakai path Python saat ini. Pasang global dengan: uv tool install --editable .'),
  h('details',{class:'box'},h('summary',{},'Alat yang tersedia untuk agen (6)'),h('ul',{},m.tools.map(t=>h('li',{},h('b',{class:'mono'},t[0]),' — ',t[1]))))));
 return box;}
/* ---- Pengaturan & AI ---- */
function vSettings(m){m.append(head('Pengaturan & AI','Preset, koneksi AI opsional, MCP, dan tema tampilan.'));
 m.append(h('h3',{},'Workspace'),h('p',{class:'muted'},'Daftar dan sinkron workspace kini ada di layar Katalog & Workspace.'),
  h('div',{class:'row'},h('button',{class:'btn',onclick:()=>{S.ctab='workspaces';nav('catalog');}},'Buka Workspace')),
  presetPanel(),
  aiPanel(),mcpPanel(),
  h('h3',{},'Tema'),h('div',{class:'row'},[['auto','Otomatis'],['light','Terang'],['dark','Gelap']].map(([k,l])=>h('button',{class:'btn',onclick:()=>setTheme(k)},l))));}
if($('meta[name=rk-reload]')){let boot=null;setInterval(async()=>{try{const b=(await api('/api/ping')).boot;
 if(boot===null)boot=b;else if(b!==boot)location.reload();}catch(e){}},1000);}
loadProjects().then(()=>{const m=/^#(board|health)\/(\d+)$/.exec(location.hash);
 if(m)(m[1]==='board'?openBoard:openHealth)(+m[2]);else if(location.hash.startsWith('#catalog')){const c=/^#catalog\/(workspaces|obj\/(.+))$/.exec(location.hash);
  if(c&&c[1]==='workspaces')S.ctab='workspaces';
  if(c&&c[2]){S.view='catalog';S.wsl=[];S.loading=true;render();
   guard(async()=>{S.wsl=(await api('/api/workspaces')).workspaces;await loadCatalog();}).then(async()=>{S.loading=false;
    const o=S.catalog.find(x=>x.object_id===decodeURIComponent(c[2]));if(o)await pickObject(o);else render();});}
  else nav('catalog');}else if(location.hash==='#settings')nav('settings');});
"""


def render_page(token: str, nonce: str, *, reload: bool = False) -> str:
    flag = '<meta name="rk-reload" content="1">' if reload else ""
    return (
        '<!doctype html><html lang="id"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        f'<meta name="rk-token" content="{escape(token)}">{flag}<title>radian-kit — Visual Board</title>'
        f'<link rel="icon" type="image/svg+xml" href="{escape(logo_data_uri())}">'
        f'<style nonce="{escape(nonce)}">{CSS}</style></head><body><aside class="rail"></aside><main></main>'
        f'<script nonce="{escape(nonce)}">{JS}</script></body></html>'
    )
