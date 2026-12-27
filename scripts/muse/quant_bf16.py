"""CPU mixed IQ quantizer from full-precision inputs, with low-rank Hessian error feedback."""
import sys, os, ctypes as ct, itertools, math, hashlib, struct, time
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from bf16_source import *
SIZE={8:272,10:84,11:110,14:210,16:66,17:74,18:98,21:110,22:82,42:72}
BANDWIDTH={8:210.1,10:252.8,11:335.9,14:323.0,16:276.4,17:284.2,18:338.4,21:363.6,22:309.1,42:284.4}
NAMES_Q={8:'Q8_0',10:'Q2_K',11:'Q3_K',14:'Q6_K',16:'IQ2_XXS',17:'IQ2_XS',18:'IQ3_XXS',21:'IQ3_S',22:'IQ2_S',42:'Q2_0'}
NORM_KEYS=['attn_norm','attn_q_norm','attn_k_norm','post_attention_norm','ffn_norm','post_ffw_norm']
GROUPS={'attn':['attn_q','attn_gate','attn_k','attn_v'],'mixed':['attn_output'],'ffn':['ffn_gate','ffn_up'],'intermediate':['ffn_down']}
QTYPES={'attn_q':[18,21],'attn_gate':[22,18],'attn_k':[8],'attn_v':[8],
        'attn_output':[21],'ffn_gate':[22,18],'ffn_up':[22,18],'ffn_down':[18,21],'output':[11,21]}
RANK=160
SAMPLE=192

dll=ct.CDLL(str(D/'directquant.dll'))
IP=ct.c_void_p
dll.pack_rows.argtypes=[ct.c_int]*4+[IP]*4+[ct.c_float]
dll.pack_rows.restype=ct.c_int
def pack(w,q,im,refine):
    n,k=w.shape
    check(w.dtype==im.dtype==np.float32 and im.shape==(k,) and w.flags.c_contiguous and im.flags.c_contiguous and k%256==0,'input buffer layout')
    out=np.empty((n,k//256*SIZE[q]),np.uint8)
    x=np.empty_like(w)
    stride=dll.pack_rows(q,n,k,THREADS,w.ctypes.data,out.ctypes.data,x.ctypes.data,im.ctypes.data,refine)
    check(stride==out.shape[1] and np.isfinite(x).all(),'packing '+str(q))
    return out,x
class Covariance:
    """Approximate E[x x^T] = diag(d)+C^T C, C drawn only from calibration inputs."""
    def __init__(self,x,cut,rank=RANK):
        t,k=x.shape
        check(k%256==0 and 0<cut<t and np.isfinite(x).all(),'training layout')
        self.x=x
        self.cut=cut
        train=x[:cut]
        length=np.maximum(np.linalg.norm(train,axis=1),np.float32(1e-12))
        weights=np.minimum(1,np.float32(4)*np.median(length)/length).astype('f4')
        a=train*(weights/np.float32(np.sqrt(cut)))[:,None]
        diag=np.sum(a*a,axis=0)
        mean=float(np.mean(diag))
        check(mean>0 and np.isfinite(mean),'activation energy')
        # Preserve dominant correlations. A deterministic Gaussian range sketch
        # and one power step avoid forming a 19968 x 19968 activation matrix.
        random=np.random.default_rng(20261227)
        self.rank=rank
        y=a@random.standard_normal((k,rank),dtype=np.float32)
        z=np.linalg.qr(y,mode='reduced')[0]
        y=a@(a.T@z)
        z=np.linalg.qr(y,mode='reduced')[0]
        c=np.ascontiguousarray((z.T@a)*np.float32(.925))
        residual=diag-np.sum(c*c,axis=0)
        ridge=np.maximum(residual,np.float32(.075)*diag)+np.float32(.04*mean)
        im=np.ascontiguousarray((diag+np.float32(.04*mean))/np.float32(mean),dtype=np.float32)
        self.im=im
        self.diag=ridge
        self.proj=np.ascontiguousarray(z.T*(weights/np.float32(np.sqrt(cut))))
        # Solve from the last group to the first. For a previous projection
        # residual e, e @ solve(I+C D^-1 C^T, C D^-1) is its ridge correction.
        self.groups=[]
        gram=np.eye(rank,dtype=np.float64)
        for j in reversed(range(0,k,256)):
            s=slice(j,j+256)
            part=np.ascontiguousarray(c[:,s],np.float64)
            weighted=part/ridge[s]
            gram+=weighted@part.T
            projection=np.linalg.solve(gram,weighted).astype('f4')
            self.groups.append((s,part.T.astype('f4',order='C'),projection))
        self.groups.reverse()
def refine_scales(w,q,out,recon,err,cov):
    # Coordinate descent for fixed code words. At each step minimize the
    # projection residual of the entire row, not just a diagonal block.
    check(q in (11,18,21,22),'scale format')
    stride=SIZE[q]//2
    scales=out.view('<f2')[:,(stride-1 if q==11 else 0)::stride]
    check(scales.shape==(len(w),len(cov.groups)),'scale stride')
    for j in range(len(cov.groups)-1,-1,-1):
        s,c,_=cov.groups[j]
        r=recon[:,s]
        u=r@c
        prior=r*cov.diag[s]
        numerator=np.einsum('ij,ij->i',w[:,s]-r,prior)+np.einsum('ij,ij->i',err,u)
        denom=np.einsum('ij,ij->i',r,prior)+np.einsum('ij,ij->i',u,u)
        delta=.85*np.clip(numerator/np.maximum(denom,1e-20),-.16,.16)
        before=scales[:,j].astype('f4')
        after=(before*(1+delta)).astype('<f2')
        actual=np.divide(after,before,out=np.ones_like(before),where=before!=0)-1
        # Rounding to FP16 should never increase the quadratic error.
        keep=actual*(2*numerator-actual*denom)>0
        scales[:,j]=np.where(keep,after,before)
        actual=np.where(keep,actual,0)[:,None]
        err-=actual*u
        r*=1+actual

def encode(w,q,cov,feedback=True,refine=True,shift=None):
    n,k=w.shape
    check(w.dtype==np.float32 and w.flags.c_contiguous and np.isfinite(w).all(),'input matrix')
    if q==8 or not feedback:
        return pack(w,q,cov.im,0)
    out=np.empty((n,k//256*SIZE[q]),np.uint8)
    recon=np.empty_like(w)
    err=np.zeros((n,cov.rank),np.float32) if shift is None else w@shift
    for j,(s,c,p) in enumerate(cov.groups):
        source=w[:,s]
        corrected=source+err@p
        payload,decoded=pack(corrected,q,cov.im[s],.80)
        out[:,j*SIZE[q]:(j+1)*SIZE[q]]=payload
        recon[:,s]=decoded
        err+=(source-decoded)@c
    if refine:refine_scales(w,q,out,recon,err,cov)
    return out,recon
def compare(w,recon,cov):
    err=w-recon
    energy=np.sum(w*w,dtype=np.float64)
    d=np.sum(err*err,dtype=np.float64)
    pred=cov.x@w.T
    delta=cov.x@err.T
    def ratio(s):
        return float(np.sum(delta[s]*delta[s],dtype=np.float64)/max(np.sum(pred[s]*pred[s],dtype=np.float64),1e-30))
    return {'weight':float(d/max(energy,1e-30)),'train':ratio(slice(None,cov.cut)),'holdout':ratio(slice(cov.cut,None))}
def sample_rows(w,key):
    rng=np.random.default_rng(int.from_bytes(hashlib.sha256(key.encode()).digest()[:4],'little'))
    return np.sort(rng.choice(w.shape[0],size=min(SAMPLE,w.shape[0]),replace=False))
def gated_error(sample,rec,rows,key,cov):
    # Compare the actual product seen by FFN down or the output projection.
    if key not in ('attn_gate','ffn_gate','ffn_up') or not hasattr(cov,'product'):return None
    original=cov.product[:cov.cut,rows]
    inputs=cov.x[:cov.cut]
    a=inputs@sample.T
    b=inputs@rec.T
    if key=='attn_gate':
        ratio=(1+np.exp(np.clip(-a,-32,32)))/(1+np.exp(np.clip(-b,-32,32)))
        perturbed=original*ratio
    elif key=='ffn_gate':
        perturbed=(b/(1+np.exp(np.clip(-b,-80,80))))*cov.pair[key][:cov.cut]
    elif key=='ffn_up':
        perturbed=b*cov.pair[key][:cov.cut]
    else:return None
    return float(np.sum((perturbed-original)**2,dtype=np.float64)/max(np.sum(original**2,dtype=np.float64),1e-30))
def probe(w,key,label,cov):
    rows=sample_rows(w,label)
    sample=np.ascontiguousarray(w[rows])
    result={}
    for q in QTYPES[key]:
        _,rec=encode(sample,q,cov,False)
        baseline=compare(sample,rec,cov)
        if q!=8:
            _,rec=encode(sample,q,cov,True)
            fitted=compare(sample,rec,cov)
        else:fitted=baseline
        # Holdout is never part of the objective or the acceptance tests.
        enable=q!=8 and fitted['train']<baseline['train'] and fitted['weight']<=baseline['weight']*1.08
        used=fitted if enable else baseline
        if not enable and q!=8:_,rec=encode(sample,q,cov,False)
        nonlin=gated_error(sample,rec,rows,key,cov)
        loss=used['train']*.78+used['weight']*.22
        if nonlin is not None:loss=.55*loss+.45*nonlin
        result[q]=dict(loss=loss,nonlinear_train=nonlin,feedback=enable,plain=baseline,fitted=fitted,
                      size=w.size//256*SIZE[q],ns=w.size//256*SIZE[q]/BANDWIDTH[q])
    return result
def adapt(w,q,cov,rows,student,train_end):
    # The student is evaluated on two in-corpus dialogues. Estimate the
    # projected discrepancy on the first, select the correction on the second.
    # No final quality-control position is included in either objective.
    check(train_end<len(student)<=cov.cut,'student interval')
    original=cov.x[:train_end]
    delta=original-student[:train_end]
    clip=np.minimum(1.,.6*np.linalg.norm(original,axis=1)/np.maximum(np.linalg.norm(delta,axis=1),1e-12))
    shift=(cov.proj[:,:train_end]@(delta*clip[:,None])).T.copy(order='C')
    sampled=w[rows]
    teacher=cov.x[train_end:len(student)]@sampled.T
    pred=cov.x[:cov.cut]@sampled.T
    def distance(x,y):
        return float(np.sum((x-y)**2,dtype=np.float64)/max(np.sum(x*x,dtype=np.float64),1e-24))
    def loss(candidate):
        paired=distance(teacher,student[train_end:]@candidate.T)
        unpaired=distance(pred,cov.x[:cov.cut]@candidate.T)
        return dict(paired=paired,clean=unpaired,total=paired+.35*unpaired)
    outcomes={'initial':loss(encode(sampled,q,cov,refine=False)[1])}
    outcomes['refined']=loss(encode(sampled,q,cov)[1])
    use_refine=outcomes['refined']['total']<=outcomes['initial']['total']*1.002
    base=outcomes['refined' if use_refine else 'initial']
    chosen=0.;best=base['total']
    if np.any(shift):
        for alpha in (.5,1.5):
            trial=loss(encode(sampled,q,cov,refine=use_refine,shift=shift*np.float32(alpha))[1])
            outcomes[str(alpha)]=trial
            if trial['total']<best*.999 and trial['paired']<base['paired'] and trial['clean']<=base['clean']*1.08:
                best=trial['total'];chosen=alpha
    return use_refine,(shift*np.float32(chosen) if chosen else None),dict(scale=chosen,refine=use_refine,modes=outcomes)
def smoke():
    rnd=np.random.default_rng(33)
    x=rnd.standard_normal((2568,H),dtype=np.float32)
    x+=rnd.standard_normal((2568,24),dtype=np.float32)@rnd.standard_normal((24,H),dtype=np.float32)*np.float32(.15)
    c=Covariance(x,2123)
    log('covariance ready')
    w=rnd.standard_normal((1536,H),dtype=np.float32)*np.float32(.01)
    for q in (8,11,16,17,18,21,22):
        p,r=encode(w[:12],q,c)
        start=time.perf_counter()
        p,r=encode(w,q,c)
        dt=time.perf_counter()-start
        base=compare(w[:128],encode(w[:128],q,c,False)[1],c)
        fit=compare(w[:128],r[:128],c)
        log('Smoke',q,'M/s',round(w.size/dt/1e6,2),'plain',base,'feedback',fit)
if __name__=='__main__':smoke()
