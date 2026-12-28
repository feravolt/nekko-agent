"""Independent held-out comparison. Candidate assembly never reads the comparison models."""
from pathlib import Path
import sys,os,argparse
sys.path.insert(0,str(Path(__file__).resolve().parent))
from verify_bf16 import *
from native_dialogs import render
SIZE.update({19:50,29:56,23:136})
NAMES_Q.update({19:'IQ1_S',29:'IQ1_M',23:'IQ4_XS'})
CACHE=D/'comparison'
EXPECTED={'gsq':'57ed64ed5e718c3b5d2395b802d84fc25dbf389dc672d1bdb80c1828bad43d6f',
          'r1':'e12782a89873dcbbf0160a8cac9e48daa7a13405b61efd6b5880e24b7bf41484'}
def weight_rows(src,layer_id,key,decoded,model):
    # Independent deterministic rows across all three candidates. Never reuse calibration seeds.
    head=key=='output'
    name='output.weight' if head else f'blk.{layer_id}.{key}.weight'
    hf='lm_head.weight' if head else f'model.language_model.layers.{layer_id}.{NAMES[key]}.weight'
    source_weights=src.get(hf)
    n,k=source_weights.shape
    seed=hashlib.sha256(('weight-audit-v2:'+name).encode()).digest()
    rng=np.random.default_rng(int.from_bytes(seed[:8],'little'))
    ids=np.sort(rng.choice(n,size=4096 if head else 128,replace=False))
    if head:
        entry,offset=model.records[name]
        q=entry['q']
        raw=np.memmap(model.file,np.uint8,'r',offset=offset,shape=(n,entry['bytes']//n))
        y=decode(q,k,raw[ids])
    else:y=decoded[ids]
    mapped=(ids//128)*128+(ids%128)//2+(ids%2)*64 if key in ('attn_q','attn_k') else ids
    x=f32(source_weights[mapped])
    true2=np.sum(x*x,axis=1,dtype=np.float64)
    err2=np.sum((x-y)**2,axis=1,dtype=np.float64)
    valid=true2>0
    check(np.any(valid) and np.isfinite(err2).all(),'weight audit '+name)
    return dict(name=name,projection=key,q=model.records[name][0]['q'],n=n,k=k,
                rows=len(ids),nonzero=int(valid.sum()),row_hash=hashlib.sha256(ids.astype('<u8').tobytes()).hexdigest(),
                source_hash=hashlib.sha256(x.tobytes()).hexdigest(),
                error2=float(err2.sum()),reference2=float(true2.sum()),
                relative_l2=float(np.sqrt(err2.sum()/true2.sum())),
                mean_row_l2=float(np.sqrt(err2[valid]/true2[valid]).mean()))
def weight_summary(tables):
    def summarize(entries):
        err=sum(t['error2']*t['n']/t['rows'] for t in entries)
        ref=sum(t['reference2']*t['n']/t['rows'] for t in entries)
        total=sum(t['nonzero'] for t in entries)
        return dict(matrices=len(entries),sampled_rows=sum(t['rows'] for t in entries),
                    mean_row_l2=sum(t['nonzero']*t['mean_row_l2'] for t in entries)/total,
                    mean_matrix_l2=sum(t['relative_l2'] for t in entries)/len(entries),
                    pooled_relative_l2=float(np.sqrt(err/ref)))
    check(len(tables)==417 and len(set(t['name'] for t in tables))==417,'matrix count')
    result={key:summarize([t for t in tables if t['projection']==key]) for key in sorted({t['projection'] for t in tables})}
    result['all']=summarize(tables)
    result['blocks']=summarize([t for t in tables if t['projection']!='output'])
    return result
class External(Reader):
    def __init__(self,path):
        self.file=path
        gg=GGUFFile(path)
        self.start=gg.data_start
        check(gg.metadata['general.architecture']=='muse-glimmer' and len(gg.tensors)==731,'not a standard Muse')
        self.records={t.name:(dict(q=t.type_id,shape=t.shape,bytes=t.expected_bytes()),self.start+t.offset) for t in gg.tensors}
def logits(state,model,steps,src):
    if model is None:
        norm=final_norm(src)
        w=src.get('lm_head.weight')
    else:norm=model.value('output_norm.weight')
    h=rms(state[steps],CONFIG['rms_norm_eps'])*norm
    pred=np.empty((len(steps),V),np.float32)
    for start in range(0,V,8192):
        end=min(start+8192,V)
        if model is None:
            slab=np.memmap(w.filename,'<u2','r',offset=w.offset+start*H*2,shape=(end-start,H))
            weight=f32(slab)
            del slab
        else:weight=model.value('output.weight',start,end)
        pred[:,start:end]=h@weight.T
    if model is None:del w
    cap=CONFIG['final_logit_softcapping']
    pred=cap*np.tanh(pred*(CONFIG['output_multiplier']/cap))
    pred-=pred.max(axis=1,keepdims=True)
    pred-=np.log(np.sum(np.exp(pred),axis=1,keepdims=True))
    check(np.isfinite(pred).all(),'invalid logits')
    return pred,h
def measure(label,path,ids,segments,steps,positions):
    model=Reader(path) if label in ('r2', 'r3') else (External(path) if label!='teacher' else None)
    src=Weights()
    if label in ('r2', 'r3'):model.check_source(src)
    tables=[]
    def read_model(_,i,key):
        value=model.value(f'blk.{i}.{key}.weight')
        if value.ndim==2:tables.append(weight_rows(src,i,key,value,model))
        return value
    original=source.read_weight
    snapshot=PARTS/'layer-51.npy'
    deviations=[]
    if label=='teacher' and snapshot.exists():
        check(digest(snapshot)==json.loads((PARTS/'layer-51.json').read_bytes())['state'],'teacher snapshot')
        x=np.load(snapshot,allow_pickle=False)[-len(ids):]
    else:
        emb=model.value('token_embd.weight') if model else src.get('model.language_model.embed_tokens.weight')
        x=rms(f32(emb[ids]),CONFIG['rms_norm_eps'])
        try:
            if model:source.read_weight=read_model
            for i in range(52):
                x=layer(src,i,x,segments,lambda *_:None)
                checkpoint=PARTS/f'layer-{i:02d}.npy'
                rebuilt=CACHE/f'teacher-layer-{i:02d}.npy'
                if not model:
                    np.save(rebuilt,x,allow_pickle=False)
                elif not checkpoint.exists():
                    checkpoint=rebuilt
                if model and checkpoint.exists():
                    teacher=np.load(checkpoint,allow_pickle=False,mmap_mode='r')[-len(ids):][steps]
                    discrepancy=x[steps]-teacher
                    deviations.append(float(np.sum(discrepancy**2,dtype=np.float64)/np.sum(teacher**2,dtype=np.float64)))
                if i%10==0:log(label,'validation layer',i)
        finally:source.read_weight=original
    z,h=logits(x,model,steps,src)
    np.save(CACHE/(label+'.npy'),z,allow_pickle=False)
    np.save(CACHE/(label+'-hidden.npy'),h,allow_pickle=False)
    nll=-z[np.arange(len(steps)),ids[steps+1]]
    checksum=model.info['sha256'] if label in ('r2', 'r3') else digest(path) if path else manifest['sha']
    if label in EXPECTED:check(checksum==EXPECTED[label],label+' checkpoint mismatch')
    report=dict(sha256=checksum,tokens=hashlib.sha256(ids.tobytes()).hexdigest(),layer_errors=deviations,
            nll={k:float(np.mean(nll[idx])) for k,idx in positions.items()})
    if model:
        tables.append(weight_rows(src,None,'output',None,model))
        report['weights']=weight_summary(tables)
        fingerprint=''.join(t['row_hash']+t['source_hash'] for t in sorted(tables,key=lambda x:x['name']))
        report['weight_rows_hash']=hashlib.sha256(fingerprint.encode()).hexdigest()
        json_write(D/(label+'-weight-errors.json'),tables)
    if len(deviations)==52:report['mean_relative_layer_mse']=float(np.mean(deviations))
    json_write(CACHE/(label+'.json'),report)
    log(label,'NLL',report['nll'],'weights',report.get('weights',{}).get('all'))
def compare(positions):
    def load(label):
        return (np.load(CACHE/(label+'.npy'),allow_pickle=False,mmap_mode='r'),
                np.load(CACHE/(label+'-hidden.npy'),allow_pickle=False,mmap_mode='r'),
                json.loads((CACHE/(label+'.json')).read_bytes()))
    a,x,src=load('teacher')
    output=dict(teacher=src)
    fingerprint=None
    for label in ['gsq','r1','r2','r3']:
        if not (CACHE/(label+'.json')).exists():continue
        b,y,report=load(label)
        check(report['tokens']==src['tokens'],'comparison token IDs')
        if fingerprint is None:fingerprint=report['weight_rows_hash']
        check(report['weight_rows_hash']==fingerprint,'different BF16 rows')
        report['metrics']={}
        for k,sl in positions.items():
            la=a[sl];lb=b[sl];ha=x[sl];hb=y[sl]
            report['metrics'][k]=dict(
                count=len(la),top1=int(np.sum(la.argmax(axis=1)==lb.argmax(axis=1))),
                kl=float(np.mean(np.sum(np.exp(la)*(la-lb),axis=1))),
                total_variation=float(.5*np.mean(np.sum(np.abs(np.exp(la)-np.exp(lb)),axis=1))),
                cosine=float(np.mean(np.sum(ha*hb,axis=1)/(np.linalg.norm(ha,axis=1)*np.linalg.norm(hb,axis=1)))))
        output[label]=report;log(label,report['metrics'])
    json_write(D/'held-out.json',output)
    if 'r2' in output or 'r3' in output:json_write(MODEL.with_suffix('.validation.json'),output)
if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--reference',type=Path)
    parser.add_argument('--r1',type=Path)
    parser.add_argument('--teacher',action='store_true')
    rounds = parser.add_mutually_exclusive_group()
    rounds.add_argument('--r2',action='store_true')
    rounds.add_argument('--r3',action='store_true')
    args=parser.parse_args()
    ids,segments,cut,mask,positions=render()
    steps=np.array(sum(positions.values(),[]),np.int32)-cut
    positions={'legacy':slice(0,len(positions['legacy'])),'native':slice(len(positions['legacy']),None),'combined':slice(None)}
    ids=ids[cut:]
    segments=[slice(sl.start-cut,sl.stop-cut) for sl in segments if sl.start>=cut]
    CACHE.mkdir(exist_ok=True)
    def run(label,path):measure(label,path,ids,segments,steps,positions)
    if args.teacher:run('teacher',None)
    if args.r2 or args.r3:
        label = 'r3' if args.r3 else 'r2'
        info = json.loads(MODEL.with_suffix('.json').read_bytes())
        is_attention = info.get('recipe') == 'bf16-r3-attention-output'
        check(is_attention == args.r3, 'wrong checkpoint for ' + label)
        run(label, MODEL)
    if args.reference:run('gsq',args.reference)
    if args.r1:run('r1',args.r1)
    if (CACHE/'teacher.json').exists():compare(positions)
