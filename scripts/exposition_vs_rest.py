"""Is Bach's exposition dissonance a property of the whole fugue? Compare it with the rest of the piece.

    python scripts/exposition_vs_rest.py   (uses runs/arm-{dev,test}-soft-bach.csv; writes /tmp/full-*.csv)
"""
import sys, os, statistics
sys.path.insert(0,'.'); sys.path.insert(0,'scripts')
from fugue_research.ingest import read_pieces
from fugue_research.rates import compute_rates, RateOptions
from compare_arms import read, DISSONANCE, source
from subject_features import spearman
L=os.path.expanduser('~/mnt/Projects/fugue-lab'); C='node '+os.path.expanduser('~/scratch/out/src/cli/fugue-cli.js')
pieces={p['id']:p for p in read_pieces('data/processed/mcma-fugues.jsonl') if 'error' not in p}
for split in ['dev','test']:
    expo={source(r):r for r in read(f'runs/arm-{split}-soft-bach.csv')}
    ps=[pieces[i] for i in expo]
    compute_rates(ps, L, f'/tmp/full-{split}', RateOptions(), C, 'full')
    full={r['id']:r for r in read(f'/tmp/full-{split}.csv')}
    rows=[]
    for i,e in expo.items():
        f=full[i]
        ce=sum(float(e['n_'+k]) for k in DISSONANCE); cf=sum(float(f['n_'+k]) for k in DISSONANCE)
        be,bf=float(e['bars']),float(f['bars'])
        if bf-be<4: continue
        rows.append((int(e['voices']), ce/be, (cf-ce)/(bf-be)))
    for nv in sorted({r[0] for r in rows}):
        sub=[r for r in rows if r[0]==nv]
        if len(sub)>=4: print(split, nv, 'voices', len(sub), 'expo vs rest of fugue spearman', round(spearman([r[1] for r in sub],[r[2] for r in sub]),2), 'means', round(statistics.mean(r[1] for r in sub),2), round(statistics.mean(r[2] for r in sub),2))
    m={nv:(statistics.mean(r[1] for r in rows if r[0]==nv), statistics.mean(r[2] for r in rows if r[0]==nv)) for nv in {r[0] for r in rows}}
    print(split,'pooled centred', len(rows), round(spearman([r[1]-m[r[0]][0] for r in rows],[r[2]-m[r[0]][1] for r in rows]),2))
