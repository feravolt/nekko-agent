"""Build the standalone Atomic Muse text model from pinned, verified BF16 tensors."""
import sys, argparse, shutil
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from quant_bf16 import *
from bf16_source import *
from native_dialogs import render

MODEL=D/(TITLE+'.gguf')
RECIPE='bf16-ru-cov160-r2'
# Relative reconstruction importance. Tuned for a dense gated FFN and the
# narrow KV bottleneck. Use measured throughput only for the RX tie breaker.
PRIORITY={'attn_q':.60,'attn_gate':.26,'attn_output':.88,'ffn_gate':1.0,
          'ffn_up':1.00,'ffn_down':1.76,'attn_k':1.,'attn_v':1.}
def plan(i,scores):
    # Fixed upper bound on each block prevents early layers spending the full
    # model budget. Reserve additional precision at either end of the stack.
    budget=178950000-(4*H+256)*4
    best=None
    for choices in itertools.product(*[list(group) for group in scores.values()]):
        picked={k:scores[k][q] for k,q in zip(scores,choices)}
        size=sum(p['size'] for p in picked.values())
        if size>budget:continue
        cost=sum(PRIORITY[k]*p['loss'] for k,p in picked.items())
        ns=sum(p['ns'] for p in picked.values())
        score=cost*(ns/530000.)**.55
        rank=(score,ns,size)
        if best is None or rank<best[0]:
            best=(rank,dict(zip(scores,choices)))
    check(best is not None,'no layer plan')
    return best[1]

def save_tensor(key,array,q,shape):
    name=key+'.weight'
    tmp=PARTS/(name+'.tmp')
    dst=PARTS/(name+'.bin')
    contiguous=np.ascontiguousarray(array)
    blocksize={0:1024,30:512,**SIZE}
    expected=math.prod(shape)*blocksize[q]//256
    check(contiguous.nbytes==expected,key+' byte size')
    with tmp.open('wb') as sink:
        contiguous.tofile(sink)
    check(tmp.stat().st_size==expected,name)
    tmp.replace(dst)
    return dict(name=name,shape=shape,q=q,bytes=int(expected),
                sha256=hashlib.sha256(contiguous).hexdigest())

def quant_layer(src,i,inputs,cut,student,segments,pair_mask):
    prefix=f'blk.{i}.'
    output=[]
    scores={}
    info={}
    for key in NORM_KEYS:
        value=read_weight(src,i,key)
        output.append(save_tensor(prefix+key,value,0,[value.size]))
    group={g:Covariance(x,cut) for g,x in inputs.items()}
    group['attn'].product=inputs['mixed']
    group['ffn'].product=inputs['intermediate']
    group['ffn'].pair={}
    for gate,other in [('ffn_gate','ffn_up'),('ffn_up','ffn_gate')]:
        rows=sample_rows(inputs['intermediate'].T,prefix+gate)
        z=inputs['ffn'][:cut]@read_weight(src,i,other)[rows].T
        if other=='ffn_gate':z/=1+np.exp(np.clip(-z,-80,80))
        group['ffn'].pair[gate]=z
    for g,keys in GROUPS.items():
        for k in keys:
            w=read_weight(src,i,k)
            scores[k]=probe(w,k,prefix+k,group[g])
            del w
    selected=plan(i,scores)
    log('Layer plan',i,selected)
    # Propagate the actual quantized path separately from the BF16 teacher.
    # Fit on calibration tokens and probe on a different calibration dialogue.
    projected={}
    current=rms(student,CONFIG['rms_norm_eps'])*read_weight(src,i,'attn_norm')
    for g,keys in GROUPS.items():
        for k in keys:
            t=time.perf_counter()
            w=read_weight(src,i,k)
            q=selected[k]
            fit=scores[k][q]['feedback']
            sub=sample_rows(w,prefix+k)
            refine=True;shift=None;correction=None
            if fit:
                refine,shift,correction=adapt(w,q,group[g],sub,current[pair_mask],segments[0].stop)
            raw,decoded=encode(w,q,group[g],fit,refine,shift)
            projected[k]=current@decoded.T
            performance=compare(w[sub],decoded[sub],group[g])
            check(np.isfinite(performance['train']),'sample consistency '+k)
            metrics=save_tensor(prefix+k,raw,q,list(reversed(w.shape)))
            output.append(metrics)
            info[k]=dict(q=q,feedback=fit,correction=correction,stats=performance,seconds=round(time.perf_counter()-t,3))
            del w,raw,decoded
        if g=='attn':
            current=attend(projected['attn_q'],projected['attn_k'],projected['attn_v'],projected['attn_gate'],segments,CONFIG['layer_types'][i]=='sliding_attention')
        elif g=='mixed':
            student=student+rms(projected['attn_output'],CONFIG['post_norm_eps'])*read_weight(src,i,'post_attention_norm')
            current=rms(student,CONFIG['rms_norm_eps'])*read_weight(src,i,'ffn_norm')
        elif g=='ffn':
            gate=projected['ffn_gate']
            current=(gate/(1+np.exp(np.clip(-gate,-80,80))))*projected['ffn_up']
        else:
            student=student+rms(projected['ffn_down'],CONFIG['post_norm_eps'])*read_weight(src,i,'post_ffw_norm')
        projected.clear()
    elapsed=sum(p['seconds'] for p in info.values())
    log('Encoded layer',i,'quantization seconds',round(elapsed,2),
        'bytes',sum(t['bytes'] for t in output))
    return dict(tensors=output,scores=scores,choices=info),student

def head(src,state,cut,student,train_end):
    weight=src.get('lm_head.weight')
    check(weight.shape==(V,H),'output shape')
    final=final_norm(src)
    x=rms(state,CONFIG['rms_norm_eps'])*final
    cov=Covariance(x,cut)
    rows=sample_rows(weight,'output')
    sample=f32(weight[rows])
    scores=probe(sample,'output','output',cov)
    q=min(scores,key=lambda q:scores[q]['loss']*(scores[q]['ns']**.55))
    fit=scores[q]['feedback']
    refine=True;shift=None;correction=None
    if fit:
        refine,shift,correction=adapt(sample,q,cov,np.arange(len(sample)),rms(student,CONFIG['rms_norm_eps'])*final,train_end)
    log('Output plan',q,fit,scores)
    tmp=PARTS/'output.weight.tmp'
    h=hashlib.sha256()
    with tmp.open('wb') as f:
        for offset in range(0,V,8192):
            w=f32(weight[offset:offset+8192])
            raw,_=encode(w,q,cov,fit,refine,shift)
            h.update(raw);raw.tofile(f)
            if offset%65536==0:log('Output rows',offset+len(w))
    size=H*V//256*SIZE[q]
    check(tmp.stat().st_size==size,'head length')
    tmp.replace(PARTS/'output.weight.bin')
    payload=[dict(name='output.weight',q=q,shape=[H,V],bytes=size,sha256=h.hexdigest()),
             save_tensor('output_norm',final,0,[H])]
    return dict(tensors=payload,choices={'q':q,'feedback':fit,'correction':correction},scores=scores)

def get_text(s):
    data=s.encode('utf8')
    return struct.pack('<Q',len(data))+data
def assemble(src,parts):
    check(not MODEL.exists(),'output already exists')
    metadata=(D/'bf16-meta.bin').read_bytes()
    check(hashlib.sha256(metadata).hexdigest()=='d6dbc4cc4376f079903c6464c1e9afc80863b6d807dfaa14b5e6dd47d2078c52','metadata digest')
    embedding=src.get('model.language_model.embed_tokens.weight')
    check(embedding.shape==(V,H),'embedding layout')
    tables=[dict(name='token_embd.weight',q=30,shape=[H,V],bytes=embedding.nbytes,
                 sha256=hashlib.sha256(embedding).hexdigest())]
    for part in parts:tables.extend(part['tensors'])
    check(len(tables)==len({t['name'] for t in tables})==731,'tensor directory')
    header=b'GGUF'+struct.pack('<IQ',3,len(tables))+metadata
    offset=0
    for t in tables:
        name=t['name'];dims=t['shape']
        check(offset%32==0,name+' alignment')
        header+=get_text(name)+struct.pack('<I'+'Q'*len(dims)+'IQ',len(dims),*dims,t['q'],offset)
        offset+=t['bytes']
    header+=bytes((-len(header))%32)
    temp=MODEL.with_suffix('.gguf.staging')
    digest_total=hashlib.sha256()
    with temp.open('wb') as f:
        f.write(header);digest_total.update(header)
        for t in tables:
            if t['q']==30:
                embedding.tofile(f)
                digest_total.update(embedding)
            else:
                path=PARTS/(t['name']+'.bin')
                check(path.stat().st_size==t['bytes'],str(path))
                test=hashlib.sha256()
                with path.open('rb') as r:
                    for data in iter(lambda:r.read(4<<20),b''):
                        f.write(data);digest_total.update(data);test.update(data)
                check(test.hexdigest()==t['sha256'],'fragment checksum '+t['name'])
        f.flush();os.fsync(f.fileno())
    check(temp.stat().st_size==len(header)+offset and digest(temp)==digest_total.hexdigest(),'GGUF checksum')
    manifest_path=R/'verified.json'
    check(manifest_path.exists(),'Complete BF16 source verification first')
    source=json.loads(manifest_path.read_bytes())
    check(source['shards']==12 and source['revision']==manifest['sha'],'BF16 provenance')
    for item in SOURCES.values():
        if 'lfs' in item:check(source['sha256'][item['rfilename']]==item['lfs']['sha256'],item['rfilename'])
    summary=dict(model=TITLE,recipe=RECIPE,source=manifest['repo'],revision=manifest['sha'],
                 sha256=digest_total.hexdigest(),file_size=temp.stat().st_size,
                 gpu_tensor_bytes=offset-embedding.nbytes,metadata_sha256=hashlib.sha256(metadata).hexdigest(),
                 tensor_count=len(tables),tensors=tables,corpus_sha256=digest(D/'bf16-corpus.txt'),
                 training_tokens=2957,effective_training_tokens=2282,validation_tokens=1059,rank=RANK,
                 bandwidth=BANDWIDTH,priority=PRIORITY,calibration=[{k:v for k,v in p.items() if k in ('scores','choices')} for p in parts])
    json_write(MODEL.with_suffix('.json'),summary)
    shutil.copyfile(R/'chat_template.jinja',MODEL.with_suffix('.jinja'))
    temp.rename(MODEL)
    log('Built',MODEL,summary['sha256'],summary['gpu_tensor_bytes'])

def run(wait,stop):
    PARTS.mkdir(exist_ok=True)
    src=Weights(wait)
    ids,segments,cut,mask,_=render()
    check(hashlib.sha256(ids.tobytes()).hexdigest()=='c076d4ad7b9b27348505f7370826d315cfc3b098e298cfe0d0c480e1d0e83df0','calibration tokens')
    sample=np.r_[mask,np.arange(cut,len(ids))]
    pair_mask=mask[mask<segments[1].stop]
    log('Calibration',cut,'Validation',len(ids)-cut)
    emb=src.get('model.language_model.embed_tokens.weight')
    x=rms(f32(emb[ids]),CONFIG['rms_norm_eps'])
    student=x[:segments[1].stop].copy()
    parts=[]
    for i in range(52):
        save=PARTS/f'layer-{i:02d}.json'
        state=PARTS/f'layer-{i:02d}.npy'
        paired=PARTS/f'student-{i:02d}.npy'
        if save.exists() and state.exists():
            part=json.loads(save.read_bytes())
            check(part['recipe']==RECIPE and part['state']==digest(state),'resume layer')
            x=np.load(state,allow_pickle=False)
            check(part['paired']==digest(paired),'student snapshot')
            student=np.load(paired,allow_pickle=False)
            check(x.shape==(len(ids),H) and np.isfinite(x).all(),'resume state')
            log('Resumed layer',i)
        else:
            buf=[]
            tick=time.monotonic()
            def callback(n,inputs):
                log('BF16 forward',n,'seconds',round(time.monotonic()-tick,2))
                buf.append(quant_layer(src,n,{k:v[sample] for k,v in inputs.items()},len(mask),student,segments[:2],pair_mask))
            x=layer(src,i,x,segments,callback)
            part,student=buf[0]
            np.save(state,x,allow_pickle=False)
            np.save(paired,student,allow_pickle=False)
            part.update(recipe=RECIPE,state=digest(state),paired=digest(paired))
            json_write(save,part)
            log('Completed',i,'seconds',round(time.monotonic()-tick,2))
        parts.append(part)
        if (D/'pause-after-layer').exists():
            log('Checkpoint saved. Remove pause-after-layer before resuming.')
            return
        if i==stop:return
    out=PARTS/'output.json'
    if not out.is_file():
        item=head(src,x[sample],len(mask),student[pair_mask],segments[0].stop)
        json_write(out,item)
    else:item=json.loads(out.read_bytes())
    parts.append(item)
    if wait:
        while not (R/'verified.json').exists():time.sleep(5)
    assemble(src,parts)
if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--wait',action='store_true')
    parser.add_argument('--stop-layer',type=int,default=-1)
    args=parser.parse_args()
    run(args.wait,args.stop_layer)
