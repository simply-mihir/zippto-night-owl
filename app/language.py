"""Small, local BERT intent classifier. No generated SQL, API calls or pickled code."""
from functools import lru_cache
from pathlib import Path
import re
from zipfile import BadZipFile

import numpy as np

MODEL = Path(__file__).with_name("model") / "intent.bin"
LABELS = ("unknown", "late", "on-time", "discounted", "refunded", "aov", "gmv",
          "margin per order", "repeat rate")
LIMIT = 24


def tokenize(text, vocab):
    ids = [vocab["[CLS]"]]
    for token in re.findall(r"[a-z]+|[0-9]+|[^\w\s]", text.lower()):
        word = token
        while word:
            n = len(word)
            while n and word[:n] not in vocab:
                n -= 1
            if n <= (2 if word.startswith("##") else 0):
                return []
            ids.append(vocab[word[:n]])
            word = "##"+word[n:] if n<len(word) else ""
    return ids+[vocab["[SEP]"]] if 1<len(ids)<LIMIT else []


def forward(weights, ids, lib=np):
    """The same two-layer encoder for PyTorch training and NumPy inference."""
    batch, length = ids.shape
    def dense(x, name):
        return x @ weights[name+".weight"].T + weights[name+".bias"]

    def norm(x, name):
        centered = x - x.mean(-1, keepdims=True)
        return centered / lib.sqrt((centered**2).mean(-1,keepdims=True)+1e-12) * weights[name+".weight"] + weights[name+".bias"]

    def heads(x):
        return x.reshape(batch,length,2,64).swapaxes(1,2)

    x = weights["embeddings.word_embeddings.weight"][ids] + weights["embeddings.position_embeddings.weight"][:length]
    x = norm(x+weights["embeddings.token_type_embeddings.weight"][0], "embeddings.LayerNorm")
    for i in range(2):
        prefix = f"encoder.layer.{i}."
        q,k,v = [heads(dense(x,prefix+"attention.self."+name)) for name in ("query","key","value")]
        z = q @ k.swapaxes(-1,-2) / 8 - (ids[:,None,None,:]==0)*10000.0
        if lib is np:
            prob = np.exp(z-z.max(-1,keepdims=True))
            prob /= prob.sum(-1,keepdims=True)
        else:
            prob = lib.softmax(z,dim=-1)
        attended = (prob @ v).swapaxes(1,2).reshape(batch,length,128)
        x = norm(x+dense(attended,prefix+"attention.output.dense"),prefix+"attention.output.LayerNorm")
        h = dense(x,prefix+"intermediate.dense")
        h = .5*h*(1+lib.tanh(.79788456*(h+.044715*h**3)))
        x = norm(x+dense(h,prefix+"output.dense"),prefix+"output.LayerNorm")
    return dense(x[:,0],"classifier")


@lru_cache(maxsize=1)
def load_model():
    with np.load(MODEL,allow_pickle=False) as archive:
        vocab = dict(zip(archive["tokens"].tolist(),range(len(archive["tokens"]))))
        weights = {k:archive[k].astype(np.float32) for k in archive.files if k!="tokens"}
    return vocab,weights


@lru_cache(maxsize=512)
def classify(phrase):
    try:
        vocab,weights = load_model()
        tokens = tokenize(phrase,vocab)
        if not tokens:
            return "unknown",0.
        scores = forward(weights,np.array([tokens]))[0]
        prob = np.exp(scores-scores.max())
        prob /= prob.sum()
        return LABELS[int(prob.argmax())],float(prob.max())
    except (OSError,ValueError,KeyError,IndexError,BadZipFile,EOFError):
        return "unknown",0.


# Restrict learned transformations to an entire phrase from one semantic family.
# Dates, negation, named populations and numbers must survive untouched.
OUTCOME_WORDS = frozenset("""
late delayed missed promise promised time arrived after deadline were behind schedule
exceeded minutes took longer than breached delivery failed to meet overdue ran past
delivered too their target beyond the on within met kept as or before punctual agreed
refunded got a refund received had money was returned reimbursed with back issued
reimbursement given refunds involved discounted discount sold discounts at reduced
eta sla later no over outside window overshot came by made inside markdown off applied lower payment processed
price cut included reduction prices below full an our that did arrive took more
""".split())
METRIC_WORDS = frozenset("""
average order value basket size mean purchase amount per spend ticket transaction gross
of merchandise sales total orders volume profit unit margin contribution delivery
earnings on each repeat rate buyer customer returning percentage buying shopper
""".split())


def predict_slot(phrase, outcome):
    words = phrase.split()
    if not 1<=len(words)<=10 or not set(words)<=(OUTCOME_WORDS if outcome else METRIC_WORDS):
        return None
    if outcome:
        # Do not collapse conjunctions, strict inequalities or cross-family
        # qualifiers into a single inclusive service flag.
        terms = set(words)
        if "or" in terms and "on or before" not in phrase:
            return None
        if "before" in terms and "on or before" not in phrase:
            return None
        if "no" in terms and "no later than" not in phrase:
            return None
        families = ({"discount","discounts","discounted","markdown","cut","price","reduction","off"},
                    {"refund","refunds","refunded","reimbursed","reimbursement","back","returned"},
                    {"late","delayed","sla","eta","promised","promise","deadline","schedule","punctual","time"})
        if sum(bool(terms & f) for f in families) > 1:
            return None
        if "after" in words and not ({"deadline","promised","eta"} & terms):
            return None

    elif len(words)<2 or ("average" in words and "total" in words):
        return None
    label,prob = classify(phrase)
    if prob<.90 or label not in (LABELS[1:5] if outcome else LABELS[5:]):
        return None
    # A classifier is not sufficient evidence for an economic definition.
    if outcome:
        late = bool(terms.intersection("missed past after longer exceeded behind failed late delayed overdue breached beyond outside overshot".split())
                    or "ran over" in phrase or ("later than" in phrase and "no later than" not in phrase))
        if late != (label == "late"):
            return None
        # Verbs like "made" and "kept" also describe ordinary purchases.
        # A timely classification requires independent evidence of a promise.
        if label=="on-time" and not terms.intersection(
                "promise promised time deadline schedule window target eta sla punctual".split()):
            return None
        if label == "on-time" and not (terms.intersection({"met","within","punctual","kept","inside","made"})
                or re.search(r"\b(?:by|on|as promised|no later than)\b",phrase)):
            return None
    anchors = {"late":"missed past after longer exceeded behind failed late delayed overdue breached beyond outside overshot over later",
               "on-time":"met within punctual kept schedule promised deadline inside made eta sla time",
               "refunded":"refund refunded refunds reimbursed reimbursement money",
               "discounted":"discount discounted discounts reduced reduction cut off markdown",
               "aov":"average mean", "gmv":"gross total merchandise",
               "margin per order":"margin contribution profit", "repeat rate":"repeat returning"}
    if not set(words).intersection(anchors[label].split()):
        return None
    if label=="aov" and set(words).intersection({"profit","contribution","margin","repeat","customer"}):
        return None
    if label=="aov" and not set(words).intersection("basket order ticket purchase transaction".split()):
        return None
    if label=="gmv" and ("order volume" in phrase or set(words).intersection({"mean","average","per","margin","profit"})):
        return None
    if label=="gmv" and not set(words).intersection("sales value volume amount".split()):
        return None
    if label=="repeat rate" and not set(words).intersection({"rate","percentage"}):
        return None
    if label=="margin per order" and set(words).intersection({"total","gross"}):
        return None
    if label=="margin per order" and not set(words).intersection({"per","each","unit"}):
        return None
    return label,prob


def interpret_phrases(text):
    """Return canonical wording and auditable decisions. Never discard residual tokens."""
    decisions = []
    def learned(phrase, outcome):
        proposal = predict_slot(phrase,outcome)
        if proposal:
            label,prob = proposal
            decisions.append((phrase,label,prob))
            return label
        return None

    def outcome(match):
        phrase = match["phrase"].strip()
        if phrase in ("was refunded","is refunded","late","refunded","discounted","on time","on-time","delivered on time","delivered late"):
            return match[0]
        label = learned(phrase,True)
        if not label:
            return match[0]
        # "With a refund" qualifies the reference population before a
        # second predicate. A lone outcome remains an incidence question.
        remaining = text[match.end():]
        qualifier = (phrase.startswith("with ") or re.match(
            r" (?:came|come|were|are|occurred|happened)\b", remaining))
        lead = match["lead"]
        if qualifier and lead.endswith("orders "):
            lead += "that "
        return lead+"were "+label

    # The boundary belongs to the remaining scope, including relative clause links.
    text = re.sub(r"\b(?P<lead>orders? (?:that |which )?)(?:(?:were|are|got) )?"
                  r"(?P<phrase>[a-z]+(?: [a-z]+){0,9}?)(?= (?:in|during|from|came|come|were|are|for|by(?! (?:the |their )?(?:deadline|promised|eta))|since|at night|at day|between|across)\b|[?,.]|$)",
                  outcome,text)
    def metric(match):
        phrase = match["phrase"]
        if phrase in ("average order value","margin per order","repeat rate","contribution margin per order"):
            return match[0]
        label = learned(phrase,False)
        return match["lead"]+label if label else match[0]
    text = re.sub(r"^(?P<lead>(?:(?:what (?:is|was)|show(?: me)?|give me|find) )?(?:the )?(?:(?:night|day|daytime) )?)"
                  r"(?P<phrase>(?:mean|average|gross|total|unit|repeat|returning|profit|contribution) [a-z]+(?: [a-z]+){0,6}?)"
                  r"(?= (?:in|during|for|by|since|at|between|across|from|over)\b|[?,.]|$)",metric,text)
    return text,tuple(decisions)
