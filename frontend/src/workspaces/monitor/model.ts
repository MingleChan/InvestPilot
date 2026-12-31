import { apiBase } from '../../shared/routes';
export type Obj=Record<string,any>;
export interface Watch {id:string;instrument:string;kind:string;level?:string;threshold?:number;hysteresis?:number;cooldown_minutes?:number}
export interface Settings {enabled:boolean;local_notifications:boolean;quiet_start:string;quiet_end:string}
export interface Event {id:string;instrument:string;kind:string;level:string;title:string;detail:any;evidence:any;created_at:string;state:string;snooze_until?:string|null;delivery?:any}
export interface State {token:string;settings:Settings;watches:Watch[];events:Event[];runs:Obj[];schedule:Obj[];channel_states:Obj[];scheduler_alive?:boolean;receipts?:Obj[];}
export async function api<T>(route:string,token?:string,body?:Obj):Promise<T>{const r=await fetch(apiBase('monitor')+route,body?{method:'POST',headers:{'Content-Type':'application/json','X-InvestPilot-Token':token||''},body:JSON.stringify(body),cache:'no-store'}:{cache:'no-store'});let x;try{x=await r.json()}catch{throw Error('本地服务版本不匹配，请使用新版启动脚本。')}if(!r.ok)throw Error(x.error||'本机请求失败');return x}
export const levels:Record<string,string>={urgent:'紧急',important:'重要',watch:'关注',normal:'普通',info:'信息'};
export const states:Record<string,string>={unread:'未读',read:'已读',ignored:'已忽略',snoozed:'稍后'};
const words={...levels,...states,price_above:'达到上方价格',price_below:'达到下方价格',evidence:'公告、风险与数据变更',instrument:'标的',version:'证据版本',source_ref:'来源出处',source:'来源',available_at:'可得时刻',first_seen:'首次入库',date:'业务日',at:'执行时刻',job:'检查任务',status:'状态',kind:'类型',state:'状态',detail:'说明',id:'标识',value:'观测值',threshold:'条件值',level:'级别',created_at:'本地生成时刻',calendar:'日历要求',provider:'数据源',as_of:'截面',stale:'过期数据',blocked:'未执行',skipped:'跳过',ok:'已检查',error:'失败',success:'成功',unknown:'未知',pending:'待处理',disabled:'已关闭',unconfigured:'未配置',local:'本地',muted:'静默',bark:'Bark',web_push:'Web Push',wecom:'企业微信',configured:'应用内已配置',complete:'已完成本地检查',failed:'失败',daily:'每日',trading:'仅交易日',weekly:'每周',monthly:'每月',quiet:'静默时段',silent:'信息级静默',digest:'汇总简报',merged:'合并',dismissed:'已处理',suppressed:'已抑制',queued:'待处理'};
export const label=(x:string)=>(words as Record<string,string>)[x]||x;
export function when(x:any){if(!x)return '—';let d=new Date(x);return Number.isFinite(+d)?new Intl.DateTimeFormat('zh-CN',{timeZone:'Asia/Shanghai',dateStyle:'short',timeStyle:'short',hour12:false}).format(d):String(x)}
