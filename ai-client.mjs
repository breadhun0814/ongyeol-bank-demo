export const MODEL='Qwen2.5-1.5B-Instruct-q4f16_1-MLC';
let worker=null,engine=null,epoch=0,sdk=null;
const runtime=async()=>sdk||(sdk=await import('./vendor/webllm.js'));
export async function compatibility(){
 if(!window.isSecureContext)return {ok:false,text:'HTTPS 또는 localhost에서 열어 주세요. 기본 시연은 계속 사용할 수 있습니다.'};
 if(!navigator.gpu)return {ok:false,text:'이 브라우저는 WebGPU를 제공하지 않습니다. 지원되는 최신 Chrome/Edge 등에서 사용하거나 기본 시연을 계속 사용하세요.'};
 try{const adapter=await navigator.gpu.requestAdapter();if(!adapter)return {ok:false,text:'사용 가능한 WebGPU 장치를 찾지 못했습니다. 기본 시연을 계속 사용할 수 있습니다.'};
  if(!adapter.features.has('shader-f16'))return {ok:false,text:'이 경량 모델에 필요한 GPU 기능을 사용할 수 없습니다. 기본 시연을 이용해 주세요.'};
  return {ok:true,text:'WebGPU 기본 조건을 확인했습니다. 실제 사용 가능 여부는 모델을 불러올 때 확정됩니다.'};
 }catch{return {ok:false,text:'GPU 호환성을 확인하지 못했습니다. 기본 시연을 계속 사용할 수 있습니다.'};}
}
export function stop(){epoch++;try{engine?.interruptGenerate();}catch{}worker?.terminate();worker=null;engine=null;}
export async function load(progress){
 stop();const id=epoch;const check=await compatibility();if(!check.ok)throw new Error(check.text);
 const lib=await runtime();if(id!==epoch)throw new Error('중지됨');
 const ownWorker=new Worker(new URL('./ai-worker.mjs',import.meta.url),{type:'module'});worker=ownWorker;
 try{
  const result=await lib.CreateWebWorkerMLCEngine(ownWorker,MODEL,{initProgressCallback:p=>{if(id===epoch)progress(Math.min(1,Math.max(0,p.progress||0)));}},{context_window_size:2048});
  if(id!==epoch){ownWorker.terminate();throw new Error('중지됨');}engine=result;return true;
 }catch(error){if(id===epoch)stop();throw error;}
}
export async function answer(question,facts,onText,comparison=false){
 if(!engine)throw new Error('AI 모델이 준비되지 않았습니다.');
 const id=epoch;
 const stream=await engine.chat.completions.create({messages:[
  {role:'system',content:'You explain the Ongyeol Bank portfolio demo. Reply only in natural Korean, at most two short sentences. Use only the provided facts. Everything is synthetic. Never claim to execute transactions. Never ask for real credentials or account data. Say when you do not know. Do not invent banks or product names. Facts:\n'+facts},
  {role:'user',content:comparison?'조건 표는 화면에 있습니다. 보관할 기간을 정한 뒤 상품을 골라야 하는 이유를 짧게 설명하고, 원하는 기간을 물어봐 주세요.':question.slice(0,500)}],temperature:0,max_tokens:180,stream:true});
 let text='';for await(const chunk of stream){if(id!==epoch)throw new Error('중지됨');text+=chunk.choices[0]?.delta?.content||'';if(!comparison)onText(text);}
 if(!text.trim())throw new Error('빈 AI 응답');
 if(comparison){const numbers=s=>[...s.matchAll(/\d[\d,]*(?:\.\d+)?/g)].map(m=>Number(m[0].replaceAll(',','')));const allowed=new Set([...numbers(facts),1,2,3]);if(numbers(text).some(n=>!allowed.has(n)))throw new Error('Unsupported numeric condition rejected');}
 if(comparison)onText(text);return text;
}
export function interrupt(){try{engine?.interruptGenerate();}catch{}}
export async function clearCache(){stop();const lib=await runtime();await lib.deleteModelAllInfoInCache(MODEL);}
