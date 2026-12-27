"""Deterministic native Muse chat rendering, separated into calibration and held-out splits."""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from bf16_source import *
sys.path.insert(0,str(rt/'muse/terminal'))
from serve.frontend import ChatTemplate,use_family
use_family('muse')
def render():
    tokenizer=Tokenizer.from_hf(R,pre='o200k')
    chat=ChatTemplate(R/'chat_template.jinja')
    train,legacy=(D/'bf16-corpus.txt').read_text('utf-8-sig').strip().split('\n===\n')
    native=(D/'native-validation.txt').read_text('utf-8-sig').strip()
    ids=[];seg=[];mask=[];positions={}
    def add(qa,source):
        messages=[]
        for pair in qa:
            user,answer=pair.split('\n',1)
            messages.extend([{'role':'user','content':user},{'role':'assistant','content':answer}])
        if source=='legacy':
            s='<|begin_of_text|><|start|>user<|message|>'+user+'<|eot|><|start|>assistant<|message|>'+answer+'<|eot|>'
        else:s=chat.render(messages,reasoning_effort='low',add_generation_prompt=False)
        seq=tokenizer.encode(s,parse_special=True)
        start=len(ids);end=start+len(seq)
        ids.extend(seq);seg.append(slice(start,end))
        if source=='train':
            # Preserve the full prefix for attention, count its repeated activations only once.
            skip=0 if start==0 else 1+seq.index(200008)
            mask.extend(range(start+skip,end))
        else:
            msg=[u for u,t in enumerate(seq) if t==200023]
            starts=msg[1::2] if source=='legacy' else msg[2::2]
            check(len(starts)==len(qa),'assistant positions')
            for marker in starts:
                stop=seq.index(200008,marker)
                positions.setdefault(source,[]).extend(range(start+marker,start+stop))
    pairs=train.split('\n\n')
    for i in range(0,len(pairs),4):add(pairs[i:i+4],'train')
    cut=len(ids)
    for pair in legacy.split('\n\n'):add([pair],'legacy')
    original_ids,_,legacy_cut=records()
    check(ids[cut:]==original_ids[legacy_cut:].tolist(),'legacy tokens')
    check(set(pairs).isdisjoint(native.split('\n\n')),'train overlap')
    pairs=native.split('\n\n')
    for i in range(0,len(pairs),2):add(pairs[i:i+2],'native')
    return np.array(ids,np.int32),seg,cut,np.array(mask,np.int32),positions
if __name__=='__main__':
    ids,seg,cut,mask,positions=render()
    print(cut,len(ids)-cut,len(mask),len(seg),{k:len(v) for k,v in positions.items()},hashlib.sha256(ids.tobytes()).hexdigest())
