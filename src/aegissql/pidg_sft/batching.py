
import torch
import torch.nn.functional as F
from .loss_helpers import sequence_logps


def source_rank_means(chosen, rejected, owners, source_count, margin=1.):
    if len(rejected) != len(owners):
        raise ValueError('negative owner count mismatch')
    if len(owners) and (owners.min() < 0 or owners.max() >= source_count):
        raise ValueError('negative owner out of bounds')
    sums = chosen.new_zeros(source_count)
    counts = chosen.new_zeros(source_count)
    if len(owners):
        sums = sums.index_add(0, owners, F.softplus(margin - chosen[owners] + rejected))
        counts = counts.index_add(0, owners, torch.ones_like(rejected))
    return sums / counts.clamp_min(1), counts


class MultiNegativeCollator:
    def __init__(self, pad_token_id): self.pad_token_id = pad_token_id
    def pad(self, rows):
        width = max(len(r['input_ids']) for r in rows)
        return {k: torch.tensor([r[k] + [v] * (width-len(r[k])) for r in rows])
                for k, v in [('input_ids', self.pad_token_id), ('attention_mask', 0), ('labels', -100)]}
    def __call__(self, rows):
        batch = self.pad(rows)
        batch['negative_rounds'] = []
        for k in range(max(len(r.get('negatives', [])) for r in rows)):
            owners = [i for i,r in enumerate(rows) if k < len(r.get('negatives', []))]
            negative = self.pad([rows[i]['negatives'][k] for i in owners])
            negative['owners'] = torch.tensor(owners)
            batch['negative_rounds'].append(negative)
        batch['expected_negative_counts'] = torch.tensor([len(r.get('negatives', [])) for r in rows])
        return batch


def make_trainer_class(base):
    class SourceMeanTrainer(base):
        def __init__(self, *args, lambda_rank=.05, rank_margin=1., **kwargs):
            super().__init__(*args, **kwargs)
            self.lambda_rank, self.rank_margin = lambda_rank, rank_margin
            self.model_accepts_loss_kwargs = False
            self._window = None
            self.workload = {'forward_padded_tokens':0, 'forward_nonpadding_tokens':0,
                             'attention_length_squared':0, 'positive_sequences':0,'negative_sequences':0}
            if self.args.world_size != 1 or self.args.n_gpu > 1:
                raise ValueError('single device contract')
            if self.compute_loss_func is not None: raise ValueError('external loss unsupported')
        def get_batch_samples(self, epoch_iterator, num_batches, device):
            batches,count = super().get_batch_samples(epoch_iterator,num_batches,device)
            self._window = {'tokens':sum(int(b['labels'][:,1:].ne(-100).sum()) for b in batches),
                            'sources':sum(len(b['labels']) for b in batches),'micros':len(batches)}
            return batches,count
        def _record(self, batch, negative=False):
            ids=batch['input_ids']; lengths=batch['attention_mask'].sum(-1)
            self.workload['forward_padded_tokens'] += ids.numel()
            self.workload['forward_nonpadding_tokens'] += int(lengths.sum())
            self.workload['attention_length_squared'] += len(ids)*ids.shape[1]**2
            self.workload['negative_sequences' if negative else 'positive_sequences'] += len(ids)
        def compute_loss(self,model,inputs,return_outputs=False,num_items_in_batch=None):
            labels=inputs['labels']; n=len(labels)
            token_count=int(labels[:,1:].ne(-100).sum())
            if not token_count: raise ValueError('zero supervised tokens')
            self._record(inputs)
            outputs=model(input_ids=inputs['input_ids'],attention_mask=inputs['attention_mask'])
            ce_sum=F.cross_entropy(outputs.logits[:,:-1].float().reshape(-1,outputs.logits.shape[-1]),
                                   labels[:,1:].reshape(-1),ignore_index=-100,reduction='sum')
            ranks=ce_sum*0
            if self.lambda_rank:
                chosen=sequence_logps(outputs.logits,labels)
                scores=[];owners=[]
                for negative in inputs.get('negative_rounds',[]):
                    self._record(negative,True)
                    negout=model(input_ids=negative['input_ids'],attention_mask=negative['attention_mask'])
                    scores.append(sequence_logps(negout.logits,negative['labels']))
                    owners.append(negative['owners'])
                rejected=torch.cat(scores) if scores else chosen.new_empty(0)
                owner=torch.cat(owners) if owners else labels.new_empty(0)
                means,counts=source_rank_means(chosen,rejected,owner,n,self.rank_margin)
                if not torch.equal(counts.long(),inputs['expected_negative_counts'].long()):
                    raise ValueError('missing negative or owner corruption')
                ranks=means.sum()
            window=self._window if model.training else None
            if window:

                loss=window['micros']*(ce_sum/window['tokens'] + self.lambda_rank*ranks/window['sources'])
            else: loss=ce_sum/token_count + self.lambda_rank*ranks/n
            return (loss,outputs) if return_outputs else loss
    return SourceMeanTrainer
