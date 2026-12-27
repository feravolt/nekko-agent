"""Read the original OpenUncensored BF16 shards and implement Muse's text forward pass on CPU."""
from pathlib import Path
import os, sys, time, hashlib, struct, json
D=Path(__file__).resolve().parent
rt=Path(os.environ.get("ATOMIC_DIR",Path(os.environ['LOCALAPPDATA'])/'Programs/@nekko-agentdesktop/resources/bin/atomic'))
sys.path[:0]=[str(D),str(rt/'packages'),str(rt/'muse/terminal/tools')]
THREADS=int(os.environ.get('MUSE_THREADS','2'))
if THREADS not in (1,2,3,4,5):raise ValueError('MUSE_THREADS must be 1..5')
for var in ('MKL_NUM_THREADS','OPENBLAS_NUM_THREADS','OMP_NUM_THREADS'):
    os.environ[var]=str(THREADS)
from fetch_bf16 import R, manifest
import numpy as np
from strata_tokenizer import Tokenizer
H,A,K,DFF,V=6656,4096,256,19968,202048
TITLE='Muse-Glimmer-1.5-30B-Uncensored-IQ2_S-RU-RDNA2'
PARTS=D/'bf16-parts'
CONFIG=json.loads((R/'config.json').read_bytes())['text_config']
INDEX=json.loads((R/'model.safetensors.index.json').read_bytes())['weight_map']
SOURCES={item['rfilename']:item for item in manifest['files']}
START=time.monotonic()
def log(*args):
    print(f'{time.monotonic()-START:8.1f}s',*args,flush=True)
def check(ok,message):
    if not ok:raise ValueError(message)
def digest(path):
    with path.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def json_write(path,value):
    tmp=path.with_suffix(path.suffix+'.tmp')
    tmp.write_text(json.dumps(value,ensure_ascii=False,indent=1)+'\n','utf8')
    tmp.replace(path)
class Weights:
    def __init__(self,wait=False):
        self.shards={}
        self.wait=wait
    def load(self,name):
        src=R/name
        if not src.is_file() and self.wait:
            log('Waiting for verified source',name)
            while not src.is_file():time.sleep(5)
        signature=(src.stat().st_size,src.stat().st_mtime_ns)
        check(signature[0]==SOURCES[name]['size'],name)
        checked=(PARTS/(name+'.verified.json'))
        # A resume after the download restart must never consume an unverified partial.
        if not checked.is_file() or json.loads(checked.read_text('utf8'))!=[str(src),*signature,SOURCES[name]['lfs']['sha256']]:
            check(digest(src)==SOURCES[name]['lfs']['sha256'],name+' digest')
            PARTS.mkdir(exist_ok=True)
            json_write(checked,[str(src),*signature,SOURCES[name]['lfs']['sha256']])
        with src.open('rb') as f:
            length=struct.unpack('<Q',f.read(8))[0]
            check(0<length<16<<20,name+' header')
            table=json.loads(f.read(length))
            table.pop('__metadata__',None)
        check(set(table)=={k for k,v in INDEX.items() if v==name},name+' index')
        self.shards[name]=(src,length+8,table)
        log('Source verified',name)
    def get(self,key):
        name=INDEX[key]
        if name not in self.shards:self.load(name)
        path,start,index=self.shards[name]
        entry=index[key]
        offset,end=entry['data_offsets']
        check(entry['dtype']=='BF16' and np.prod(entry['shape'])*2==end-offset,key+' dtype/shape')
        return np.memmap(path,'<u2','r',offset=start+offset,shape=tuple(entry['shape']))
def f32(value):
    return np.left_shift(value.astype('<u4'),16,out=None).view('<f4')
def rms(x,eps):
    return x/np.sqrt(np.mean(x*x,axis=-1,keepdims=True)+eps)
def final_norm(src):
    return f32(src.get('model.language_model.norm.weight'))
def records():
    tok=Tokenizer.from_hf(R,pre='o200k')
    raw=(D/'bf16-corpus.txt').read_text('utf-8-sig').strip().split('\n===\n')
    check(len(raw)==2,'corpus split')
    ids=[];segments=[];idx=0
    for i,group in enumerate(raw):
        for pair in group.split('\n\n'):
            u,a=pair.split('\n',1)
            text='<|start|>user<|message|>'+u+'<|eot|><|start|>assistant<|message|>'+a+'<|eot|>'
            seq=[CONFIG['bos_token_id']]+tok.encode(text,parse_special=True)
            check(seq[1]==200022 and seq[-1]==200008 and 16<len(seq)<256,'tokenizer')
            ids.extend(seq)
            segments.append(slice(idx,idx+len(seq)))
            idx+=len(seq)
        if i==0:train_end=idx
    return np.array(ids,np.int32),segments,train_end
NAMES={
'attn_norm':'input_layernorm','post_attention_norm':'post_attention_layernorm',
'ffn_norm':'pre_feedforward_layernorm','post_ffw_norm':'post_feedforward_layernorm',
'attn_gate':'self_attn.gate_proj','attn_q':'self_attn.q_proj','attn_k':'self_attn.k_proj',
'attn_v':'self_attn.v_proj','attn_output':'self_attn.o_proj',
'ffn_up':'mlp.up_proj','ffn_gate':'mlp.gate_proj','ffn_down':'mlp.down_proj'}
def read_weight(src,i,key):
    # Match Atomic's converter: add 1 to the four learned RMS gains,
    # fold qk_scale_factor into Q norm, and interleave HF rotary pairs.
    if key in ('attn_q_norm','attn_k_norm'):
        return np.full(128,CONFIG['qk_scale_factor'] if key=='attn_q_norm' else 1,dtype=np.float32)
    value=f32(src.get(f'model.language_model.layers.{i}.{NAMES[key]}.weight'))
    if value.ndim==1:
        value+=1
    elif key in ('attn_q','attn_k'):
        value=value.reshape(-1,2,64,H).transpose(0,2,1,3).reshape(-1,H).copy(order='C')
    return value
def attend(q,k,v,g,masks,rope):
    result=np.empty_like(q)
    hd=128
    for sl in masks:
        t=sl.stop-sl.start
        query=q[sl].reshape(t,32,hd)
        key=k[sl].reshape(t,2,hd)
        query=rms(query,CONFIG['rms_norm_eps'])*np.float32(CONFIG['qk_scale_factor'])
        key=rms(key,CONFIG['rms_norm_eps'])
        if rope:
            freq=np.float32(500000.)**(-np.arange(64,dtype=np.float32)/64)
            ang=np.arange(t,dtype=np.float32)[:,None,None]*freq
            s,c=np.sin(ang),np.cos(ang)
            for data in (query,key):
                a=data[:,:,::2].copy();b=data[:,:,1::2].copy()
                data[:,:,::2]=a*c-b*s
                data[:,:,1::2]=a*s+b*c
        # Two KV heads, each shared among sixteen query heads.
        query=query.transpose(1,0,2).reshape(2,16*t,hd)
        scores=(query@key.transpose(1,2,0)).reshape(32,t,t)*np.float32(1/np.sqrt(hd))
        scores+=np.triu(np.full((t,t),-np.inf,np.float32),1)
        np.subtract(scores,scores.max(axis=-1,keepdims=True),out=scores)
        np.exp(scores,out=scores)
        scores/=scores.sum(axis=-1,keepdims=True)
        value=v[sl].reshape(t,2,hd).transpose(1,0,2)
        heads=(scores.reshape(2,16*t,t)@value).reshape(32,t,hd).transpose(1,0,2)
        result[sl]=heads.reshape(t,A)/(1+np.exp(np.clip(-g[sl],-80,80)))
    return result
def layer(src,i,x,segments,callback):
    norm=lambda key:read_weight(src,i,key)
    def project(key,x):
        weight=norm(key)
        return x@weight.T
    attn=rms(x,CONFIG['rms_norm_eps'])*norm('attn_norm')
    mixed=attend(project('attn_q',attn),project('attn_k',attn),project('attn_v',attn),project('attn_gate',attn),segments,CONFIG['layer_types'][i]=='sliding_attention')
    x=x+rms(project('attn_output',mixed),CONFIG['post_norm_eps'])*norm('post_attention_norm')
    ffn=rms(x,CONFIG['rms_norm_eps'])*norm('ffn_norm')
    gate=project('ffn_gate',ffn)
    gate/=1+np.exp(np.clip(-gate,-80,80))
    gate*=project('ffn_up',ffn)
    x=x+rms(project('ffn_down',gate),CONFIG['post_norm_eps'])*norm('post_ffw_norm')
    check(np.isfinite(x).all(),f'nonfinite layer {i}')
    callback(i,{'attn':attn,'mixed':mixed,'ffn':ffn,'intermediate':gate})
    return x
if __name__=='__main__':
    ids,seg,cut=records()
    print('train',cut,'held out',len(ids)-cut,'segments',len(seg))
    print('sha256 token IDs',hashlib.sha256(ids.tobytes()).hexdigest())
