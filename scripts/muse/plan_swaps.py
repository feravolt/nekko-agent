"""Rank alternate matrix types using saved training probes; does not touch weights."""
from pathlib import Path
import argparse,json
D=Path(__file__).resolve().parent
def estimates(summary,bw):
    out=[]
    for i,block in enumerate(summary['calibration'][:52]):
        for key,current in block['choices'].items():
            choices=block['scores'][key]
            q=str(current['q'])
            if q not in bw: continue
            before=choices[q]
            for p,alternative in choices.items():
                if p==q or p not in bw:continue
                delta=before['size']-alternative['size']
                saving=before['size']/bw[q]-alternative['size']/bw[p]
                if min(delta,saving)<=0:continue
                penalty=(alternative['loss']-before['loss'])*summary['priority'][key]
                out.append(dict(layer=i,projection=key,before=int(q),after=int(p),bytes=delta,
                                estimate_ns=saving,training_loss_delta=penalty,loss_per_us=penalty*1000/saving))
    return sorted(out,key=lambda x:x['loss_per_us'])
if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('manifest',type=Path)
    p.add_argument('--bandwidth',type=Path,help='JSON mapping ggml type number to effective GB/s')
    p.add_argument('--limit',type=int,default=16)
    p.add_argument('--projection',choices=['attn_q','attn_gate','ffn_gate','ffn_up','ffn_down'])
    p.add_argument('--out',type=Path)
    args=p.parse_args()
    data=json.loads(args.manifest.read_bytes())
    rates=json.loads(args.bandwidth.read_bytes()) if args.bandwidth else data['bandwidth']
    ranked=estimates(data,rates)
    distinct={}
    for change in ranked:
        if not args.projection or args.projection==change['projection']:
            distinct.setdefault((change['layer'],change['projection']),change)
    batch=list(distinct.values())[:args.limit]
    result=dict(candidate_sha256=data['sha256'],assumed_bandwidth=rates,changes=batch,
                bytes_saved=sum(x['bytes'] for x in batch),estimated_ms=sum(x['estimate_ns'] for x in batch)/1e6)
    if args.out:
        with args.out.open('x',encoding='utf8') as f:json.dump(result,f,indent=2)
    print(json.dumps(result,indent=2))
