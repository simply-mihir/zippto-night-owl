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
    const system='Classify the grocery question. Reply with one label only: '+schema.metric.join(', ')+
      ', unknown. AOV is average basket spend. GMV is gross sales. Use unknown for unsupported measures.';
    const [output]=await generator([{role:'system',content:system},{role:'user',content:question}],
      {max_new_tokens:8,do_sample:false,return_full_text:false});
    const text=output.generated_text;
    const metric=(typeof text==='string'?text:text.at(-1).content).trim().toLowerCase().replace(/[.]+$/,'');
    const plan={metric};
    self.postMessage({plan});
  }catch{self.postMessage({failed:true})}
};
