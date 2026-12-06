
from __future__ import annotations

from collections import Counter


def edit_events(gold, negative, primary_type="", replacement_pairs=()):






    events = []
    for field in ("tables", "columns"):
        positive, rejected = list(gold[field]), list(negative[field])
        if len(set(x.lower() for x in positive)) != len(positive) or len(set(x.lower() for x in rejected)) != len(rejected):
            raise ValueError("duplicate dependency item")
        pos_by = {x.lower(): x for x in positive}; neg_by = {x.lower(): x for x in rejected}
        missing = set(pos_by) - set(neg_by); extra = set(neg_by) - set(pos_by)
        pairs = []
        for a, b in replacement_pairs:
            if a.lower() in missing and b.lower() in extra:
                pairs.append((a.lower(), b.lower()))
        declared = primary_type.upper() in {"WRONG_TABLE_OR_LOCATION", "WRONG_TABLE", "WRONG_LOCATION", "WRONG_COLUMN"}
        if declared and not pairs:
            if field == "tables" and len(missing) == len(extra) == 1:
                pairs = [(next(iter(missing)), next(iter(extra)))]
            elif field == "columns":
                candidates = [(a, b) for a in missing for b in extra
                              if a.rsplit(".", 1)[-1] == b.rsplit(".", 1)[-1]
                              and a.rsplit(".", 1)[0] != b.rsplit(".", 1)[0]]
                ac = Counter(a for a, _ in candidates); bc = Counter(b for _, b in candidates)
                pairs = [(a, b) for a, b in candidates if ac[a] == bc[b] == 1]
                if not pairs and primary_type.upper() == "WRONG_COLUMN" and len(missing) == len(extra) == 1:
                    pairs = [(next(iter(missing)),next(iter(extra)))]
        if len({a for a, _ in pairs}) != len(pairs) or len({b for _, b in pairs}) != len(pairs):
            raise ValueError("ambiguous replacement mapping")
        if field == "tables":
            lead = "<GROUNDING>\nRequired tables: "
            end = "\nRequired columns: "
        else:
            tables = ", ".join(gold["tables"]) if gold["tables"] else "(none)"
            lead = f"<GROUNDING>\nRequired tables: {tables}\nRequired columns: "
            end = "\n</GROUNDING>"

        def context(index):
            return lead + ", ".join(positive[:index])

        def item_action(index, value, more):
            return (", " if index else "") + value + (", " if more else end)

        def correct_action(index):
            if index < len(positive):
                return item_action(index, positive[index], index + 1 < len(positive))
            return end if index else "(none)" + end

        def add(kind, index, plus, minus, original_plus, original_minus):
            if plus == minus: raise ValueError("identical edit actions")
            events.append({"kind": kind, "field": field, "context": context(index),
                           "positive_action": plus, "negative_action": minus,
                           "positive_item": original_plus, "negative_item": original_minus})

        for a, b in sorted(pairs, key=lambda pair: positive.index(pos_by[pair[0]])):
            i = positive.index(pos_by[a])
            kind = "wrong_table_column" if field == "columns" and a.rsplit(".",1)[-1] == b.rsplit(".",1)[-1] else "replacement_" + field
            if field == "tables": kind = "wrong_table_item"
            add(kind, i, correct_action(i), item_action(i, neg_by[b], i + 1 < len(positive)), pos_by[a], neg_by[b])
            missing.remove(a); extra.remove(b)
        for a in sorted(missing, key=lambda key: positive.index(pos_by[key])):
            i = positive.index(pos_by[a])

            skip = item_action(i, positive[i+1], i+2 < len(positive)) if i+1 < len(positive) else (end if i else "(none)"+end)
            add("missing_"+field, i, correct_action(i), skip, pos_by[a], positive[i+1] if i+1<len(positive) else None)
        for b in sorted(extra, key=lambda key: rejected.index(neg_by[key])):
            j = rejected.index(neg_by[b])

            following = next((x for x in rejected[j+1:] if x.lower() in pos_by), None)
            i = positive.index(pos_by[following.lower()]) if following else len(positive)
            add("extra_"+field, i, correct_action(i), item_action(i, neg_by[b], i < len(positive)),
                positive[i] if i < len(positive) else None, neg_by[b])
    if not events: raise ValueError("negative equals Gold or changes only serialization order")
    return events


def encode_event(event, messages, tokenizer, max_length=2560):

    prompt = tokenizer.apply_chat_template(messages[:-1], tokenize=False, add_generation_prompt=True)
    h = prompt + event["context"]
    ep = tokenizer(h + event["positive_action"], add_special_tokens=False,return_offsets_mapping=True)
    en = tokenizer(h + event["negative_action"], add_special_tokens=False,return_offsets_mapping=True)
    plus,minus=ep["input_ids"],en["input_ids"]
    if max(len(plus), len(minus)) > max_length: raise ValueError("local event over token limit")
    prefix = 0
    while prefix < min(len(plus),len(minus)) and plus[prefix] == minus[prefix]: prefix += 1
    if prefix == 0 or prefix == min(len(plus),len(minus)):
        raise ValueError("empty context or prefix-only local action; check delimiters")
    def branch(encoded,action,item):
        ids=encoded['input_ids']
        if item is None:
            start,end=len(h),len(h)+len(action)                                               
        else:
            offset=action.index(item)
            start=len(h)+offset


            end=min(len(h)+len(action),start+len(item)+1)
        labels=[token if index>=prefix and a<end and b>start else -100
                for index,(token,(a,b)) in enumerate(zip(ids,encoded['offset_mapping']))]
        if not any(x!=-100 for x in labels):raise ValueError('empty local item/boundary mask')
        return {"input_ids": ids, "attention_mask": [1]*len(ids),"labels":labels}
    return {"kind":event["kind"], "positive":branch(ep,event['positive_action'],event['positive_item']),
            "negative":branch(en,event['negative_action'],event['negative_item']),
            "common_prefix_tokens":prefix}


def action_logp(logits, labels):

    import torch
    shifted = labels[:,1:]
    valid = shifted.ne(-100)
    if not valid.any() or (valid.sum(-1) == 0).any(): raise ValueError("empty action mask")
    chosen = logits[:,:-1][valid].float()
    token_logp = torch.log_softmax(chosen,dim=-1).gather(-1,shifted[valid].unsqueeze(-1)).squeeze(-1)
    owner = valid.nonzero()[:,0]
    sums = token_logp.new_zeros(labels.shape[0]).index_add(0,owner,token_logp)
    return sums / valid.sum(-1)


def directional_pair_loss(positive, negative, kind, margin=1.):
    import torch.nn.functional as F
    if kind.startswith("missing_"): negative = negative.detach()
    elif kind.startswith("extra_"): positive = positive.detach()
    elif not (kind.startswith("wrong_table_") or kind.startswith("replacement_")):
        raise ValueError("unknown edit gradient direction")
    return F.softplus(margin - positive + negative)


def mean_by_position(losses, owners, batch_size):
    import torch
    owners = torch.as_tensor(owners, device=losses.device)
    counts = torch.bincount(owners,minlength=batch_size)
    if (counts == 0).any(): raise ValueError("position has no local supervision")
    sums = losses.new_zeros(batch_size).index_add(0,owners,losses)
    return (sums/counts).mean()
