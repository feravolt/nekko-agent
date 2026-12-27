"""Recheck the complete pinned BF16 source and all saved artifacts before resumption."""
from pathlib import Path
import sys, hashlib, json
sys.path.insert(0,str(Path(__file__).resolve().parent))
from bf16_source import *
from fetch_bf16 import inspect,verify
def run():
    expected=json.loads((R/'verified.json').read_bytes())
    check(expected['revision']==manifest['sha'],'revision')
    check(len(SOURCES)==len(expected['sha256'])==25,'files')
    src=Weights()
    for name,item in SOURCES.items():
        if name.startswith('model-') and name.endswith('.safetensors'):
            check(item['lfs']['sha256']==expected['sha256'][name],name)
            src.load(name)
        else:
            check(verify(item,R/name)==expected['sha256'][name],name)
    info=inspect()
    check(all(expected[k]==v for k,v in info.items()),'source manifest')
    check(digest(D/'bf16-meta.bin')=='d6dbc4cc4376f079903c6464c1e9afc80863b6d807dfaa14b5e6dd47d2078c52','metadata')
    seen=0
    for file in sorted(PARTS.glob('layer-??.json')):
        state=json.loads(file.read_bytes());i=int(file.stem[-2:])
        check(digest(PARTS/f'layer-{i:02d}.npy')==state['state'],'teacher')
        check(digest(PARTS/f'student-{i:02d}.npy')==state['paired'],'student')
        for t in state['tensors']:
            check(digest(PARTS/(t['name']+'.bin'))==t['sha256'],t['name'])
            seen+=1
    log('Preflight complete',info,'saved tensors',seen)
if __name__=='__main__':run()
