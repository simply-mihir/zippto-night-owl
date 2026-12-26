// Only the question and the public vocabulary enter this worker.
let generator;
self.onmessage=async ({data:{question,schema}})=>{
  try{
    if(!generator){
      const {pipeline,env}=await import('https://cdn.jsdelivr.net/npm/@huggingface/transformers@3.8.1/dist/transformers.min.js');
      env.allowLocalModels=false;
      env.backends.onnx.wasm.numThreads=1;
      let last=-1;
      generator=await pipeline('text-generation','onnx-community/Qwen2.5-0.5B-Instruct',{
        revision:'22942cb7d7ba4cc81bb4673549ca4d4614469b5e',device:'wasm',dtype:'q4',
        progress_callback:({status,loaded,file})=>{
          if(status!=='progress'||!file?.endsWith('.onnx'))return;
          const mb=Math.floor(loaded/1e6);
          if(mb>last){last=mb;self.postMessage({progress:mb})}
        }
      });
    }
    self.postMessage({generating:true});
    const system='Translate one grocery analytics request into a JSON object. Use only these fields and exact values: '+JSON.stringify(schema)+
      '. Omit unspecified fields. Never answer with numbers or SQL. If unsupported return {}.';
    const messages=[{role:'system',content:system},
      {role:'user',content:'Typical basket spend overnight in Bombay in week 13?'},
      {role:'assistant',content:'{"metric":"aov","city":"Mumbai","period":"night","week":13}'},
      {role:'user',content:'Break out profit per delivery across markets'},
      {role:'assistant',content:'{"metric":"margin per order","by":"city"}'},
      {role:'user',content:question}];
    const [output]=await generator(messages,{max_new_tokens:90,do_sample:false,return_full_text:false});
    const text=output.generated_text;
    const plan=JSON.parse((typeof text==='string'?text:text.at(-1).content).trim().replace(/^```(?:json)?\s*|\s*```$/g,''));
    self.postMessage({plan});
  }catch{self.postMessage({failed:true})}
};
