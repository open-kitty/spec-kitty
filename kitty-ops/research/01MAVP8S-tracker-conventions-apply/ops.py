import json, subprocess, sys, urllib.parse, datetime
LOG='/tmp/claude-0/s/112650175616/scratchpad/apply/log.jsonl'
DRY = '--apply' not in sys.argv
def gh(method, path, fields=None, ok404=False):
    cmd=['gh','api','-X',method,path]
    for k,v in (fields or {}).items():
        cmd += (['-f',f'{k}={v}'] if isinstance(v,str) else ['-F',f'{k}={v}'])
    if DRY: print('DRY',method,path,fields or ''); return {}
    r=subprocess.run(cmd,capture_output=True,text=True)
    rec={'t':datetime.datetime.utcnow().isoformat(),'m':method,'p':path,'f':fields,'rc':r.returncode,'err':r.stderr.strip()[:200]}
    open(LOG,'a').write(json.dumps(rec)+'\n')
    if r.returncode and not (ok404 and '404' in r.stderr): print('FAIL',method,path,r.stderr.strip()[:200])
    return json.loads(r.stdout) if r.stdout.strip() else {}
q=lambda s: urllib.parse.quote(s,safe='')
def labels(repo):
    out=[];p=1
    while True:
        d=json.loads(subprocess.run(['gh','api',f'repos/open-kitty/{repo}/labels?per_page=100&page={p}'],capture_output=True,text=True).stdout)
        out+=d
        if len(d)<100: break
        p+=1
    return {l['name']:l for l in out}
def ensure(repo, L, name, color, desc):
    """create or align name/colour/description; desc None keeps current"""
    cur=L.get(name)
    if not cur:
        gh('POST',f'repos/open-kitty/{repo}/labels',{'name':name,'color':color,'description':desc or ''}); print('create',repo,name); return
    f={}
    if color and cur['color'].upper()!=color.upper(): f['color']=color
    if desc is not None and (cur['description'] or '')!=desc: f['description']=desc
    if f: gh('PATCH',f'repos/open-kitty/{repo}/labels/{q(name)}',f); print('align',repo,name,list(f))
def carriers(repo,label):
    out=[];p=1
    while True:
        r=subprocess.run(['gh','api',f'repos/open-kitty/{repo}/issues?state=all&labels={q(label)}&per_page=100&page={p}'],capture_output=True,text=True)
        d=json.loads(r.stdout)
        out+=d
        if len(d)<100: break
        p+=1
    return out
def strip(repo,label,nums):
    for n in nums: gh('DELETE',f'repos/open-kitty/{repo}/issues/{n}/labels/{q(label)}',ok404=True)
def add(repo,label,nums):
    for n in nums: gh('POST',f'repos/open-kitty/{repo}/issues/{n}/labels',{'labels[]':label})
def delete(repo,label):
    c=carriers(repo,label) if not DRY else []
    if c and not DRY: print('REFUSE delete, still carried',repo,label,[i['number'] for i in c]); return
    gh('DELETE',f'repos/open-kitty/{repo}/labels/{q(label)}',ok404=True); print('delete',repo,label)
def settype(repo,n,t): gh('PATCH',f'repos/open-kitty/{repo}/issues/{n}',{'type':t})
