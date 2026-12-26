// Browser port of app/language.py. Only the pinned public checkpoint is read.
const labels=['unknown','late','on-time','discounted','refunded','aov','gmv','margin per order','repeat rate'];
const digest='cc253c09cbd9cb0367654eca999914b89e03910e4bf1c9bf69eb84dd367f1dfc';
async function decode(buffer){
  const hash=new Uint8Array(await crypto.subtle.digest('SHA-256',buffer));
  if(Array.from(hash,b=>b.toString(16).padStart(2,'0')).join('')!==digest)throw Error('Unexpected model');
  const zip=new DataView(buffer),decoder=new TextDecoder(),weights={};
  const u32=i=>zip.getUint32(i,true),u16=i=>zip.getUint16(i,true);
  // ZIP central directory supplies sizes even with ZIP64 local headers.
  let cursor=u32(buffer.byteLength-6),vocab;
  while(u32(cursor)===0x02014b50){
    const offset=u32(cursor+42),start=offset+30+u16(offset+26)+u16(offset+28);
    const name=decoder.decode(buffer.slice(cursor+46,cursor+46+u16(cursor+28))).slice(0,-4);
    const data=new Blob([buffer.slice(start,start+u32(cursor+20))]);
    const raw=await new Response(data.stream().pipeThrough(new DecompressionStream('deflate-raw'))).arrayBuffer();
    const pos=10+new DataView(raw).getUint16(8,true);
    if(name==='tokens'){
      const chars=new Uint32Array(raw,pos);
      vocab=new Map();
      for(let i=0;i<chars.length;i+=12)vocab.set(String.fromCodePoint(...chars.slice(i,i+12)).replace(/\0/g,''),i/12);
    }else{
      const half=new Uint16Array(raw,pos);
      weights[name]=Float32Array.from(half,b=>{
        const e=b>>10&31;
        return (b&32768?-1:1)*((b&1023)/1024+(e?1:0))*2**(Math.max(e,1)-15);
      });
    }
    cursor+=46+u16(cursor+28)+u16(cursor+30)+u16(cursor+32);
  }
  return {weights,vocab};
}
function classify({weights:w,vocab},phrase){
  const ids=[vocab.get('[CLS]')];
  for(let word of phrase.toLowerCase().match(/[a-z]+|[0-9]+|[^\w\s]/g)||[]){
    while(word){
      let n=word.length;
      while(n&&!vocab.has(word.slice(0,n)))n--;
      if(n<=(word.startsWith('##')?2:0))return ['unknown',0];
      ids.push(vocab.get(word.slice(0,n)));
      word=n<word.length?'##'+word.slice(n):'';
    }
  }
  if(ids.length<2||ids.length>=24)return ['unknown',0];
  ids.push(vocab.get('[SEP]'));
  const dot=(a,b,offset=0,start=0,len=a.length)=>{
    let s=0;
    for(let j=start;j<start+len;j++)s+=a[j]*b[j+offset];
    return s;
  };
  const dense=(x,k)=>x.map(r=>w[k+'.bias'].map((v,i)=>v+dot(r,w[k+'.weight'],i*r.length)));
  const norm=(x,k)=>x.map(r=>{
    const avg=r.reduce((s,v)=>s+v,0)/r.length,c=r.map(v=>v-avg);
    const sd=Math.sqrt(dot(c,c)/r.length+1e-12);
    return c.map((v,i)=>v/sd*w[k+'.weight'][i]+w[k+'.bias'][i]);
  });
  function softmax(x){
    const m=Math.max(...x),a=x.map(v=>Math.exp(v-m)),s=a.reduce((a,b)=>a+b,0);
    return a.map(v=>v/s);
  }
  const add=(x,y)=>x.map((r,i)=>r.map((v,j)=>v+y[i][j]));
  let x=norm(ids.map((id,i)=>Float32Array.from({length:128},(_,j)=>
    w['embeddings.word_embeddings.weight'][id*128+j]+w['embeddings.position_embeddings.weight'][i*128+j]+
    w['embeddings.token_type_embeddings.weight'][j])),'embeddings.LayerNorm');
  for(let layer=0;layer<2;layer++){
    const p='encoder.layer.'+layer+'.';
    const [q,k,v]=['query','key','value'].map(n=>dense(x,p+'attention.self.'+n));
    const attended=q.map(r=>{
      const out=new Float32Array(128);
      for(const h of [0,64]){
        const a=softmax(k.map(row=>dot(r,row,0,h,64)/8));
        for(let j=h;j<h+64;j++)for(let i=0;i<a.length;i++)out[j]+=a[i]*v[i][j];
      }
      return out;
    });
    x=norm(add(x,dense(attended,p+'attention.output.dense')),p+'attention.output.LayerNorm');
    const hidden=dense(x,p+'intermediate.dense').map(r=>r.map(z=>.5*z*(1+Math.tanh(.79788456*(z+.044715*z**3)))));
    x=norm(add(x,dense(hidden,p+'output.dense')),p+'output.LayerNorm');
  }
  const prob=softmax(dense([x[0]],'classifier')[0]),score=Math.max(...prob);
  return [labels[prob.indexOf(score)],score];
}
if(typeof module!=='undefined')module.exports={decode,classify};
else{
  let model;
  self.onmessage=async ({data:{phrase}})=>{
    try{
      const url=new URL('model/intent.bin',self.location.href);
      url.search=self.location.search;
      model??=await decode(await (await fetch(url)).arrayBuffer());
      const [metric,score]=classify(model,phrase);
      self.postMessage({plan:score>=.90?{metric}:null});
    }catch{self.postMessage({failed:true})}
  };
}
