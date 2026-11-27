"""Summary statistics of the AMI reference transcripts for ES2002a-d.

Usage: python scripts/explore_reference.py data/ami/annotations
"""
import xml.etree.ElementTree as ET, collections, re, sys
from pathlib import Path
A = Path(sys.argv[1])
NS = '{http://nite.sourceforge.net/}'
FILL = {'um','uh','mm','hmm','mm-hmm','uh-huh','er','erm','ah','oh','huh','mm-mm','uh-uh','eh','ooh','hm'}
DEIX = {'this','that','these','those','here','there','it','one'}
tags_all = collections.Counter()
for m in 'abcd':
    mid = f'ES2002{m}'
    rows=[]; tags=collections.Counter(); notime=0
    for spk in 'ABCD':
        root = ET.parse(A/f'words/{mid}.{spk}.words.xml').getroot()
        for el in root:
            tag = el.tag.replace(NS,'nite:'); tags[tag]+=1
            if tag=='w' and el.get('punc')!='true':
                st=el.get('starttime'); en=el.get('endtime')
                if st is None or en is None: notime+=1; continue
                rows.append((float(st),float(en),spk,el.text, el.attrib))
    tags_all.update(tags)
    rows.sort()
    words=[r[3].lower() for r in rows]
    n=len(words); fill=sum(w in FILL for w in words)
    spk=collections.Counter(r[2] for r in rows)
    end=max(r[1] for r in rows); start=min(r[0] for r in rows)
    # overlap: fraction of words whose span overlaps another speaker's word
    ov=0; active=[]
    for s,e,sp,_,_ in rows:
        active=[x for x in active if x[1]>s]
        if any(x[2]!=sp for x in active): ov+=1
        active.append((s,e,sp))
    zero=sum(1 for r in rows if r[1]-r[0]<=0)
    deix=collections.Counter(w for w in words if w in DEIX)
    extra_attr=collections.Counter(k for r in rows for k in r[4] if k not in ('starttime','endtime') and not k.startswith(NS))
    print(f'{mid}: words={n} speech span {start:.0f}-{end:.0f}s ({(end-start)/60:.1f} min) words/spk={dict(spk)}')
    print(f'   fillers={fill} ({100*fill/n:.1f}%)  top fillers={collections.Counter(w for w in words if w in FILL).most_common(6)}')
    print(f'   words missing times={notime} zero-duration words={zero}  words overlapping another speaker={ov} ({100*ov/n:.1f}%)')
    print(f'   deictic counts={dict(deix)}')
    print(f'   element types={dict(tags)}  extra word attrs={dict(extra_attr)}')
# odd tokens
allw=collections.Counter()
for m in 'abcd':
    for spk in 'ABCD':
        for el in ET.parse(A/f'words/ES2002{m}.{spk}.words.xml').getroot():
            if el.tag=='w' and el.get('punc')!='true': allw[el.text]+=1
odd=[w for w in allw if re.search(r"[^A-Za-z'\-]",w)]
print('tokens with digits/odd chars:', odd[:40])
print('hyphen/apostrophe examples:', [w for w in allw if '-' in w][:20], [w for w in allw if "'" in w][:15])
print('vocalsound types:')
vt=collections.Counter(); other=collections.Counter()
for m in 'abcd':
    for spk in 'ABCD':
        for el in ET.parse(A/f'words/ES2002{m}.{spk}.words.xml').getroot():
            if el.tag=='vocalsound': vt[el.get('type')]+=1
            elif el.tag!='w': other[(el.tag, tuple(sorted(el.attrib)))]+=1
print(vt.most_common()); print(other.most_common(10))
