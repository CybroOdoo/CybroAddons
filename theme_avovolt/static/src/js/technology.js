import { registry } from "@web/core/registry";
import { Interaction } from "@web/public/interaction";

/* AvoVolt Technology page interactions. Page-scoped; global site interactions stay in main.js. */
function initAvovoltTechnology() {
  const init = () => {
    const root = document.querySelector('.technology-page');
    if (!root) return;
    const svg = root.querySelector('#tcDiagram');
    const tabs = root.querySelector('#tcTabs');
    const panel = root.querySelector('#tcPanel');
    if (!svg || !tabs || !panel) return;

    const NS = 'http://www.w3.org/2000/svg';
    const parts = [
      {id:'grid',n:'01',name:'Grid & renewables',sub:'Utility supply',category:'Infrastructure',desc:'A high-capacity grid connection supplies the station. Incoming power is monitored so the hub can operate within the available site capacity.',specs:[['Supply','AC grid'],['Control','Smart load'],['Source','Renewable']]},
      {id:'cabinet',n:'02',name:'Power cabinet',sub:'SiC conversion',desc:'The power cabinet converts incoming AC power into controlled DC output. Silicon-carbide power electronics support high efficiency and precise power delivery.',specs:[['Technology','SiC'],['Efficiency','Up to 96%'],['Output','DC power']]},
      {id:'battery',n:'03',name:'Battery buffer',sub:'Energy storage',desc:'A battery buffer stores energy and supports peak demand. It helps balance station load and deliver high charging power when grid supply is constrained.',specs:[['Role','Peak support'],['Control','Load balance'],['Benefit','Grid flexibility']]},
      {id:'dispenser',n:'04',name:'Liquid-cooled dispenser',sub:'350 kW · 500 A',category:'Delivery',desc:'Coolant flows through the cable and connector, sustaining 500 A without overheating while keeping the cable slim and light enough to handle with one hand.',specs:[['Max current','500 A'],['Voltage','200–920 V'],['Peak output','350 kW']]},
      {id:'cloud',n:'05',name:'Software & cloud',sub:'Network intelligence',category:'Intelligence',desc:'Cloud software monitors chargers, manages station operations and connects the network through open communication protocols.',specs:[['Protocol','OCPP 2.0.1'],['Monitoring','Live'],['Network uptime','98.7%']]}
    ];
    const nodes = [
      {id:'grid',x:82,y:195,w:150,h:92,label:'Grid & renewables',sub:'Utility supply',icon:'grid'},
      {id:'cabinet',x:310,y:195,w:166,h:92,label:'Power cabinet',sub:'SiC conversion',icon:'cabinet'},
      {id:'battery',x:550,y:195,w:166,h:92,label:'Battery buffer',sub:'Energy storage',icon:'battery'},
      {id:'dispenser',x:790,y:195,w:166,h:92,label:'Dispenser',sub:'350 kW · 500 A',icon:'charger'},
      {id:'vehicle',x:1080,y:195,w:150,h:92,label:'Vehicle',sub:'Electric vehicle',icon:'vehicle'},
      {id:'cloud',x:550,y:48,w:166,h:84,label:'Software & cloud',sub:'OCPP · monitoring',icon:'cloud'}
    ];
    const byId = Object.fromEntries(nodes.map(n => [n.id,n]));
    const make = (tag, attrs={}) => {
      const el = document.createElementNS(NS,tag);
      Object.entries(attrs).forEach(([k,v])=>el.setAttribute(k,String(v)));
      return el;
    };
    const label = (parent,x,y,cls,value) => {
      const el=make('text',{x,y,class:cls,'text-anchor':'middle'});
      el.textContent=value; parent.appendChild(el);
    };
    const paths = {
      grid:['M-12 -9H12M-12 0H12M-12 9H12M-7 -13V13M7 -13V13'],
      cabinet:['M-10 -13H10V13H-10Z','M-5 -7H5M-5 -1H5M-5 5H5'],
      battery:['M-12 -8H12V10H-12Z','M-4 -12H4M-3 -3L2 1H-2L3 6'],
      charger:['M-8 -13H7V13H-8Z','M7 -7H11V6H7','M-3 -6L2 -1H-2L2 5'],
      vehicle:['M-13 5L-10 -5H8L13 5V10H-13Z','M-8 -5L-5 -10H6L9 -5','M-8 10A2 2 0 1 0 -8 6A2 2 0 1 0 -8 10','M8 10A2 2 0 1 0 8 6A2 2 0 1 0 8 10'],
      cloud:['M-12 5A6 6 0 0 1 -7 -4A8 8 0 0 1 8 -5A6 6 0 0 1 11 5Z']
    };
    const links = [
      ['grid','cabinet'],['cabinet','battery'],['battery','dispenser'],['dispenser','vehicle'],
      ['cloud','cabinet',true],['cloud','dispenser',true]
    ];
    links.forEach(([from,to,data])=>{
      const a=byId[from],b=byId[to],g=make('g',{class:`tc-link${data?' is-data':''}`,'data-from':from,'data-to':to});
      const d=data
        ? `M ${a.x} ${a.y+a.h/2} C ${a.x} ${a.y+a.h/2+28}, ${b.x} ${b.y-b.h/2-28}, ${b.x} ${b.y-b.h/2}`
        : `M ${a.x+a.w/2} ${a.y} H ${b.x-b.w/2}`;
      g.append(make('path',{d,class:'tc-link-base'}),make('path',{d,class:'tc-link-flow'}));
      svg.appendChild(g);
    });
    nodes.forEach(node=>{
      const selectable=parts.some(p=>p.id===node.id);
      const g=make('g',{class:'tc-node',transform:`translate(${node.x} ${node.y})`,'data-node':node.id});
      if(selectable){g.setAttribute('role','button');g.setAttribute('tabindex','0');g.setAttribute('aria-label',`Show ${node.label} details`);}
      g.appendChild(make('rect',{x:-node.w/2,y:-node.h/2,width:node.w,height:node.h,rx:2,class:'tc-node-box'}));
      const icon=make('g',{class:'tc-node-icon',transform:`translate(0 ${node.id==='cloud'?-4:-8})`});
      (paths[node.icon]||[]).forEach(d=>icon.appendChild(make('path',{d})));
      g.appendChild(icon);
      label(g,0,node.id==='cloud'?16:20,'tc-node-label',node.label);
      label(g,0,node.id==='cloud'?30:35,'tc-node-sub',node.sub);
      if(selectable){
        g.addEventListener('click',()=>select(node.id));
        g.addEventListener('keydown',e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();select(node.id);}});
      }
      svg.appendChild(g);
    });

    const renderPanel = part => {
      panel.replaceChildren();
      const inner=document.createElement('div'); inner.className='tc-panel-inner';
      const tag=document.createElement('p'); tag.className='tc-panel-tag mono-xs';
      const num=document.createElement('span'); num.textContent=part.n;
      tag.append(num,document.createTextNode(part.category || part.sub));
      const h=document.createElement('h3'); h.textContent=part.name;
      const p=document.createElement('p'); p.className='tc-panel-text'; p.textContent=part.desc;
      const dl=document.createElement('dl');
      part.specs.forEach(([k,v])=>{
        const div=document.createElement('div'),dt=document.createElement('dt'),dd=document.createElement('dd');
        dt.className='mono-xs';dt.textContent=k;dd.textContent=v;div.append(dt,dd);dl.appendChild(div);
      });
      inner.append(tag,h,p,dl); panel.appendChild(inner);
    };
    const select = (id,focus=false) => {
      const part=parts.find(p=>p.id===id); if(!part)return;
      tabs.querySelectorAll('[role="tab"]').forEach(btn=>{
        const active=btn.dataset.part===id;
        btn.setAttribute('aria-selected',String(active));btn.tabIndex=active?0:-1;
        if(active&&focus)btn.focus();
      });
      svg.querySelectorAll('.tc-node[role="button"]').forEach(node=>{
        const active=node.dataset.node===id;
        node.classList.toggle('is-active',active);node.setAttribute('aria-pressed',String(active));
      });
      svg.querySelectorAll('.tc-link').forEach(link=>{
        link.classList.toggle('is-active',link.dataset.from===id||link.dataset.to===id);
      });
      panel.setAttribute('aria-labelledby', `tc-tab-${id}`);
      renderPanel(part);
    };

    parts.forEach((part,index)=>{
      const btn=document.createElement('button');btn.type='button';btn.setAttribute('role','tab');
      btn.dataset.part=part.id;btn.id=`tc-tab-${part.id}`;btn.setAttribute('aria-controls','tcPanel');
      btn.setAttribute('aria-selected','false');btn.tabIndex=-1;
      const num=document.createElement('span');num.className='mono-xs';num.textContent=part.n;
      const name=document.createElement('span');name.textContent=part.name;btn.append(num,name);
      btn.addEventListener('click',()=>select(part.id));
      btn.addEventListener('keydown',e=>{
        let next=null;
        if(e.key==='ArrowRight'||e.key==='ArrowDown')next=(index+1)%parts.length;
        if(e.key==='ArrowLeft'||e.key==='ArrowUp')next=(index-1+parts.length)%parts.length;
        if(e.key==='Home')next=0;if(e.key==='End')next=parts.length-1;
        if(next!==null){e.preventDefault();select(parts[next].id,true);}
      });
      tabs.appendChild(btn);
    });
    panel.setAttribute('aria-labelledby','tc-tab-dispenser');
    select('dispenser');
  };
  init();
}

class AvovoltTechnologyInteraction extends Interaction {
  static selector = ".technology-page";

  start() {
    initAvovoltTechnology();
  }
}

registry.category("public.interactions").add(
  "theme_avovolt.technology",
  AvovoltTechnologyInteraction
);
