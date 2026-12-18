import requests,time
S=requests.Session();S.headers.update({'Authorization':'Bearer 40496C26-9BEF-4266-8A27-43C78540F669','User-Agent':'Mozilla/5.0','Accept':'application/json'})
B='https://api.tracx.events/v1'
def page(eid,rid,rk,p):
    for t in range(3):
        try:
            j=S.get(f'{B}/events/{eid}/races/{rid}/rankings/{rk}/results',params={'page':p},timeout=60).json()
            return j
        except Exception: time.sleep(2)
def finishers(eid,rid):
    rks=S.get(f'{B}/events/{eid}/races/{rid}/rankings',timeout=30).json()
    if not isinstance(rks,list) or not rks: return None
    rk=[r for r in rks if not r.get('filters')] or rks; rk=rk[0]['id']
    j=page(eid,rid,rk,1); tp=j['meta']['pagination']['total_pages']
    nf=lambda j:sum(1 for x in j['items'] if x.get('state')=='finished')
    if nf(j)==0: return 0
    lo,hi=1,tp
    while lo<hi:
        m=(lo+hi+1)//2; jm=page(eid,rid,rk,m)
        if nf(jm)>0: lo=m
        else: hi=m-1
        time.sleep(0.1)
    return (lo-1)*15+nf(page(eid,rid,rk,lo))
if __name__=='__main__': print(finishers(1896,5388))
