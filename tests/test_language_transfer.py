"""Development probes frozen after evaluating the two phrase interpreters."""
import ast
from pathlib import Path

import language

cases={
'late':'missed the agreed eta|arrived later than the promised time|went past their sla|delivered outside the agreed window|ran past their deadline|overshot their promised time|failed to meet their eta|arrived behind schedule',
'on-time':'kept the agreed promise|met their promised eta|arrived inside the agreed window|made their deadline|delivered within their sla|arrived no later than the promised time|on or before their promised deadline|arrived by the agreed deadline',
'refunded':'had their money reimbursed|received their money back|got a reimbursement|issued refunds|had the payment refunded|received their refund|had money given back|got a refund issued',
'discounted':'had a markdown applied|received a reduced price|had a price reduction applied|had the price reduced|had discounts applied|got a markdown|sold at reduced price|received discounts',
'aov':'mean gross basket value|average transaction amount|mean purchase value|average ticket value',
'gmv':'gross value of purchases|total gross basket value|total transaction value|gross ticket value',
'margin per order':'unit order margin|profit per purchase|margin on each delivery|average profit per delivery',
'repeat rate':'repeat buying percentage|repeat purchase percentage|returning buyer rate percentage|repeat shopper buying rate',
'unknown':'late with a price cut|before the agreed deadline|received only a partial refund|failed to get a discount|repeat buyer spend|total profit per purchase|average order margin|gross margin per delivery|had a refund and a discount|after the refund|no discount applied|met the deadline with a refund'}


def test_phrase_transfer():
    # Inspect seed literals without importing the optional PyTorch stack.
    tree = ast.parse((Path(__file__).parents[1]/"src/zippto/train_language.py").read_text())
    seeds = {phrase for node in tree.body if isinstance(node,ast.Assign)
             and isinstance(node.value,ast.Dict)
             for phrases in ast.literal_eval(node.value).values() for phrase in phrases.split("|")}
    correct = 0
    for label, phrases in cases.items():
        for phrase in phrases.split("|"):
            assert phrase not in seeds
            outcome = label in {"late","on-time","refunded","discounted"}
            if label=="unknown":
                outcome = not set(phrase.split()).intersection({"total","average","gross","repeat"})
            prediction = language.predict_slot(phrase,outcome)
            if prediction:
                assert prediction[0]==label and label!="unknown", (phrase,prediction)
                correct += 1
    assert correct >= 44
