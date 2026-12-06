
from .schema_fsm import ColumnFSM
from .dependency_guard import count_only

class RecoveryFSM(ColumnFSM):
    def __init__(self,encode,schema,question,*,max_tokens,eos):
        self.question=question
        tables=sorted(schema,key=str.lower)
        columns=sorted((f'{t}.{c}' for t,cs in schema.items() for c in cs),key=str.lower)
        if not tables or not columns:raise ValueError('empty canonical schema vocabulary')
        super().__init__(encode,tables,columns,unique=True,max_tokens=max_tokens,eos=eos)
    def _options(self):
        original_budget=self.max_tokens
        if self.phase=='tables':

            actual=min(len(self.encode(c+'\n</GROUNDING>')) for c in self.columns)
            placeholder=len(self.encode('(none)\n</GROUNDING>'))
            self.max_tokens-=max(0,actual-placeholder)
        super()._options();self.max_tokens=original_budget
        allow_empty=self.phase=='columns' and count_only(self.question,sorted(self.used['tables']))
        self.options=[o for o in self.options if o[1][1]!='(none)' or allow_empty]
        if not self.options:raise ValueError('cannot finish a verified grounding block in token budget')
