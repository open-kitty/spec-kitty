import sys; sys.path.insert(0,'/tmp/claude-0/s/112650175616/scratchpad/apply')
from ops import *
HOME='Right home is open-kitty/{r}; transfer pending. Remove once moved.'
SHARED={
 'status:triage':('FBCA04','New, untriaged work; set by the filer or the issue form, removed by triage'),
 'status:ready':('0E8A16','Triaged, de-duplicated, no pending decision; ready to pick up'),
 'status:blocked':('000000','Blocked on something a native blocked_by link cannot name (external or non-issue); prefer blocked_by'),
 'status:deferred':('C2E0C6',"Open, not scheduled; the body's 'Reopen when:' line names the trigger"),
 'priority:P0':('B60205','Bug: release-blocking defect (operator escalates only). Feature/Task: top-priority planned work'),
 'priority:P1':('D93F0B','High: next-up stabilization / release-confidence work'),
 'priority:P2':('FBCA04','Planned work; the provisional default'),
 'priority:P3':('6E7781','Backlog / needs reconfirmation'),
 'triage:maybe-duplicate':('FBCA04',"Suspected duplicate pending confirmation (vs confirmed 'duplicate')"),
 'triage:needs-revision':('FBCA04','Scope/spec needs rework before action'),
 'triage:stale':('FBCA04','Reproduce and close if no longer valid'),
 'triage:repro-needed':('FBCA04','Reported against behavior that may already be fixed; needs live re-reproduction before implementing'),
 'triage:needs-investigation':('FBCA04','Root cause not yet adjudicated; needs an investigation pass before it can be homed'),
 'triage:needs-decision':('FBCA04','A human must make a call before anyone implements; the body states the options'),
 'follow-up':('EDEDED','Filed by a mission or squad as follow-up to landed work; assessed individually, no auto-close'),
 'duplicate':('CFD3D7','This issue or pull request already exists'),
 'good first issue':('7057FF','A good entry point into the codebase; low customer/blast-radius impact — not a difficulty signal.'),
}
HOMES={'home:core':'spec-kitty','home:charter':'spec-kitty-charter','home:open-packs':'open-packs','home:events':'spec-kitty-events','home:wayfinder':'wayfinder','home:doc-kitty':'doc-kitty'}
for h,r in HOMES.items(): SHARED[h]=('5319E7',HOME.format(r=r))
TRIAGE_CODE=['triage:repro-needed','triage:needs-investigation']
def apply_shared(repo, skip=(), keep_desc=()):
    L=labels(repo)
    for n,(c,d) in SHARED.items():
        if n in skip: continue
        if n not in L and n in ('duplicate','good first issue'): continue   # optional; never create
        ensure(repo,L,n,c,None if n in keep_desc else d)
    for n in ('pr:pause-ci','pr:p0-repro'):
        if n in L: ensure(repo,L,n,'B60205',None)
if __name__=='__main__':
    repo=sys.argv[1]
    skip=set(); keep=set()
    if repo=='wayfinder': skip={'duplicate',*TRIAGE_CODE}
    if repo=='spec-kitty-charter': keep={'follow-up'}   # Charter's 21-day rule lives in its description
    apply_shared(repo,skip,keep)
