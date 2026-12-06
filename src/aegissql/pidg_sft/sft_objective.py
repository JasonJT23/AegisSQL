
import torch
import torch.nn.functional as F
from .batching import MultiNegativeCollator
from .supervision import action_logp,directional_pair_loss


def mean_logps(logits,labels):

 valid=labels[:,1:].ne(-100);owner=valid.nonzero()[:,0]
 if (valid.sum(-1)==0).any():raise ValueError('zero supervised sequence')
 values=-F.cross_entropy(logits[:,:-1][valid].float(),labels[:,1:][valid],reduction='none')
 return values.new_zeros(len(labels)).index_add(0,owner,values)/valid.sum(-1)

def per_source(values,owners,n):
 if not len(values):return values.new_zeros(n)
 sums=values.new_zeros(n).index_add(0,owners,values)
 counts=torch.bincount(owners,minlength=n).clamp_min(1)
 return sums/counts

def global_terms(chosen,rejected,owners,n,objective,reference_chosen=None,reference_rejected=None,beta=.1):
 delta=chosen[owners]-rejected
 if objective=='reference_dpo':
  if reference_chosen is None or reference_rejected is None:raise ValueError('missing frozen reference')
  delta=beta*(delta-(reference_chosen[owners].detach()-reference_rejected.detach()))
  values=F.softplus(-delta)
 else:values=F.softplus(1.-delta)
 return per_source(values,owners,n)

class Collator(MultiNegativeCollator):
 def __call__(self,rows):
  b=super().__call__(rows);b['edit_groups']=[r.get('edit_groups',[]) for r in rows]
  if 'reference_chosen' in rows[0]:
   b['reference_chosen']=torch.tensor([r['reference_chosen'] for r in rows],dtype=torch.float32)
   for k,negative in enumerate(b['negative_rounds']):
    negative['reference_rejected']=torch.tensor([r['reference_rejected'][k] for r in rows],dtype=torch.float32)
  return b

def make_trainer(base):
 class SettingTrainer(base):
  def __init__(self,*a,objective='ce',coefficient=0.,local_ratio=.4,beta=.1,**kw):
   super().__init__(*a,**kw);self.objective=objective;self.coefficient=coefficient;self.local_ratio=local_ratio;self.beta=beta
   self.model_accepts_loss_kwargs=False;self._window=None;self.workload=dict(positive_sequences=0,negative_sequences=0,local_branches=0)
   if self.args.world_size!=1 or self.args.n_gpu>1:raise ValueError('single device contract')
  def _get_train_sampler(self,train_dataset=None):
   return torch.utils.data.SequentialSampler(train_dataset if train_dataset is not None else self.train_dataset)
  def get_batch_samples(self,it,num_batches,device):
   batches,count=super().get_batch_samples(it,num_batches,device)
   self._window=dict(tokens=sum(int(b['labels'][:,1:].ne(-100).sum()) for b in batches),sources=sum(len(b['labels']) for b in batches),micros=len(batches))
   return batches,count
  def branch(self,model,item,device,gradient):
   with torch.set_grad_enabled(gradient):
    ids=torch.tensor([item['input_ids']],device=device);mask=torch.tensor([item['attention_mask']],device=device);labels=torch.tensor([item['labels']],device=device)
    out=model(input_ids=ids,attention_mask=mask);v=action_logp(out.logits,labels)[0]
   self.workload['local_branches']+=1
   return v
  def compute_loss(self,model,inputs,return_outputs=False,num_items_in_batch=None):
   labels=inputs['labels'];n=len(labels);out=model(input_ids=inputs['input_ids'],attention_mask=inputs['attention_mask'])
   valid=labels[:,1:].ne(-100)
   ce=F.cross_entropy(out.logits[:,:-1][valid].float(),labels[:,1:][valid],reduction='sum')
   auxiliary=ce*0;self.workload['positive_sequences']+=n;o=self.objective
   if o in ('global_single','global_multi','hybrid_targeted','hybrid_bidirectional','reference_dpo'):
    chosen=mean_logps(out.logits,labels);scores=[];owners=[];reference=[]
    for b in inputs['negative_rounds']:
     neg=model(input_ids=b['input_ids'],attention_mask=b['attention_mask']);scores.append(mean_logps(neg.logits,b['labels']));owners.append(b['owners']);self.workload['negative_sequences']+=len(b['labels'])
     if o=='reference_dpo':reference.append(b['reference_rejected'])
    rejected=torch.cat(scores);owner=torch.cat(owners)
    if not torch.equal(torch.bincount(owner,minlength=n),inputs['expected_negative_counts']):raise ValueError('negative coverage drift')
    auxiliary=global_terms(chosen,rejected,owner,n,o,inputs.get('reference_chosen'),torch.cat(reference) if reference else None,self.beta).sum()
   if o in ('local_directional','hybrid_targeted','hybrid_bidirectional'):
    local=[]
    for group in inputs['edit_groups']:

     negative_terms=[]
     for events in group:
      terms=[];extras=[];wrongs=[]
      for ev in events:
       kind=ev['kind'];extra=kind in ('extra_columns','extra_tables');wrong=kind in ('wrong_table_column','wrong_table_item')
       if o=='hybrid_targeted' and not (extra or wrong):continue
       directional=o!='hybrid_bidirectional'
       p=self.branch(model,ev['positive'],labels.device,not (directional and kind.startswith('extra_')))
       q=self.branch(model,ev['negative'],labels.device,not (directional and kind.startswith('missing_')))
       term=directional_pair_loss(p,q,kind,1.) if directional else F.softplus(-p+q)
       if o=='hybrid_targeted':
        (extras if extra else wrongs).append(term*ev.get('weight',1.))
       else:terms.append(term)
      zero=ce*0
      if o=='hybrid_targeted':negative_terms.append((torch.stack(extras).mean() if extras else zero)+(torch.stack(wrongs).mean() if wrongs else zero))
      else:
       if not terms:raise ValueError('empty local supervision')
       negative_terms.append(torch.stack(terms).mean())
     if not negative_terms:raise ValueError('empty source edit group')
     local.append(torch.stack(negative_terms).mean())
    auxiliary=auxiliary+(1. if o=='local_directional' else self.local_ratio)*torch.stack(local).sum()
   w=self._window if model.training else None
   loss=(w['micros']*(ce/w['tokens']+self.coefficient*auxiliary/w['sources'])) if w else ce/int(valid.sum())+self.coefficient*auxiliary/n
   return (loss,out) if return_outputs else loss
 return SettingTrainer
