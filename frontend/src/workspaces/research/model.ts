import { apiBase } from '../../shared/routes';
export type Metric={key:string;label:string;unit:string;lo?:number|null;hi?:number|null};
export type Instrument={instrument:string;name:string;industry:string};
export type Dimension={key:string;label:string;weight:number;metric:string;low:number;high:number;score?:number|null;reason?:string};
export type Method={id:string;label:string;parameters:{key:string;label:string;unit:string;defaults:number[]}[]};
export type Catalog={token:string;metrics:Metric[];instruments:Instrument[];dimensions:Dimension[];templates:{id:string;label:string;formula:string}[];methods:Method[];today:string};
export type Fact={key:string;value:number;unit:string;date:string;available_at:string;source:string;source_ref:string;basis:string};
export type Scores={quality:number|null;price:number|null;confidence:number|null;dimensions:Dimension[]};
export type Note={thesis:string;watch:string;exit:string};
export type Bar={date:string;open:number;high:number;low:number;close:number;volume:number};
export type Detail=Instrument&{as_of:string;business:string;moat:string;metrics:Record<string,Fact>;history:Fact[];announcements:{title:string;date:string;source:string;source_ref:string;available_at:string}[];scores:Scores;peers:{instrument:string;name:string;pe:number|null}[];technical:{bars:Bar[];ma20:number|null;ma60:number|null};plan:Note;warnings:string[]};
export type Screen={rows:(Instrument&{match:boolean|null;reasons:{metric:string;op:string;threshold:number;value:number|null;unit:string;match:boolean|null;evidence?:Fact|null}[];scores:Scores})[];as_of:string;normalized:string};
export type Price={method:string;applicable:boolean;reason:string;scenarios:{label:string;value:number|null;assumptions:unknown;sensitivity:unknown;invalid_if:unknown}[];inputs:Fact[];version?:number|string};
export function display(x:unknown):string{if(x===null||x===undefined||x==='')return '缺少证据';if(typeof x==='number')return Number.isFinite(x)?new Intl.NumberFormat('zh-CN',{maximumFractionDigits:4}).format(x):'不可计算';if(typeof x==='string')return x;if(typeof x==='boolean')return x?'是':'否';if(Array.isArray(x))return x.map(display).join('；')||'无';if(typeof x==='object')return Object.entries(x).map(([k,v])=>k+'：'+display(v)).join('；');return String(x)}
export const tabs=['综合评价','企业分析','财务分析','估值分析','行业分析','技术分析','新闻公告','投资计划'];
export async function api<T>(path:string,body?:unknown,token=''):Promise<T>{const r=await fetch(apiBase('research')+path,body===undefined?{cache:'no-store'}:{method:'POST',headers:{'Content-Type':'application/json','X-InvestPilot-Token':token},body:JSON.stringify(body)});let d;try{d=await r.json()}catch{throw Error('本地服务没有返回可读结果，请确认使用本版启动器。')}if(!r.ok||d.error)throw Error(typeof d.error==='string'?d.error:d.message||'请求未完成，请检查输入。');return d}
export function download(name:string,body:string){const u=URL.createObjectURL(new Blob([body],{type:'application/json;charset=utf-8'}));const a=document.createElement('a');a.href=u;a.download=name;a.click();setTimeout(()=>URL.revokeObjectURL(u),2500)}

export function timeLabel(s?:string){if(!s)return '未知';const t=new Date(s);return Number.isFinite(t.valueOf())?new Intl.DateTimeFormat('zh-CN',{timeZone:'Asia/Shanghai',year:'numeric',month:'2-digit',day:'2-digit',hour:'2-digit',minute:'2-digit',second:'2-digit',hour12:false}).format(t)+'（北京时间）':s}
export function humanFormula(rule:string,c:Catalog){return rule.replace(/([A-Z][A-Z0-9_]+)\s*(>=|<=|!=|>|<|=)\s*(-?[0-9.]+)/g,(_,k,o,v)=>{const m=c.metrics.find(i=>i.key===k);return (m?.label||k)+' '+({'>':'高于','<':'低于','>=':'至少','<=':'至多','=':'等于','!=':'不等于'} as Record<string,string>)[o]+' '+v+(m?.unit||'')}).replace(/\bAND\b/g,' 且 ').replace(/\bOR\b/g,' 或 ')}
