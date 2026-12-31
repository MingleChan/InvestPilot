import React, { useEffect, useRef, useState, type ReactNode } from 'react';
import { applyAppearance, toggleAppearance, useTheme } from './theme';
import { type Workspace } from './routes';
import './system.css';

export const workspaces: readonly [Workspace, string][] = [
  ['assets','我的资产'], ['research','股票研究'], ['funds','基金研究'], ['monitor','监控简报'],
  ['lab','证据研究'], ['strategies','策略回测'], ['review','决策复盘'], ['data','数据工作台'],
];
type Area = Workspace | 'demo';
function Mark() {
  return <svg width="30" height="30" viewBox="0 0 32 32" fill="none" aria-hidden="true">
    <rect width="32" height="32" rx="6" fill="currentColor"/>
    <path d="M8 23V12m5 11V8m5 15v-8m5 8V10" stroke="var(--ip-mark-line)" strokeWidth="2.1"/>
  </svg>;
}
function ThemeIcon({dark}:{dark:boolean}) {
  return <svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.6" aria-hidden="true">
    {dark ? <><circle cx="12" cy="12" r="4"/><path d="M12 1v3m0 16v3M1 12h3m16 0h3M4 4l2 2m12 12 2 2M20 4l-2 2M6 18l-2 2"/></> : <path d="M20 15.4A8.2 8.2 0 0 1 8.6 4 8.7 8.7 0 1 0 20 15.4Z"/>}
  </svg>;
}
/** One navigation registry, one responsive layout. No API or business state in this layer. */
export function WorkspaceShell({active, children}:{active:Area,children:ReactNode}) {
  const [open,setOpen]=useState(false), holder=useRef<HTMLDivElement>(null), trigger=useRef<HTMLButtonElement>(null);
  const theme=useTheme(), demo=active==='demo', hosted=location.protocol!=='file:';
  const label=demo?'虚构演示':workspaces.find(([id])=>id===active)![1];
  useEffect(()=>{applyAppearance();},[]);
  useEffect(()=>{
    if(!open)return;
    const close=(event:PointerEvent)=>{if(holder.current && !holder.current.contains(event.target as Node))setOpen(false)};
    function key(event:KeyboardEvent){if(event.key==='Escape'){setOpen(false);trigger.current?.focus();}}
    const width=matchMedia('(max-width:760px)');
    function resize(){if(!width.matches)setOpen(false);}
    document.addEventListener('pointerdown',close);document.addEventListener('keydown',key);width.addEventListener('change',resize);
    return()=>{document.removeEventListener('pointerdown',close);document.removeEventListener('keydown',key);width.removeEventListener('change',resize)};
  },[open]);
  return <div className="ip-shell" data-workspace={active}>
    <a className="ip-skip" href="#ip-content" onClick={event=>{event.preventDefault();document.getElementById('ip-content')?.focus()}}>跳至正文</a>
    <div className="ip-chrome" role="banner" ref={holder} onBlur={e=>{if(open && e.relatedTarget && !e.currentTarget.contains(e.relatedTarget as Node))setOpen(false)}}>
      <div className="ip-mast"><div className="ip-mast-inner">
        <div className="ip-wordmark"><Mark/><span>InvestPilot</span><span className="ip-product">投资研究台</span></div>
        <div className="ip-utils">
          {demo ? <><span className="ip-sample" aria-current="page">虚构演示</span>{hosted && <a className="ip-return" aria-label="打开数据工作台" href="/data">返回工作台</a>}</>
            : <><span className="ip-private"><i/>本机工作区</span><a className="ip-demo-link" aria-label="进入虚构演示" href="/">演示</a></>}
          <button className="ip-theme" type="button" aria-label={theme==='dark'?'切换浅色主题':'切换深色主题'} onClick={toggleAppearance}><ThemeIcon dark={theme==='dark'}/><span>{theme==='dark'?'浅色':'深色'}</span></button>
        </div>
      </div></div>
      {hosted && <div className="ip-nav-band">
        <div className="ip-nav-inner"><button ref={trigger} type="button" className="ip-nav-trigger" aria-controls="ip-global-nav" aria-expanded={open} onClick={()=>setOpen(x=>!x)}>
          <span className="ip-menu-label">工作区</span><strong>{label}</strong><span className="ip-menu-caption">{open?'收起导航':'切换工作区'}</span><svg width="13" height="13" viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="1.7" aria-hidden="true"><path d="m3 6 5 5 5-5"/></svg>
        </button><nav aria-label="工作区" id="ip-global-nav" className={'ip-global'+(open?' is-open':'')}>
          {workspaces.map(([id,name])=><a key={id} href={'/'+id} aria-current={active===id?'page':undefined}>{name}</a>)}
        </nav></div>
      </div>}
    </div>
    <main id="ip-content" tabIndex={-1} className="ip-main">{children}</main>
  </div>;
}
export function PageHeading({title,description,children}:{title:string,description?:string,children?:ReactNode}) {
  return <div className="ip-heading"><div><h1>{title}</h1>{description && <p>{description}</p>}</div>{children && <div className="ip-heading-extra">{children}</div>}</div>;
}
export function SectionTabs({label,items,current,onSelect}:{label:string,items:readonly (readonly string[])[],current:string,onSelect:(v:string)=>void}) {
  return <nav aria-label={label} className="ip-tabs">
    {items.map(([id,name,detail])=><button type="button" key={id} aria-current={current===id?'page':undefined} title={detail} onClick={()=>onSelect(id)}>{name}</button>)}
  </nav>;
}
