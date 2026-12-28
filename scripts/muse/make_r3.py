"""Replace only 52 R2 attention output tensors from their original, nonquantized BF16 source."""
from pathlib import Path
import sys, argparse, json, hashlib, struct, shutil
sys.path.insert(0,str(Path(__file__).resolve().parent))
from verify_bf16 import *
SIZE[13]=176
NAMES_Q[13]='Q5_K'
dll.q6_fit.argtypes=[ct.c_int,ct.c_int,IP,IP]
dll.q6_fit.restype=ct.c_int
R2_HASH='c2ad2ede80bb3934defa6dad4b0a996b34d34d80c7c944fc4a682ff8c45778c2'
GSQ_HASH='57ed64ed5e718c3b5d2395b802d84fc25dbf389dc672d1bdb80c1828bad43d6f'
STAGE=D/'attention-parts'
def rows_of(name,n):
    seed=hashlib.sha256(('weight-audit-v2:'+name).encode()).digest()
    return np.sort(np.random.default_rng(int.from_bytes(seed[:8],'little')).choice(n,128,replace=False))
def err(w,r):
    delta=r-w
    base=np.sum(w*w,axis=1,dtype=np.float64)
    residual=np.sum(delta*delta,axis=1,dtype=np.float64)
    return dict(l2=float(np.sqrt(residual.sum()/base.sum())),mean=float(np.mean(np.sqrt(residual[base>0]/base[base>0]))),energy=float(base.sum()),error=float(residual.sum()))
def fit(w):
    n,k=w.shape
    check(n>0 and k>0 and k%256==0 and np.isfinite(w).all(), 'invalid shape or weights')
    out=np.empty((n,k//256*210),np.uint8)
    check(w.dtype==np.float32 and w.flags.c_contiguous and dll.q6_fit(n,k,w.ctypes.data,out.ctypes.data),'Q6_K')
    return out
def assess(w,target,ids):
    metrics=err(w,target)
    metrics['sample']=err(w[ids],target[ids])
    return metrics
def accepted(metrics,goal):
    return (all(metrics[key]<goal[key] for key in ('l2','mean')) and
            all(metrics['sample'][key]<goal['sample'][key] for key in ('l2','mean')))
def build_parts(gsq):
    STAGE.mkdir(exist_ok=True)
    check(digest(gsq)==GSQ_HASH,'GSQ reference digest')
    ref=GGUFFile(gsq)
    locations={t.name:(t,ref.data_start+t.offset) for t in ref.tensors}
    src=Weights()
    results=[]
    for i in range(52):
        name=f'blk.{i}.attn_output.weight'
        item=STAGE/(name+'.json')
        dst=STAGE/(name+'.bin')
        if dst.is_file() and item.is_file():
            previous=json.loads(item.read_bytes())
            check(digest(dst)==previous['sha256'],'partial hash')
            results.append(previous)
            continue
        src_w=src.get(f'model.language_model.layers.{i}.self_attn.o_proj.weight')
        w=f32(src_w)
        n,k=w.shape
        check((n,k)==(6656,4096),name)
        tensor,pos=locations[name]
        check(tensor.type_id==14 and tensor.shape==[k,n],name+' reference')
        ids=rows_of(name,n)
        base=np.memmap(gsq,'u1','r',offset=pos,shape=(n,k//256*210))
        target=assess(w,decode(14,k,base),ids)
        del base
        trial5=pack(w[ids],13,np.ones(k,np.float32),0)[0]
        sample5=err(w[ids],decode(13,k,trial5))
        options=[]
        if sample5['l2']<target['sample']['l2'] and sample5['mean']<target['sample']['mean']:options.append(13)
        options.extend([14,8])
        trials={}
        for q in options:
            raw=fit(w) if q==14 else pack(w,q,np.ones(k,np.float32),0)[0]
            result=assess(w,decode(q,k,raw),ids)
            trials[str(q)]=result
            if accepted(result,target):break
        check(accepted(result,target),name+' no qualifying candidate')
        record=dict(name=name,q=q,source_sha256=hashlib.sha256(src_w).hexdigest(),rows=ids.tolist(),
                    reference=target,candidate=result,q5_sample=sample5,trials=trials,
                    shape=[k,n],bytes=raw.nbytes,sha256=hashlib.sha256(raw).hexdigest())
        raw.tofile(dst)
        json_write(item,record)
        results.append(record)
        log('Projection',i,'selected',NAMES_Q[q],'full L2',target['l2'],result['l2'],'small sample Q5',sample5['l2'])
        del raw,w,src_w
    json_write(D/'attention-audit.json',results)
    return {t['name']:t for t in results}

def serialize(entries):
    md=(D/'bf16-meta.bin').read_bytes()
    check(hashlib.sha256(md).hexdigest()=='d6dbc4cc4376f079903c6464c1e9afc80863b6d807dfaa14b5e6dd47d2078c52','metadata')
    header=bytearray(b'GGUF'+struct.pack('<IQ',3,len(entries))+md)
    offset=0
    for item in entries:
        name=item['name'].encode('utf8')
        dims=item['shape']
        check(offset%32==0,'alignment')
        header+=struct.pack('<Q',len(name))+name+struct.pack('<I'+'Q'*len(dims)+'IQ',len(dims),*dims,item['q'],offset)
        offset+=item['bytes']
    header+=bytes((-len(header))%32)
    return header
def assemble(source,replacements):
    source_info=json.loads(source.with_suffix('.json').read_bytes())
    check(source_info['sha256']==R2_HASH,'source R2 identity')
    check(len(replacements)==52 and len(source_info['tensors'])==731,'tensor counts')
    records=[]
    for item in source_info['tensors']:
        if item['name'] in replacements:
            t=replacements[item['name']]
            check(t['shape']==item['shape'] and accepted(t['candidate'],t['reference']),item['name'])
            records.append({k:t[k] for k in ('name','shape','q','bytes','sha256')})
        else:records.append(item)
    old=serialize(source_info['tensors'])
    new=serialize(records)
    temp=MODEL.with_suffix('.staging')
    check(not MODEL.exists() and not temp.exists(),'destination exists')
    full=hashlib.sha256(new)
    original=hashlib.sha256(old)
    with source.open('rb') as inp,temp.open('xb') as out:
        check(inp.read(len(old))==old,'R2 header')
        out.write(new)
        for item,updated in zip(source_info['tensors'],records):
            name=item['name']
            remaining=item['bytes']
            while remaining:
                block=inp.read(min(4<<20,remaining))
                check(len(block)>0,'R2 EOF')
                original.update(block)
                if name not in replacements:
                    full.update(block)
                    out.write(block)
                remaining-=len(block)
            if name in replacements:
                patch=(STAGE/(name+'.bin')).read_bytes()
                check(len(patch)==updated['bytes'] and hashlib.sha256(patch).hexdigest()==updated['sha256'],name+' fragment')
                out.write(patch);full.update(patch)
        check(inp.read(1)==b'' and original.hexdigest()==R2_HASH,'R2 complete hash')
        out.flush();os.fsync(out.fileno())
    size=len(new)+sum(t['bytes'] for t in records)
    payload=sum(t['bytes'] for t in records if t['name']!='token_embd.weight')
    check(temp.stat().st_size==size and digest(temp)==full.hexdigest(),'final checksum')
    directory=GGUFFile(temp)
    check(directory.data_start==len(new) and len(directory.tensors)==731,'GGUF layout')
    for t,expected in zip(directory.tensors,records):
        check(t.name==expected['name'] and t.type_id==expected['q'] and t.expected_bytes()==expected['bytes'] and list(t.shape)==expected['shape'],'layout '+t.name)
    report=dict(model=TITLE,recipe='bf16-r3-attention-output',base_sha256=R2_HASH,reference_sha256=GSQ_HASH,sha256=full.hexdigest(),
                source=manifest['repo'],revision=manifest['sha'],file_size=size,gpu_tensor_bytes=payload,
                tensor_count=731,tensors=records,copied=679,replaced=len(replacements),
                attention_audit_sha256=digest(D/'attention-audit.json'))
    json_write(MODEL.with_suffix('.json'),report)
    shutil.copyfile(R/'chat_template.jinja',MODEL.with_suffix('.jinja'))
    temp.rename(MODEL)
    log('Built',MODEL,full.hexdigest(),size,payload)
if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--smoke',action='store_true')
    parser.add_argument('--r2',type=Path)
    parser.add_argument('--gsq',type=Path)
    args=parser.parse_args()
    if args.smoke:
        for k in (256, 4096):
            w=np.random.default_rng(37).standard_normal((17,k),dtype=np.float32)*np.float32(.01)
            w[0]=0
            w[1]=np.abs(w[1])
            w[2]=-np.abs(w[2])
            raw=fit(w)
            estimate=decode(14,k,raw)
            check(np.array_equal(raw,fit(w)), 'unstable Q6 encoding')
            check(not np.any(estimate[0]), 'zero row changed')
            check(err(w,estimate)['l2']<.025, 'unexpected Q6 error')
        log('Q6 readback OK')
        sys.exit(0)
    if not args.r2 or not args.gsq:
        parser.error('expected --r2 and --gsq')
    check(args.r2.resolve() != MODEL.resolve(), 'run R3 in its own directory')
    check(not MODEL.exists() and not MODEL.with_suffix('.staging').exists(), 'destination exists')
    assemble(args.r2,build_parts(args.gsq))
