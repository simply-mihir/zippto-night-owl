"""Compare the public worker to the independent NumPy implementation."""
import json
import subprocess
from pathlib import Path

import pytest

import language

ROOT = Path(__file__).resolve().parents[1]


def test_browser_encoder_parity():
    phrases = ["late", "on time", "average purchase amount", "gross order value",
               "margin on each delivery", "returning buyer rate", "mean ticket size",
               "had a discount", "refunded", "unknown district", "average " * 25]
    script = """
      const fs=require('fs'),api=require('./app/planner.js');
      const archive=fs.readFileSync('app/model/intent.bin');
      const phrases=JSON.parse(fs.readFileSync(0,'utf8'));
      (async()=>{
        const model=await api.decode(Uint8Array.from(archive).buffer);
        console.log(JSON.stringify(phrases.map(p=>api.classify(model,p))));
        archive[42]^=1;
        await require('node:assert/strict').rejects(api.decode(Uint8Array.from(archive).buffer));
      })();
    """
    result = subprocess.check_output(["node", "-e", script], input=json.dumps(phrases),
                                     text=True, cwd=ROOT)
    for phrase, (label, score) in zip(phrases, json.loads(result), strict=True):
        expected, confidence = language.classify(phrase)
        assert label == expected, phrase
        assert score == pytest.approx(confidence, abs=1e-5), phrase


def test_reject_lossy_drafts():
    subprocess.run(["node","-e","""
      const m=require('./app/semantic'),db=require('./app/data/instant.json');
      const assert=require('node:assert/strict');
      for(const q of ['How many orders were on time?', 'What was the AOV in Delhi?',
          'Count orders from new buyers in Mumbai','GMV for cancelled orders',
          'How many orders over ₹720?', 'Count orders in Mumbai excluding repeat buyers',
          'Average order value in Pune', 'Profit on each delivery on Friday']){
        assert.equal(m.grounded(db,q,{metric:'aov'}),null,q);
      }
      assert.equal(m.grounded(db,'Count night orders in Mumbai excluding control'),
                   'count Mumbai treatment night orders');
      const q='Profit on each delivery in Mumbai in week 11';
      assert.equal(m.grounded(db,q,{metric:'gmv'}),null);
      assert.equal(m.grounded(db,q,{metric:'margin per order'}),'Mumbai margin per order in week 11');
    """],cwd=ROOT,check=True)
