"""Offline replay of OCR assertions and paired timings. Run with Python 3."""
import json,statistics
from pathlib import Path
root=Path(__file__).resolve().parent/'data'
def read(name):
    return json.loads((root/(name+'.json')).read_text())
def check(rows,broken=False):
    target=['Ready','Swiped up','Passed','Ready']
    assert [x['event'] for x in rows]==['open','swipe','tap','tap'][:3 if broken else 4]
    assert [x['expected'] for x in rows]==target[:len(rows)]
    assert [x['observed'] for x in rows]==(target[:2]+['Ready'] if broken else target)
for os in ['ios','android']:
    check(read('before-'+os),True)
    check(read('fixed-'+os))
runs=read('benchmark')
assert len(runs)==16
times=[]
for i in range(1,9):
    pair=[r for r in runs if r['pair']==i]
    modes=['serial','parallel']
    assert [r['mode'] for r in pair]==(modes if i%2 else modes[::-1])
    for r in pair:
        for os in ['Android','iOS']:
            check(r[os])
    times.append([next(r['total_ms'] for r in pair if r['mode']==k) for k in modes])
    print(i,*times[-1])
a,b=map(statistics.median,zip(*times))
print(f'128/128 benchmark checks. Median {a} vs {b} ms. Reduction {100*(1-b/a):.1f}%.')
