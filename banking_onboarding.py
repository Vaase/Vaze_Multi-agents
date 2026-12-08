"""Synthetic banking onboarding demo. Run: streamlit run app.py
Install: pip install streamlit pydantic
Tests: python app.py --test
No real customer data or executable banking actions.
"""
import json, sqlite3, uuid, sys, unittest, os
from pathlib import Path
from datetime import datetime, timezone, date
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field

class Case(BaseModel):
    model_config = ConfigDict(extra='forbid')
    synthetic: Literal[True] = True
    confirmed_fraud: bool = False
    name: str = Field(min_length=1)
    dob: date
    identity_number: str = Field(min_length=1)
    address: str = Field(min_length=1)
    employment: str = Field(min_length=1)
    document_name: str
    document_dob: date
    document_identity: str
    document_address: str
    documents: list[str]
    pep: bool
    sanctions_match: bool
    high_risk_jurisdiction: bool
    source_of_funds_verified: bool

class Finding(BaseModel):
    agent: str
    status: Literal['PASS','EXCEPTION','FAILED']
    evidence: list[str] = Field(min_length=1)
    severity: Literal['LOW','MEDIUM','HIGH'] = 'LOW'
    risk_score: int = Field(default=0, ge=0, le=100)

class Recommendation(BaseModel):
    decision: Literal['Approve','Reject','Refer for manual review']
    reasons: list[str] = Field(min_length=1)

Mode = Literal['Human approval required','Human review only on exception']

SAMPLE = dict(name='Synthetic Customer A', dob='1990-01-01', identity_number='DEMO-001', address='Demo Street 1', employment='Demo Company', document_name='Synthetic Customer A', document_dob='1990-01-01', document_identity='DEMO-001', document_address='Demo Street 1', documents=['identity','address','employment'], pep=False, sanctions_match=False, high_risk_jurisdiction=False, source_of_funds_verified=True)

def finding(agent, issues):
    return Finding(agent=agent,status='EXCEPTION' if issues else 'PASS',evidence=issues or ['All configured synthetic checks passed'], severity='MEDIUM' if issues else 'LOW')

class DocumentAgent:
    name='Document Completeness'
    goal='Establish required synthetic KYC evidence before identity clearance.'
    def run(self, case: Case, prior: list[Finding]) -> Finding:
        return finding(self.name, ['Missing '+d+' document' for d in sorted({'identity','address','employment'}-set(case.documents))])

class IdentityAgent:
    name='Identity Consistency'
    goal='Compare profile with document claims using completeness findings.'
    def run(self, case: Case, prior: list[Finding]) -> Finding:
        if prior[0].status != 'PASS':
            return finding(self.name,['Document completeness not established; identity cannot be cleared'])
        norm=lambda s: ' '.join(s.casefold().split())
        pairs=[('Name',norm(case.name),norm(case.document_name)),('DOB',case.dob,case.document_dob),('Identity number',case.identity_number,case.document_identity),('Address',norm(case.address),norm(case.document_address))]
        return finding(self.name,[label+' mismatch' for label,a,b in pairs if a!=b])

class RiskAgent:
    name='Risk Indicator'
    goal='Assess synthetic AML indicators and upstream KYC exceptions.'
    def run(self, case: Case, prior: list[Finding]) -> Finding:
        checks=[(case.pep,'PEP indicator'),(case.sanctions_match,'Potential sanctions match'),(case.high_risk_jurisdiction,'High-risk jurisdiction indicator'),(not case.source_of_funds_verified,'Source of funds unverified'),(any(f.status!='PASS' for f in prior),'Upstream KYC clearance incomplete')]
        checks.append((case.confirmed_fraud,'Confirmed synthetic fraud'))
        result=finding(self.name,[reason for flag,reason in checks if flag])
        result.risk_score=min(100,sum(weight for (flag,_),weight in zip(checks,[30,60,25,25,20,100]) if flag))
        result.severity='HIGH' if result.risk_score>=60 else ('MEDIUM' if result.risk_score else 'LOW')
        return result

class RecommendationAgent:
    name='Recommendation'
    goal='Aggregate validated evidence into a non-executable recommendation.'
    def run(self, findings: list[Finding]) -> Recommendation:
        reasons=[f'{f.agent}: {e}' for f in findings if f.status!='PASS' for e in f.evidence]
        fraud=any(f.agent=='Risk Indicator' and 'Confirmed synthetic fraud' in f.evidence for f in findings)
        failed=any(f.status=='FAILED' for f in findings)
        return Recommendation(decision='Reject' if fraud and not failed else ('Refer for manual review' if reasons else 'Approve'),reasons=reasons or ['All three synthetic validation stages passed'])

class Supervisor:
    def run(self, case: Case, mode: Mode, fail=False, emit=None):
        trace=[]; findings=[]
        def log(agent,event,detail=''):
            entry=dict(time=datetime.now(timezone.utc).isoformat(),agent=agent,event=event,detail=detail)
            trace.append(entry)
            if emit: emit(entry)
        log('Supervisor','RUNNING')
        for agent in [DocumentAgent(),IdentityAgent(),RiskAgent()]:
            for attempt in range(1,4):
                log(agent.name,'ATTEMPT',str(attempt))
                try:
                    if fail and isinstance(agent,IdentityAgent): raise RuntimeError('Simulated failure')
                    result=Finding.model_validate(agent.run(case,findings))
                    if result.agent!=agent.name or not result.evidence or result.status=='FAILED': raise ValueError('Invalid agent output')
                    findings.append(result); log(agent.name,result.status,'; '.join(result.evidence)); break
                except Exception as exc:
                    log(agent.name,'ERROR',type(exc).__name__)
                    if attempt==3: findings.append(Finding(agent=agent.name,status='FAILED',evidence=['Retry limit reached']))
        for attempt in range(1,4):
            log('Recommendation','ATTEMPT',str(attempt))
            try:
                rec=Recommendation.model_validate(RecommendationAgent().run(findings))
                if len(findings)!=3 or (any(f.status!='PASS' for f in findings) and rec.decision=='Approve') or (rec.decision=='Reject' and (not case.confirmed_fraud or any(f.status=='FAILED' for f in findings))): raise ValueError('Unsafe recommendation')
                break
            except Exception as exc:
                log('Recommendation','ERROR',type(exc).__name__)
                rec=Recommendation(decision='Refer for manual review',reasons=['Recommendation validation failed'])
        log('Recommendation',rec.decision,'; '.join(rec.reasons))
        state='AUTO_CLEARED_DEMO' if mode=='Human review only on exception' and rec.decision=='Approve' else 'AWAITING_HUMAN'
        log('Policy gate',state,'No banking action executed')
        return dict(findings=[f.model_dump() for f in findings],recommendation=rec.model_dump(),state=state,trace=trace,mode=mode)

DB=os.getenv('ONBOARDING_DB','onboarding.db')
def connect():
    db=sqlite3.connect(DB)
    db.execute('CREATE TABLE IF NOT EXISTS reviews (id TEXT PRIMARY KEY, created TEXT, case_json TEXT, result_json TEXT, state TEXT)')
    db.execute('CREATE TABLE IF NOT EXISTS audit (id INTEGER PRIMARY KEY, review_id TEXT, time TEXT, agent TEXT, event TEXT, detail TEXT)')
    return db

def save(case,result):
    rid=str(uuid.uuid4())
    with connect() as db:
        db.execute('INSERT INTO reviews VALUES (?,?,?,?,?)',(rid,datetime.now(timezone.utc).isoformat(),case.model_dump_json(),json.dumps(result),result['state']))
        db.executemany('INSERT INTO audit(review_id,time,agent,event,detail) VALUES (?,?,?,?,?)',[(rid,e['time'],e['agent'],e['event'],e['detail']) for e in result['trace']])
    return rid

def human_decision(rid,decision,reason):
    if decision not in ['HUMAN_APPROVED_DEMO','HUMAN_REJECTED_DEMO'] or not reason.strip(): raise ValueError('Decision and reason required')
    with connect() as db:
        cur=db.execute("UPDATE reviews SET state=? WHERE id=? AND state='AWAITING_HUMAN'",(decision,rid))
        if cur.rowcount!=1: raise ValueError('Review already closed or missing')
        db.execute('INSERT INTO audit(review_id,time,agent,event,detail) VALUES (?,?,?,?,?)',(rid,datetime.now(timezone.utc).isoformat(),'Demo reviewer',decision,reason))

class Tests(unittest.TestCase):
    def test_clean(self):
        self.assertEqual(Supervisor().run(Case(**SAMPLE),'Human review only on exception')['state'],'AUTO_CLEARED_DEMO')
    def test_sanctions(self):
        self.assertEqual(Supervisor().run(Case(**(SAMPLE|{'sanctions_match':True})),'Human review only on exception')['state'],'AWAITING_HUMAN')
    def test_failure(self):
        r=Supervisor().run(Case(**SAMPLE),'Human review only on exception',True)
        self.assertEqual(r['state'],'AWAITING_HUMAN'); self.assertEqual(r['findings'][1]['status'],'FAILED')
    def test_reject_requires_human(self):
        r=Supervisor().run(Case(**(SAMPLE|{'confirmed_fraud':True})),'Human review only on exception')
        self.assertEqual(r['recommendation']['decision'],'Reject'); self.assertEqual(r['state'],'AWAITING_HUMAN')
    def test_missing_document_handoff(self):
        r=Supervisor().run(Case(**(SAMPLE|{'documents':[]})),'Human review only on exception')
        self.assertEqual(r['findings'][1]['status'],'EXCEPTION'); self.assertEqual(r['state'],'AWAITING_HUMAN')
    def test_invalid_output(self):
        from unittest.mock import patch
        with patch.object(IdentityAgent,'run',return_value={}):
            r=Supervisor().run(Case(**SAMPLE),'Human review only on exception')
        self.assertEqual(r['findings'][1]['status'],'FAILED'); self.assertEqual(r['state'],'AWAITING_HUMAN')
    def test_human_gate(self):
        self.assertEqual(Supervisor().run(Case(**SAMPLE),'Human approval required')['state'],'AWAITING_HUMAN')

def main():
    import streamlit as st
    st.set_page_config(page_title='Banking Onboarding Reviewer',layout='wide')
    st.title('Multi-Agent Banking Onboarding Reviewer')
    st.warning('Synthetic data only. Mock AI. No real KYC clearance or account opening.')
    scenario=st.selectbox('Select synthetic case',['Clean','Missing document','Identity mismatch','Risk exception','Confirmed synthetic fraud','Create custom'])
    data=SAMPLE.copy()
    if scenario=='Missing document': data['documents']=['identity']
    if scenario=='Identity mismatch': data['document_name']='Synthetic Customer B'
    if scenario=='Risk exception': data['pep']=True; data['sanctions_match']=True
    if scenario=='Confirmed synthetic fraud': data['confirmed_fraud']=True
    if scenario=='Create custom': data['name']='Synthetic New Customer'
    upload=st.file_uploader('Upload synthetic case JSON',type=['json'],accept_mulitple_files=True)
    if upload:
        try: data=Case.model_validate_json(upload.getvalue()).model_dump(mode='json')
        except Exception as exc: st.error('Invalid upload: '+str(exc)); return
    raw=st.text_area('Create or edit case JSON',json.dumps(data,indent=2),height=420,key='case_'+scenario+str(upload.file_id if upload else ''))
    mode=st.radio('Autonomy mode',['Human approval required','Human review only on exception'])
    fail=st.checkbox('Simulate identity agent failure')
    synthetic_confirmed=st.checkbox('I confirm this case contains only fictional data')
    if st.button('Run agent review',type='primary',disabled=not synthetic_confirmed):
        try:
            case=Case.model_validate_json(raw)
            with st.status('Executing workflow',expanded=True) as status:
                result=Supervisor().run(case,mode,fail,lambda e: st.write(e['agent'],e['event'],e['detail']))
                rid=save(case,result); status.update(label='Workflow finished',state='complete')
            st.session_state['review_id']=rid
        except Exception as exc: st.error(str(exc))
    with connect() as db:
        rows=db.execute('SELECT id,created,state FROM reviews ORDER BY created DESC').fetchall()
    if not rows: return
    ids=[r[0] for r in rows]; selected=st.session_state.get('review_id',ids[0])
    rid=st.selectbox('Review history',ids,index=ids.index(selected) if selected in ids else 0,format_func=lambda x: next(f'{r[1][:19]} | {r[2]} | {x[:8]}' for r in rows if r[0]==x),key='history_'+selected)
    with connect() as db:
        payload,state=db.execute('SELECT result_json,state FROM reviews WHERE id=?',(rid,)).fetchone()
        audit=db.execute('SELECT time,agent,event,detail FROM audit WHERE review_id=? ORDER BY id',(rid,)).fetchall()
    result=json.loads(payload)
    st.subheader('Final recommendation: '+result['recommendation']['decision']); st.write('Workflow state:',state)
    st.write(result['recommendation']['reasons'])
    st.subheader('Agent findings'); st.dataframe(result['findings'],use_container_width=True)
    st.subheader('Execution trace'); st.dataframe([dict(zip(['Time','Agent','Event','Detail'],r)) for r in audit],use_container_width=True)
    if state=='AWAITING_HUMAN':
        with st.form('human_'+rid):
            decision=st.radio('Human decision',['HUMAN_APPROVED_DEMO','HUMAN_REJECTED_DEMO']); reason=st.text_area('Decision justification')
            if st.form_submit_button('Record human decision'):
                try: human_decision(rid,decision,reason); st.rerun()
                except ValueError as exc: st.error(str(exc))
    st.download_button('Export audit JSON',json.dumps({'review_id':rid,'state':state,'result':result,'audit':audit},indent=2),file_name='review.json')

README = """# Multi-Agent Banking Onboarding Case Reviewer

## Setup
Python 3.10+, pip install streamlit pydantic (Pydantic v2 required).
Run python app.py --init to generate submission support files.
Run python app.py --test, then python -m streamlit run app.py.
Optional: set ONBOARDING_DB in the shell to change the SQLite path.

## Architecture and responsibilities
Streamlit presentation calls a Python supervisor and SQLite persistence layer.
Document agent checks required evidence; identity agent consumes document findings;
risk agent consumes upstream findings and synthetic AML indicators; recommendation
agent aggregates typed findings. Pydantic validates case and agent outputs.
The supervisor executes bounded stages with three attempts per agent, validates
recommendations, and terminates in a simulated clearance or human review state.
Human decisions are separate from recommendations and recorded with justification.

## Completed functionality
Create/edit/upload/select synthetic JSON, KYC and AML checks, risk scoring,
Approve/Reject/Refer recommendations, two autonomy modes, retries, audit history,
JSON export and automated tests. Confirmed fictional fraud can recommend rejection;
no rejection is automatically executed. No real banking actions exist.

## Assumptions and limitations
Individual onboarding only; employment/company is a text field. All rules and
risk weights are illustrative, not bank policy. Mock AI is deterministic, not an
LLM. Document metadata is supplied, not OCR-verified. No actual screening.
Python-only implementation intentionally deviates from mandatory React, Node.js
and TypeScript. UI and service layers are logically separated in one source file.
Audit is local SQLite, not immutable; workflow is synchronous, not crash-resumable.

## Security and productionisation
Use only fictional data; confirmation is not a reliable PII detector. Add SSO,
RBAC, encryption, retention controls, input limits, secure document storage,
trusted KYC/AML integrations, versioned policies, durable queues, idempotency,
transactional checkpoints, monitoring and tamper-evident audit before production.
Validate against bank policy and applicable regulation with compliance owners.

## Progressive autonomy
Start with mandatory human approval; measure false clearances and reviewer
agreement in shadow mode. Permit narrowly scoped low-risk clearance only after
formal approval and monitoring. Escalate missing evidence, failures, sanctions,
PEP and other exceptions. Use kill switches, rollback and periodic sampling.
Keep actual account-opening actions behind independent authorization controls.

## AI disclosure and repository
ChatGPT generated the initial implementation and documentation. Candidate must
record their actual personal decisions, changes and validation; do not claim
unperformed work. Create repository at the start of the assessment, share screen,
commit actual milestones, and push to the repository shared with the interviewer.
"""

def init_files():
    files={'README.md':README,'.env.example':'ONBOARDING_DB=onboarding.db\n',
           'requirements.txt':'streamlit>=1.32,<2\npydantic>=2,<3\n',
           '.gitignore':'__pycache__/\n.venv/\n.env\n*.db\n*.db-*\n',
           'samples.json':json.dumps([SAMPLE,SAMPLE|{'documents':[]},SAMPLE|{'document_name':'Synthetic B'},SAMPLE|{'pep':True},SAMPLE|{'confirmed_fraud':True}],indent=2)}
    for name,content in files.items():
        path=Path(name)
        if not path.exists(): path.write_text(content,encoding='utf-8')
    Path('sample_case.json').write_text(json.dumps(SAMPLE,indent=2),encoding='utf-8')
    print('Submission support files generated.')

if __name__=='__main__':
    if '--test' in sys.argv: unittest.main(argv=[sys.argv[0]])
    elif '--init' in sys.argv: init_files()
    else: main()
