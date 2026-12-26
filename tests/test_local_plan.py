"""Exercise the native model boundary with deterministic doubles, never a download."""
from pathlib import Path
import subprocess


def test_local_plan():
    source = Path("app/local-plan.js").read_text()
    assert source in Path(".github/fixtures/browser.html").read_text()
    subprocess.run(["node", "-"], input="""
const NightOwl=require('./app/semantic'), db=require('./app/data/instant.json');
const assert=require('node:assert/strict');
""" + source + """
(async()=>{
  const q='mean checkout spend in Mumbai night week 12';
  let closed=0;
  async function simulate(raw,current=q,previous=''){
    const api={create:async()=>({
      prompt:async(input,opts)=>{
        assert.equal(JSON.parse(input).question,NightOwl.resolve(previous,current));
        assert.ok(opts.responseConstraint.test('A'));
        return raw;
      },destroy:()=>closed++
    })};
    return LocalPlan.suggest(db,current,previous,api,new AbortController().signal);
  }
  assert.equal(await simulate('A'),q);
  for(const wrong of ['B','C','D','E','F','G','H','X','AA','constructor',''])assert.equal(await simulate(wrong),null);
  assert.equal(await simulate('A','move back three weeks and change to Hyderabad',q),'mean checkout spend in hyderabad night week 9');
  const tally=await simulate('B','tally of purchases in Hyderabad night week 10');
  assert.equal(NightOwl.run(db,tally).metric,'orders');
  assert.ok(tally.includes('Hyderabad')&&tally.includes('night')&&tally.includes('week 10'));
  assert.equal(await simulate('B','mean checkout spend in Mumbai'),null);
  for(const [suffix,scope] of [[' excluding control','free delivery'],[' without refunds','not refunded']]){
    const scoped='tally of purchases in Mumbai week 13'+suffix;
    assert.equal(await simulate('B',scoped),scoped);
    assert.ok(NightOwl.run(db,scoped).detail.includes(scope));
  }
  for(const suffix of [' under 300',' in Delhi',' and week 14',' with a wallet'])
    assert.equal(await simulate('B','tally of purchases in Mumbai week 13'+suffix),null);
  for(const [label,query] of Object.entries({A:'aov',B:'orders',C:'gmv',D:'net gmv',E:'margin per order',F:'refund rate',G:'repeat rate',H:'on time rate'})){
    for(const id of 'ABCDEFGH')assert.equal(await simulate(id,query),label===id?query:null);
  }
  assert.equal(await simulate('H','percentage of late orders'),null);
  assert.ok(closed>80);
  for(const [question,expected] of [
    ['For the holdout in Gurugram, show night AOV for week 9','₹453.04'],
    ['Which city had the thinnest overnight contribution per order in week 15?','Hyderabad · ₹-53.61'],
    ['What slice of Hyderabad’s overnight sales went back into customers’ pockets in week 12?', 'refunds or discounts'],
    ['mean checkout spend in Mumbai','₹557.89'],
    ['What did an average night basket set us back in Hyderabad during week 14?', '₹487.07'],
    ['What share of night GMV in Gurugram went to refunds in week 15?', '3.78%'],
    ['How much did the delivery fee holiday change orders per user in the closing fortnight?', '3.7%'],
    ['move back three weeks and change to Hyderabad','₹-50.45']
  ])assert.ok(NightOwl.turn(db,question,'Show night contribution per order in Mumbai in week 14').text.includes(expected));
})();
""", text=True, check=True)


def test_review_and_fallback():
    page = Path(".github/fixtures/browser.html").read_text()
    handler = page[page.index("let priorQuestion="):page.index("el('clearContext').onclick=")]
    subprocess.run(["node", "-"], input="""
const assert=require('node:assert/strict');
const elements={};
const el=id=>elements[id]??={replaceChildren(){delete this.child},append(child){this.child=child}};
const document={createElement(){return {}}};
const question={value:'current',addEventListener(){}};
let ran=null, fallback=0;
const submitQuestion=q=>{ran=q},draft={click(){fallback++}},instantData={};
const NightOwl={run:()=>({detail:'scope'}),turn:()=>({ok:false})};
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


def test_dashboard_release_is_idempotent():
    import pytest
    from zippto.release import render_readout
    page = Path(".github/fixtures/browser.html").read_text()
    assert render_readout(render_readout(page)) == page
    for broken in [page + "<h3>Forecast for", page.replace("<!-- END READOUT -->", "")]:
        with pytest.raises(ValueError):
            render_readout(broken)
