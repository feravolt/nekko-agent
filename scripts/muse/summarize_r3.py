"""Cross-check held-out IDs and BF16 rows before merging R3 and earlier evidence."""
import json,math,argparse
from pathlib import Path
D=Path(__file__).resolve().parent
def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--previous',type=Path,required=True,help='R2 held-out.json')
    args=parser.parse_args()
    old=json.loads(args.previous.read_bytes())
    new=json.loads((D/'held-out.json').read_bytes())
    audit=json.loads((D/'attention-audit.json').read_bytes())
    if len(audit)!=52:raise ValueError('incomplete attention audit')
    if new['teacher']['sha256']!=old['teacher']['sha256']:raise ValueError('teacher source changed')
    rows=new['r3']['weight_rows_hash']
    for name,run in list(old.items())+list(new.items()):
        if run['tokens']!=old['teacher']['tokens']:raise ValueError(name+' different tokens')
        if name!='teacher' and run['weight_rows_hash']!=rows:raise ValueError(name+' different source weight rows')
    diff=max(abs(old['teacher']['nll'][k]-new['teacher']['nll'][k]) for k in old['teacher']['nll'])
    if diff>.0001:raise ValueError('teacher NLL mismatch')
    def full(key):
        return math.sqrt(sum(t[key]['error'] for t in audit)/sum(t[key]['energy'] for t in audit))
    wins=[1-t['candidate']['l2']/t['reference']['l2'] for t in audit]
    if min(wins)<=0:raise ValueError('non-improving layer')
    result=dict(**old,r3=new['r3'],r3_teacher=new['teacher'],max_teacher_nll_delta=diff,
        full_attention=dict(gs_q6k=full('reference'),r3=full('candidate'),n_values=sum(math.prod(t['shape']) for t in audit),
            min_relative_gain=min(wins),max_relative_gain=max(wins)))
    (D/'paired-r3.json').write_text(json.dumps(result,indent=1)+'\n','utf8')
    for name in ['gsq','r1','r2','r3']:
        r=result[name]
        print(name,r['nll']['combined'],r['weights']['all']['pooled_relative_l2'],r['mean_relative_layer_mse'],r['metrics']['combined'])
    print('Full attention',result['full_attention'],'teacher_delta',diff)
if __name__=='__main__':main()
