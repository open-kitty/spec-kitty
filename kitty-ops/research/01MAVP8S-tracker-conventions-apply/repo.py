import sys; sys.path.insert(0,'/tmp/claude-0/s/112650175616/scratchpad/apply')
from ops import *
def nums(repo,label): return [i['number'] for i in carriers(repo,label)]
def retire(repo,label):
    n=nums(repo,label); strip(repo,label,n); delete(repo,label); return len(n)
R={}
# Core
r='spec-kitty'; L=labels(r)
ensure(r,L,'domain:governance-provider','1D76DB','Governance provider seam: core/governance_provider.py, core/charter_provider.py and the Charter client pin')
ensure(r,L,'design-spike','FBCA04','Design or research needed before implementation (absorbed research)')
n=nums(r,'research'); add(r,'design-spike',n); strip(r,'research',n); delete(r,'research'); R['spec-kitty research→design-spike']=n
# Charter
R['charter documentation']=retire('spec-kitty-charter','documentation')
# doc-kitty
r='doc-kitty'; L=labels(r)
for name,d in [('domain:rendering','Layouts, components, styles, themes, diagrams, navigation and print/PDF'),
 ('domain:content-pipeline','Loaders, remark/rehype plugins, generated reference, validators and scaffold'),
 ('domain:agent-surfaces','llms.txt, the agent API, the OKF export and the MCP server (mcp/)'),
 ('domain:ci','Workflows, deploy and release'),('domain:own-docs',"Doc Kitty's own site/, docs/ and doctrine/")]:
    ensure(r,L,name,'1D76DB',d)
ensure(r,L,'design-spike','FBCA04','Design or research needed before implementation')
TYPE={'bug':'Bug','enhancement':'Feature','chore':'Task','documentation':'Task'}
for k,t in TYPE.items():
    cs=carriers(r,k)
    typed=0
    for i in cs:
        if not i.get('type') and 'pull_request' not in i: settype(r,i['number'],t); typed+=1
    strip(r,k,[i['number'] for i in cs]); delete(r,k); R[f'doc-kitty {k}']=(len(cs),f'typed {typed}')
for k in ['from:ci','from:controller','from:groom','from:implementer','from:merge','from:qa','from:review','from:squad','needs:implementer','needs:merger','qa:hold','ready-for-squad','squad:exhausted','squad:majors','squad:passed','squad:running','ci:green','ci:red','status:claimed','taken-by-human','track:convergence','severity:major','severity:minor','question','invalid','wontfix','help wanted','epic']:
    R[f'doc-kitty {k}']=retire(r,k)
# Events
r='spec-kitty-events'
n=nums(r,'from:squad'); add(r,'follow-up',n); strip(r,'from:squad',n); delete(r,'from:squad'); R['events from:squad→follow-up']=n
for k in ['domain:events','__groom_probe__','base:stale','ci:green','ci:red','from:groom','goal:live-work-now','hold:review','mvp','needs:implementer','p1-decision:close-if-stale','p1-decision:defer','p1-decision:keep','p1-decision:split','p1:verified','ready-for-squad','squad:majors','squad:running','stage:accepted','stage:implemented','stage:merged','stage:verified','documentation','invalid','wontfix','question','help wanted']:
    R[f'events {k}']=retire(r,k)
L=labels(r); ensure(r,L,'pr:pause-ci',None,'Pauses CI on this PR (pr-pause-ci.yml); remove the label to resume')
import json; print(json.dumps(R,indent=0))
