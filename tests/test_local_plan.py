"""Exercise the native model boundary with deterministic doubles, never a download."""
from pathlib import Path
import subprocess


def test_local_plan():
    source = Path("app/local-plan.js").read_text()
    assert source in Path("index.html").read_text()
    subprocess.run(["node", "-"], input="""
const NightOwl=require('./app/semantic'), db=require('./app/data/instant.json');
const assert=require('node:assert/strict');
""" + source + """
(async()=>{
  const q='mean checkout spend in Mumbai night week 12';
  const edit={phrase:'mean checkout spend',operation:'aov'};
  const plan={mode:'new',edits:[edit]};
  let closed=0;
  async function simulate(raw,current=q,previous=''){
    const api={create:async()=>({
      prompt:async(input,opts)=>{
        assert.deepEqual(JSON.parse(input),{previous,current});
        assert.ok(opts.responseConstraint.properties.edits);
        return raw;
      },destroy:()=>closed++
    })};
    return LocalPlan.suggest(db,current,previous,api,new AbortController().signal);
  }
  const first=await simulate(JSON.stringify(plan));
  assert.equal(first,'aov in mumbai night week 12');
  const next=await simulate(JSON.stringify({mode:'follow',edits:[
    {phrase:'one reporting cycle earlier',operation:'previous week'}
  ]}),'one reporting cycle earlier and Hyderabad',first);
  assert.equal(next,'aov in hyderabad night week 11');
  for(const bad of [{...plan,sql:'select'}, {...plan,edits:[edit,edit]},
    {mode:'clarify',edits:[]}, ...['Mumbai','night','week 12','mean checkout spend in Mumbai','missing']
      .map(phrase=>({...plan,edits:[{...edit,phrase}]})),
    {...plan,edits:[{...edit,operation:'arbitrary'}]}])
    assert.equal(await simulate(JSON.stringify(bad)),null);
  assert.equal(await simulate('broken'),null);
  assert.ok(closed>=10);
  for(const [question,expected] of [
    ['What did an average night basket set us back in Hyderabad during week 14?', '₹487.07'],
    ['What share of night GMV in Gurugram went to refunds in week 15?', '3.78%'],
    ['How much did the delivery fee holiday change orders per user in the closing fortnight?', '3.7%'],
    ['move back three weeks and change to Hyderabad','₹-50.45']
  ])assert.ok(NightOwl.turn(db,question,'Show night contribution per order in Mumbai in week 14').text.includes(expected));
})();
""", text=True, check=True)


def test_review_and_fallback():
    page = Path("index.html").read_text()
    handler = page[page.index("let priorQuestion="):page.index("el('clearContext').onclick=")]
    subprocess.run(["node", "-"], input="""
const assert=require('node:assert/strict');
const elements={};
const el=id=>elements[id]??={replaceChildren(){delete this.child},append(child){this.child=child}};
const document={createElement(){return {}}};
const question={value:'current',addEventListener(){}};
let ran=null, fallback=0;
const submitQuestion=q=>{ran=q},draft={click(){fallback++}},instantData={};
const LocalPlan={suggest:async(db,q,prev)=>prev+' '+q};
globalThis.LanguageModel={availability:async()=>'available'};
""" + handler + """
(async()=>{
  priorQuestion='base';
  await el('localPlan').onclick();
  assert.equal(ran,null);
  el('localStatus').child.onclick();
  assert.equal(ran,'base current');
  await el('localPlan').onclick();
  question.value='changed';
  el('localStatus').child.onclick();
  assert.equal(ran,'base current');
  delete globalThis.LanguageModel;
  await el('localPlan').onclick();
  assert.equal(fallback,1);
})();
""", text=True, check=True)
