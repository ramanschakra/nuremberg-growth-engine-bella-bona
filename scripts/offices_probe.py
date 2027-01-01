from engine import run, score, identify as I, fetch
import re
from concurrent.futures import ThreadPoolExecutor
r=run.load("20261229-084043"); S=run.STORE; cfg=run.config()
def tot(c): 
    T=[score.number(e['value']) for e in c['evidence'] if e['field']=='headcount_total' and score.number(e['value'])]; return min(T) if T else 0
C=[c for c in r['companies'] if c['status']=='confirmed' and tot(c)>=50 and not any(e['field']=='headcount_local' for e in c['evidence'])]
LOC=re.compile(r"standort|niederlassung|location|filial|kontakt|contact|office",re.I)
def one(c):
    hq=I.head_office_here(S,c,r['city'],r['radius']); home=fetch.page(S,c['home']); P=set()
    urls=[u for u,l in home.get('links',[]) if LOC.search(u+l) and fetch.host(u)==fetch.host(c['home'])]
    urls=list(dict.fromkeys(urls))[:4]
    for u in [c['impressum']]+urls:
        for a in I.addresses(fetch.page(S,u).get('text','')): P.add(a['plz'])
    n=max((e.get('n') or 0 for e in c['evidence'] if e['field'] in('locations','headcount_total')),default=0)
    return c['name'],hq,tot(c),n,len(P),bool(urls),next((e['value'] for e in c['evidence'] if e['field']=='industry'),None)
with ThreadPoolExecutor(8) as ex: R=list(ex.map(one,C))
L=[x for x in R if x[1]]
print(len(C),'have a total >=50 and no local number;',len(L),'have their registered office here')
for x in sorted(L,key=lambda x:-x[2]): 
    n=max(x[3],x[4],1); print(x[0][:42],x[2:],'worst',int(x[2]*.9/n),sep=' | ')
