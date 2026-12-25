"""Offline fine-tuning. See app/model/README.md. No event or customer data."""
import hashlib
from pathlib import Path
import sys
import random

import numpy as np
from safetensors.torch import load_file
import torch

from language import forward, tokenize, MODEL, LABELS, LIMIT

# Phrases describe one slot. Time, location, group and quantities are separate slots.
SEEDS = {
    "late": "late|delayed|missed the promise|missed the promised time|arrived late|arrived after the deadline|were behind schedule|exceeded the promised minutes|took longer than promised|missed the promised deadline|breached the delivery promise|arrived past the promised time|failed to meet the promise|overdue|ran late|past the deadline|delivered too late|missed their delivery target|beyond the promised time",
    "on-time": "on time|on schedule|within the promise|met the promise|met the deadline|met the promised time|kept the delivery promise|arrived on time|delivered within the promised time|within the promised minutes|arrived within the deadline|met their delivery target|arrived as promised|on or before the deadline|punctual|met the promised deadline|within the agreed time|delivered as promised",
    "refunded": "refunded|got a refund|received a refund|had a refund|money was returned|were reimbursed|with a refund|had money refunded|with money back|issued a refund|had a reimbursement|received money back|were given a refund|with refunds|had refunds|involved a refund|reimbursed|with an issued refund",
    "discounted": "discounted|got a discount|had a discount|received a discount|sold at a discount|with discounts|with a discount|at a reduced price|had a price cut|price was reduced|included a discount|received a price reduction|had discounts|had a price reduction|with a reduced price|given a discount|at discounted prices|sold below full price",
    "aov": "average order value|average basket size|mean purchase amount|mean value per order|average spend per order|mean basket value|average ticket size|average amount per order|average transaction value|average order amount|mean order size|average gross value per order|average basket value|mean ticket size|average purchase value|average value of an order|mean order value",
    "gmv": "gross merchandise value|gross sales|gross order value|total merchandise value|total basket value|gross merchandise sales|total gross sales|value of orders|total order value|total purchase value|gross value of orders|gross merchandise volume|gross sales value|total sales|total gross merchandise value|total value of orders|gross transaction value",
    "margin per order": "profit per order|unit margin|contribution per delivery|margin per purchase|unit contribution|earnings per delivery|average profit per order|contribution per order|order contribution margin|profit on each order|average contribution per order|unit contribution margin|margin on each order|margin per delivery|profit per delivery|contribution margin per transaction",
    "repeat rate": "repeat purchase rate|repeat buyer percentage|repeat customer rate|share of repeat buyers|percentage of repeat buyers|fraction of repeat customers|repeat buyer rate|returning buyer percentage|percentage of returning customers|repeat buying rate|returning buyer rate|proportion of repeat customers|share of returning buyers|returning customer rate|repeat shopper rate|percentage of repeat shoppers",
    "unknown": "cancelled|never arrived|charged delivery fees|complaints|no discount|without refunds|were not late|lost|damaged|paid by card|profitable|free delivery|gross profit|net margin|net sales|average revenue per user|late and refunded|delivered early|sales tax|new customers|avg customer age|number of orders|repeat orders|no refund|first purchase|repeat buyers|partial refunds|full refunds|promotion codes|time per order|refunded amount|unpaid",
}


def examples():
    for i,label in enumerate(LABELS):
        for phrase in SEEDS[label].split("|"):
            for prefix in ("","the ","our ","orders ","orders that ","deliveries ","all ","show ","what was the ","which ","were ","were delivered "):
                yield prefix+phrase,i


def train(path):
    torch.manual_seed(1729)
    torch.set_num_threads(2)
    rng = random.Random(1729)
    for filename,digest in [("model.safetensors","7fb69ad9f6866d8983183c930e33828f326470bf6ad8bbb2ad4ed957a92e9414"),
                            ("vocab.txt","07eced375cec144d27c900241f3e339478dec958f92fddbc551f295c992038a3")]:
        assert hashlib.sha256((path/filename).read_bytes()).hexdigest()==digest
    vocab = {t:i for i,t in enumerate((path/"vocab.txt").read_text().splitlines())}
    data = list(examples())
    tokens = [tokenize(s,vocab) for s,_ in data]
    assert all(tokens)
    keep = sorted({0,*[t for row in tokens for t in row]})
    remap = {old:new for new,old in enumerate(keep)}
    x = torch.tensor([[remap[t] for t in row]+[0]*(LIMIT-len(row)) for row in tokens])
    y = torch.tensor([i for _,i in data])
    w = {key[5:]:v.float().clone() for key,v in load_file(path/"model.safetensors").items()
         if key.startswith(("bert.encoder.","bert.embeddings."))}
    word = "embeddings.word_embeddings.weight"
    pos = "embeddings.position_embeddings.weight"
    w[word] = w[word][keep]
    w[pos] = w[pos][:LIMIT].clone()
    for v in w.values():
        v.requires_grad_()
    head = torch.nn.Linear(128,len(LABELS))
    opt = torch.optim.AdamW([dict(params=list(w.values()),lr=.00015),dict(params=head.parameters(),lr=.001)])
    w.update({"classifier.weight":head.weight,"classifier.bias":head.bias})
    order = list(range(len(y)))
    for epoch in range(7):
        rng.shuffle(order)
        correct = 0
        for a in range(0,len(order),48):
            idx = order[a:a+48]
            opt.zero_grad()
            logits = forward(w,x[idx],torch)
            loss = torch.nn.functional.cross_entropy(logits,y[idx])
            loss.backward()
            torch.nn.utils.clip_grad_norm_(list(w.values()),1.)
            opt.step()
            correct += (logits.argmax(1)==y[idx]).sum().item()
        print(epoch,correct,len(y),flush=True)
    with MODEL.open("wb") as out:
        np.savez_compressed(out,tokens=[t for t,i in vocab.items() if i in remap],
                            **{k:v.detach().numpy().astype("float16") for k,v in w.items()})


if __name__=="__main__":
    train(Path(sys.argv[1]))
