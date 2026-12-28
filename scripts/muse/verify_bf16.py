"""Independent tensor readback and local validation with the Atomic host decoder."""
import sys, os, argparse
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from quant_bf16 import *
import bf16_source as source
from gguf_reader import GGUFFile
dll.atomic_decode.argtypes=[ct.c_int]*4+[IP]*2
dll.atomic_decode.restype=ct.c_int
MODEL=D/(TITLE+'.gguf')
def decode(q,k,payload):
    n,stride=payload.shape
    check(payload.dtype==np.uint8 and payload.flags.c_contiguous and SIZE[q]*k//256==stride,'decode buffer')
    output=np.empty((n,k),np.float32)
    ok=dll.atomic_decode(q,n,k,stride,payload.ctypes.data,output.ctypes.data)
    check(ok and np.isfinite(output).all(),NAMES_Q[q])
    return output
def smoke():
    rng=np.random.default_rng(73)
    for q in (8,11,16,17,18,21,22):
        w=rng.standard_normal((64,6656),dtype=np.float32)*np.float32(.01)
        im=np.ones(w.shape[1],np.float32)
        p,reference=pack(w,q,im,.80)
        result=decode(q,w.shape[1],p)
        d=np.max(np.abs(result-reference))
        log('Atomic/GGML roundtrip',NAMES_Q[q],float(d))
        check(np.allclose(result,reference,atol=1e-7,rtol=1e-5),'dequant mismatch')
class Reader:
    def __init__(self,model):
        self.file=model
        self.info=json.loads(model.with_suffix('.json').read_bytes())
        info=self.info
        check(model.stat().st_size==info['file_size'] and digest(model)==info['sha256'],'model checksum')
        gg=GGUFFile(model)
        self.start=gg.data_start
        self.records={}
        expected=0
        check(len(gg.tensors)==len(info['tensors'])==731,'directory')
        check(gg.metadata['general.architecture']=='muse-glimmer' and not any('residual_projection' in k for k in gg.metadata),'projection flags')
        for entry,t in zip(info['tensors'],gg.tensors):
            check(t.name==entry['name'] and t.offset==expected,t.name+' offset')
            check(t.expected_bytes()==entry['bytes'] and tuple(t.shape)==tuple(entry['shape']),t.name+' shape')
            check(t.type_id==entry['q'],t.name+' type')
            self.records[t.name]=(entry,expected+self.start)
            expected+=entry['bytes']
        check(expected+self.start==model.stat().st_size,'EOF')
    def value(self,name,start=None,stop=None):
        entry,offset=self.records[name]
        q=entry['q']
        shape=tuple(reversed(entry['shape']))
        if q==0:return np.memmap(self.file,'<f4','r',offset=offset,shape=shape)
        if q==30:return np.memmap(self.file,'<u2','r',offset=offset,shape=shape)
        n,k=shape
        raw=np.memmap(self.file,np.uint8,'r',offset=offset,shape=(n,entry['bytes']//n))
        return decode(q,k,raw[start:stop])
    def check_source(self,src):
        emb=src.get('model.language_model.embed_tokens.weight')
        got=self.value('token_embd.weight')
        def stream_digest(mapped):
            h=hashlib.sha256()
            with open(mapped.filename,'rb') as src:
                src.seek(mapped.offset)
                left=mapped.nbytes
                while left:
                    block=src.read(min(4<<20,left))
                    check(len(block)>0,'embedding EOF')
                    h.update(block)
                    left-=len(block)
            return h.digest()
        check(got.shape==emb.shape and stream_digest(got)==stream_digest(emb),'embedding bytes')
        check(self.value('output_norm.weight').tobytes()==final_norm(src).tobytes(),'output norm')
        for i in range(52):
            for k in NORM_KEYS:
                arr=self.value(f'blk.{i}.{k}.weight')
                if k.endswith(('_q_norm','_k_norm')):
                    expected=struct.pack('<f',3.87 if k=='attn_q_norm' else 1.0)*128
                else:
                    raw=src.get(f'model.language_model.layers.{i}.{NAMES[k]}.weight')
                    original=np.empty((len(raw),2),np.uint16)
                    original[:,0]=0;original[:,1]=raw
                    expected=(original.view(np.float32)+1).tobytes()
                check(arr.tobytes()==expected,'norm '+str(i)+' '+k)
        log('Matched original BF16 embedding, 209 learned norms and 104 synthetic Q/K vectors')
if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--smoke',action='store_true')
    parser.add_argument('--model',type=Path,default=MODEL)
    args=parser.parse_args()
    if args.smoke:smoke()
    else:Reader(args.model).check_source(Weights())
