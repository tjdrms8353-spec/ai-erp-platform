
import sys, os; sys.path.insert(0,'.')
os.environ['LLM_PROVIDER']='rules'
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
from app.db.base import Base
import app.db.models  # noqa
eng = create_engine('sqlite://', connect_args={'check_same_thread': False}, poolclass=StaticPool)
Base.metadata.create_all(eng)
db = sessionmaker(bind=eng)()
ok=[]; fail=[]
def chk(name, cond):
    (ok if cond else fail).append(name)

from app.db.models.core.user import User
from app.db.models.core.workspace import Workspace, Membership
from app.core.security import hash_password
u = User(email='t@t.t', password_hash=hash_password('x'), name='t')
db.add(u); db.flush()
ws = Workspace(name='p', type='PERSONAL', owner_id=u.id)
db.add(ws); db.flush()
db.add(Membership(user_id=u.id, workspace_id=ws.id, role='owner'))
db.commit()

from app.db.models.files import UploadedFile
from app.db.models.analysis import AiAnalysis
from app.db.models.mapping import MappingJob
f = UploadedFile(workspace_id=ws.id, uploader_id=u.id, original_name='r.jpg', mime_type='image/jpeg', size=100, sha256='x'*64, storage_path='x')
db.add(f); db.flush()
a = AiAnalysis(workspace_id=ws.id, uploaded_file_id=f.id, ocr_job_id=None, provider='rules', status='completed', schema_version='sv1', extracted_fields={}, analysis_version=1, raw_response={})
db.add(a); db.flush()
m = MappingJob(workspace_id=ws.id, ai_analysis_id=a.id, uploaded_file_id=f.id, status='review', doc_type_code='receipt', target_code='b2c_transaction', direction=None, mapped_data={'amount': {'value': '6500'}, 'type': {'value': 'expense'}}, candidates={}, errors=[], warnings=[], attempt=1)
db.add(m); db.commit()

from app.services.review import service as svc
job, reused = svc.request_review(db, ws.id, u.id, m.id)
chk('create review', job.id is not None)
chk('initial needs_edit', job.status == 'needs_edit')
job2, reused2 = svc.request_review(db, ws.id, u.id, m.id)
chk('reuse', reused2 and job2.id == job.id)

try:
    svc.edit_review(db, ws.id, u.id, job.id, {'sql': 'DROP'}, job.version)
    chk('forbidden blocked', False)
except Exception as e:
    chk('forbidden blocked', getattr(e, 'code', '') == 'EDIT_FORBIDDEN_FIELD')

from app.db.models.b2c.account import PersonalAccount
acc = PersonalAccount(workspace_id=ws.id, name='bank', type='bank', balance=1000000, is_active=True)
db.add(acc); db.commit()
job = svc.edit_review(db, ws.id, u.id, job.id, {'account_id': acc.id, 'amount': '6500', 'type': 'expense'}, job.version)
chk('edit version++', job.version == 2)

try:
    svc.edit_review(db, ws.id, u.id, job.id, {'amount': '1'}, 1)
    chk('stale blocked', False)
except Exception as e:
    chk('stale blocked', getattr(e, 'code', '') == 'REVIEW_VERSION_CONFLICT')

from app.services.review.adapters import register as do_register
try:
    do_register(db, ws.id, u.id, job.id, job.version)
    chk('unapproved blocked', False)
except Exception as e:
    chk('unapproved blocked', getattr(e, 'code', '') == 'NOT_APPROVED')

job = svc.approve(db, ws.id, u.id, job.id, job.version)
chk('approve ok', job.status == 'approved' and job.approved_version == job.version)

job = svc.edit_review(db, ws.id, u.id, job.id, {'memo': 'x'}, job.version)
chk('edit invalidates approval', job.status == 'needs_edit' and job.approved_version is None)

job = svc.approve(db, ws.id, u.id, job.id, job.version)
job = do_register(db, ws.id, u.id, job.id, job.version, 'k1')
chk('registered', job.status == 'registered')
chk('record linked', job.registered_record_type == 'personal_transaction')
bal = float(db.get(PersonalAccount, acc.id).balance)
chk('balance 993500', bal == 993500.0)

job2 = do_register(db, ws.id, u.id, job.id, job.version, 'k1')
chk('idempotent retry', job2.status == 'registered' and job2.registered_record_id == job.registered_record_id)
chk('no double charge', float(db.get(PersonalAccount, acc.id).balance) == 993500.0)

try:
    do_register(db, ws.id, u.id, job.id, job.version, 'k2')
    chk('idem conflict', False)
except Exception as e:
    chk('idem conflict', getattr(e, 'code', '') == 'IDEMPOTENCY_CONFLICT')

print('PASS', len(ok), 'FAIL', len(fail))
for f2 in fail: print(' FAIL:', f2)
