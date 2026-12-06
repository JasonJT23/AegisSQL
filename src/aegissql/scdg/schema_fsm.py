



from functools import lru_cache

class ColumnFSM:
    def __init__(self, encode, tables, columns, *, unique, max_tokens, eos):
        self.encode=encode;self.tables=tuple(tables);self.columns=tuple(columns)
        self.unique=unique;self.max_tokens=max_tokens;self.eos=eos
        self.used={'tables':set(),'columns':set()};self.phase='start';self.seen=0
        self.options=[(tuple(encode('<GROUNDING>\nRequired tables: ')),('tables',None))]
        self.offset=0;self.done=False
    def _options(self):
        kind=self.phase;vocab=self.tables if kind=='tables' else self.columns
        values=[v for v in vocab if not self.unique or v.lower() not in self.used[kind]]
        if not self.used[kind]:values+=['(none)']
        tail='\nRequired columns: ' if kind=='tables' else '\n</GROUNDING>'
        reserve=len(self.encode('(none)\n</GROUNDING>')) if kind=='tables' else 0

        available=self.max_tokens-self.seen-1
        shortest=sorted((len(self.encode(v+tail)),v) for v in values if v!='(none)')
        choices=[]
        for value in values:
            ending=tuple(self.encode(value+tail))
            if len(ending)+reserve<=available:
                choices.append((ending,('columns' if kind=='tables' else 'done',value)))
            continuation=tuple(self.encode(value+', '))
            minimum=next((length for length,v in shortest if not self.unique or v.lower()!=value.lower()),10**9)
            if value!='(none)' and len(continuation)+minimum+reserve<=available:
                choices.append((continuation,(kind,value)))
        if not choices:raise ValueError('FSM cannot close within budget')
        self.options=choices;self.offset=0
    def allowed(self, output_ids):
        if len(output_ids)<self.seen:raise ValueError('output token list rewound')
        for token in output_ids[self.seen:]:
            self.options=[o for o in self.options if len(o[0])>self.offset and o[0][self.offset]==token]
            if not self.options:raise ValueError('token outside FSM language')
            self.offset+=1;self.seen+=1
            finished=[o for o in self.options if len(o[0])==self.offset]
            if finished:
                if len(finished)!=1 or len(self.options)!=1:raise ValueError('ambiguous terminal fragment')
                old=self.phase;self.phase,value=finished[0][1]
                if value and value!='(none)':self.used[old].add(value.lower())
                if self.phase=='done':
                    self.options=[((self.eos,),('eos',None))];self.offset=0
                elif self.phase=='eos':
                    self.done=True;self.options=[((self.eos,),('eos',None))];self.offset=0
                else:self._options()
        return sorted({o[0][self.offset] for o in self.options})
