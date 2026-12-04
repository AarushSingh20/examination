import re
import pytest
from unittest import mock
from datetime import timedelta
from app import create_app
from app.extensions import db
from app.models import Organization, User, Course, Exam, ExamSlot, Question, utcnow

@pytest.fixture
def client():
    app = create_app({'TESTING': True, 'SQLALCHEMY_DATABASE_URI': 'sqlite://', 'JWT_SECRET_KEY': 'test-secret'})
    with app.app_context():
        db.create_all()
        org = Organization(name='Test College', code='TST-0001'); db.session.add(org); db.session.flush()
        admin = User(organization_id=org.id, name='Admin', email='admin@example.com', role='admin'); admin.set_password('Password123')
        examiner = User(organization_id=org.id, name='Teacher', email='teacher@example.com', role='examiner'); examiner.set_password('Password123')
        db.session.add_all([admin, examiner]); db.session.commit()
        test_client = app.test_client()
        test_client.outbox = []   # emails sent by the college verification flow
        with mock.patch('app.college_extras.send_email', lambda to, subject, text, html: test_client.outbox.append((to, text)) or True):
            yield test_client
        db.session.remove()
        db.drop_all()

def auth(client, email='admin@example.com', password='Password123'):
    return {'Authorization': 'Bearer ' + client.post('/api/auth/login',json={'college_code':'TST-0001','email':email,'password':password}).json['access_token']}

def open_exam(client, code='CS101', publish=False, slot=False, hours=1):
    """Course + exam (examiner assigned, one question). Optionally publish and add a slot."""
    admin = auth(client)
    examiner = auth(client, 'teacher@example.com')
    course = client.post('/api/courses', headers=admin, json={'code': code, 'title': 'Course ' + code}).json
    with client.application.app_context():
        examiner_id = User.query.filter_by(role='examiner').first().id
    exam = client.post('/api/exams', headers=admin, json={'title': 'Exam ' + code, 'course_id': course['id'],
                                                           'examiner_id': examiner_id, 'duration_minutes': 60}).json
    question = client.post(f"/api/exams/{exam['id']}/questions", headers=examiner,
                           json={'prompt': '1+1?', 'options': ['2', '3'], 'correct_index': 0, 'marks': 5}).json
    ctx = {'admin': admin, 'examiner': examiner, 'course': course, 'exam': exam, 'question': question}
    if slot:   # an exam cannot be published until a slot is booked
        ctx['slot'] = add_slot(client, admin, exam['id'], hours)
    if publish:
        assert client.patch(f"/api/exams/{exam['id']}/status", headers=admin, json={'status': 'published'}).status_code == 200
    return ctx


def add_slot(client, admin, exam_id, hours=1):
    start = (utcnow() + timedelta(hours=hours)).isoformat() + 'Z'
    r = client.post('/api/slots', headers=admin, json={'exam_id': exam_id, 'starts_at': start, 'capacity': 5})
    assert r.status_code == 201
    return r.json


def join_token(client, headers, exam_id):
    return next(e for e in client.get('/api/exams', headers=headers).json if e['id'] == exam_id)['join_token']


def join_register(client, token, email, roll_no='R1', **extra):
    return client.post(f'/api/join/{token}/register', json={'name': 'Student', 'email': email, 'password': 'Password123',
                                                            'roll_no': roll_no, **extra})


def test_health_and_role_security(client):
    assert client.get('/api/health').json['status'] == 'ok'
    ctx = open_exam(client, publish=True, slot=True)
    token = join_token(client, ctx['admin'], ctx['exam']['id'])
    # Open sign-up is gone, and a client-supplied role is ignored on the join form.
    assert client.post('/api/auth/register', json={'name': 'S', 'email': 'x@example.com', 'password': 'Password123'}).status_code in (404, 405)
    assert join_register(client, token, 's@example.com', role='admin').status_code == 201
    student = auth(client, 's@example.com')
    assert client.get('/api/users', headers=student).status_code == 403
    assert client.post('/api/courses', headers=student, json={'code': 'CS', 'title': 'Course'}).status_code == 403
    assert client.get('/api/auth/me', headers=student).json['role'] == 'student'

def test_course_exam_slot_booking_and_grade(client):
    ctx = open_exam(client)
    admin, exam, course, question = ctx['admin'], ctx['exam'], ctx['course'], ctx['question']
    assert 'correct_index' in question
    refused = client.patch(f"/api/exams/{exam['id']}/status", headers=admin, json={'status': 'published'})
    assert refused.status_code == 400 and 'slot' in refused.json['error'].lower()   # no slot yet: cannot publish
    slot = add_slot(client, admin, exam['id'])
    assert client.patch(f"/api/exams/{exam['id']}/status", headers=admin, json={'status': 'published'}).status_code == 200
    assert slot['capacity'] == 5
    registered = join_register(client, join_token(client, admin, exam['id']), 'student@example.com', 'R2').json
    student = {'Authorization': 'Bearer ' + registered['access_token']}
    booking = client.post('/api/bookings',headers=student,json={'slot_id':slot['id']})
    assert booking.status_code == 201
    assert client.post('/api/bookings',headers=student,json={'slot_id':slot['id']}).status_code == 409
    assert client.get(f"/api/exams/{exam['id']}/questions",headers=student).status_code == 403
    with client.application.app_context():
        s = db.session.get(ExamSlot,slot['id'])
        s.starts_at = utcnow()-timedelta(minutes=1)
        db.session.commit()
    visible = client.get(f"/api/exams/{exam['id']}/questions",headers=student)
    assert visible.status_code == 200
    assert 'correct_index' not in visible.json[0]
    result = client.post(f"/api/bookings/{booking.json['id']}/submit",headers=student,json={'answers':{str(question['id']):0}})
    assert result.status_code == 201
    assert result.json['score'] == 5
    assert client.post(f"/api/bookings/{booking.json['id']}/submit",headers=student,json={'answers':{}}).status_code == 409
    assert client.get('/api/results',headers=student).json[0]['score'] == 5


def last_code(client):
    return re.search(r'\b(\d{6})\b', client.outbox[-1][1]).group(1)


def verify_college(client, registered, email):
    r = client.post('/api/orgs/verify-email', json={'college_code': registered['college_code'], 'email': email, 'code': last_code(client)})
    assert r.status_code == 200, r.json
    return r.json


def register_college(client, name, email):
    r = client.post('/api/orgs/register', json={'college_name': name, 'admin_name': 'Head', 'email': email, 'password': 'Password123'})
    assert r.status_code == 201 and r.json['verification_required'] and 'access_token' not in r.json
    done = verify_college(client, r.json, email)
    return done['college_code'], {'Authorization': 'Bearer ' + done['access_token']}


def test_college_registration_login_roles_and_isolation(client):
    code_a, admin_a = register_college(client, 'Alpha College', 'head@alpha.edu')
    code_b, admin_b = register_college(client, 'Beta Institute', 'head@beta.edu')
    assert code_a != code_b and code_a.startswith('ALP-')

    # Same email can exist in two colleges; login needs the right college code.
    assert client.post('/api/orgs/register', json={'college_name': 'Gamma', 'admin_name': 'X', 'email': 'head@alpha.edu', 'password': 'Password123'}).status_code == 201
    assert client.post('/api/auth/login', json={'college_code': code_b, 'email': 'head@alpha.edu', 'password': 'Password123'}).status_code == 401
    ok = client.post('/api/auth/login', json={'college_code': code_a, 'email': 'head@alpha.edu', 'password': 'Password123', 'role': 'admin'})
    assert ok.status_code == 200 and ok.json['user']['organization']['name'] == 'Alpha College'
    # Picking the wrong role on the login screen is refused by the server.
    assert client.post('/api/auth/login', json={'college_code': code_a, 'email': 'head@alpha.edu', 'password': 'Password123', 'role': 'student'}).status_code == 403

    # Data never crosses colleges.
    course = client.post('/api/courses', headers=admin_a, json={'code': 'CS1', 'title': 'Alpha course'}).json
    assert client.post('/api/courses', headers=admin_b, json={'code': 'CS1', 'title': 'Beta course'}).status_code == 201
    assert [c['title'] for c in client.get('/api/courses', headers=admin_b).json] == ['Beta course']
    assert client.put(f"/api/courses/{course['id']}", headers=admin_b, json={'title': 'hacked'}).status_code == 404
    exam = client.post('/api/exams', headers=admin_a, json={'title': 'E', 'course_id': course['id']}).json
    assert client.post('/api/exams', headers=admin_b, json={'title': 'E', 'course_id': course['id']}).status_code == 400
    assert client.patch(f"/api/exams/{exam['id']}/status", headers=admin_b, json={'status': 'closed'}).status_code == 404
    assert client.get(f"/api/exams/{exam['id']}/questions", headers=admin_b).status_code == 404
    emails = {u['email'] for u in client.get('/api/users', headers=admin_b).json}
    assert emails == {'head@beta.edu'}


def test_join_link_appears_only_after_publish_and_slot(client):
    ctx = open_exam(client)  # draft, question added, examiner assigned
    admin, exam = ctx['admin'], ctx['exam']
    assert join_token(client, admin, exam['id']) is None
    add_slot(client, admin, exam['id'])                      # slot but still a draft: no link
    assert join_token(client, admin, exam['id']) is None
    client.patch(f"/api/exams/{exam['id']}/status", headers=admin, json={'status': 'published'})
    assert join_token(client, admin, exam['id'])             # published + slot: link exists
    assert join_token(client, ctx['examiner'], exam['id'])   # the examiner can see it too

    other = open_exam(client, code='CS202')                   # no slot yet: publishing is refused, so no link
    refused = client.patch(f"/api/exams/{other['exam']['id']}/status", headers=admin, json={'status': 'published'})
    assert refused.status_code == 400 and 'slot' in refused.json['error'].lower()
    assert join_token(client, admin, other['exam']['id']) is None
    add_slot(client, admin, other['exam']['id'], 5)           # slot booked: now it can be published, and the link appears
    assert client.patch(f"/api/exams/{other['exam']['id']}/status", headers=admin, json={'status': 'published'}).status_code == 200
    assert join_token(client, admin, other['exam']['id'])


def test_join_flow_register_enroll_regenerate_and_close(client):
    a = open_exam(client, code='CS101', publish=True, slot=True)
    b = open_exam(client, code='CS202', publish=True, slot=True, hours=5)
    admin = a['admin']
    token = join_token(client, admin, a['exam']['id'])
    token_b = join_token(client, admin, b['exam']['id'])

    info = client.get(f'/api/join/{token}')
    assert info.status_code == 200 and info.json['college']['code'] == 'TST-0001' and info.json['exam']['course_code'] == 'CS101'
    assert client.get('/api/join/not-a-real-token').status_code == 404

    # Register through the link: roll number required, auto-enrolled, sees the exam.
    assert client.post(f'/api/join/{token}/register', json={'name': 'S', 'email': 's@x.com', 'password': 'Password123'}).status_code == 400
    r = join_register(client, token, 's@x.com', '21CS045')
    assert r.status_code == 201 and r.json['user']['roll_no'] == '21CS045'
    student = {'Authorization': 'Bearer ' + r.json['access_token']}
    assert [e['title'] for e in client.get('/api/exams', headers=student).json] == ['Exam CS101']
    assert 'join_token' not in client.get('/api/exams', headers=student).json[0]
    assert join_register(client, token, 's@x.com', '22').status_code == 409      # same email
    assert join_register(client, token, 'other@x.com', '21CS045').status_code == 409  # same roll no

    # An existing student joins a second exam's course with the link.
    assert client.post(f'/api/join/{token_b}/enroll', headers=student).status_code == 200
    assert client.post(f'/api/join/{token_b}/enroll', headers=student).status_code == 200  # idempotent
    assert {e['title'] for e in client.get('/api/exams', headers=student).json} == {'Exam CS101', 'Exam CS202'}
    assert client.post(f'/api/join/{token_b}/enroll', headers=admin).status_code == 403

    # Only an admin of this college can replace a link; the old one dies.
    assert client.post(f"/api/exams/{a['exam']['id']}/join-link/regenerate", headers=a['examiner']).status_code == 403
    _, stranger = register_college(client, 'Other College', 'head@other.edu')
    assert client.post(f"/api/exams/{a['exam']['id']}/join-link/regenerate", headers=stranger).status_code == 404
    new = client.post(f"/api/exams/{a['exam']['id']}/join-link/regenerate", headers=admin).json['join_token']
    assert new != token and client.get(f'/api/join/{token}').status_code == 404

    # Closing the exam closes registration.
    client.patch(f"/api/exams/{a['exam']['id']}/status", headers=admin, json={'status': 'closed'})
    assert client.get(f'/api/join/{new}').status_code == 410
    assert join_register(client, new, 'late@x.com', '99').status_code == 410


def test_exam_roster_enrolled_vs_attended(client):
    ctx = open_exam(client, publish=True, slot=True)
    admin, examiner, exam, slot, question = ctx['admin'], ctx['examiner'], ctx['exam'], ctx['slot'], ctx['question']
    token = join_token(client, admin, exam['id'])
    a = join_register(client, token, 'a@example.com', 'R1').json
    join_register(client, token, 'b@example.com', 'R2')
    a_h = {'Authorization': 'Bearer ' + a['access_token']}
    booking = client.post('/api/bookings', headers=a_h, json={'slot_id': slot['id']}).json
    with client.application.app_context():
        db.session.get(ExamSlot, slot['id']).starts_at = utcnow() - timedelta(minutes=1)
        db.session.commit()
    assert client.post(f"/api/bookings/{booking['id']}/submit", headers=a_h,
                       json={'answers': {str(question['id']): 0}}).status_code == 201

    r = client.get(f"/api/exams/{exam['id']}/roster", headers=examiner).json
    assert {x['roll_no']: x['status'] for x in r['enrolled']} == {'R1': 'Attended', 'R2': 'Not booked'}
    assert [(x['roll_no'], x['score'], x['max_score']) for x in r['attended']] == [('R1', 5, 5)]
    assert client.get(f"/api/exams/{exam['id']}/roster", headers=admin).status_code == 200
    assert client.get(f"/api/exams/{exam['id']}/roster", headers=a_h).status_code == 403
    # Another examiner/college cannot see it.
    _, other = register_college(client, 'Other College', 'o@other.edu')
    assert client.get(f"/api/exams/{exam['id']}/roster", headers=other).status_code == 404


def solo_register(client, email='me@example.com'):
    r = client.post('/api/individual/register', json={'name': 'Solo User', 'email': email, 'password': 'Password123'})
    assert r.status_code == 201
    return {'Authorization': 'Bearer ' + r.json['access_token']}


def test_individual_exam_flow_and_server_side_timer(client):
    me = solo_register(client)
    assert client.post('/api/individual/register', json={'name': 'Dup', 'email': 'me@example.com', 'password': 'Password123'}).status_code == 409
    assert client.post('/api/individual/login', json={'email': 'me@example.com', 'password': 'Password123'}).status_code == 200
    assert client.post('/api/individual/login', json={'email': 'me@example.com', 'password': 'wrong-pass'}).status_code == 401
    # An individual has no access to college screens.
    assert client.get('/api/users', headers=me).status_code == 403
    assert client.get('/api/slots', headers=me).status_code == 403

    exam = client.post('/api/individual/exams', headers=me, json={'title': 'Biology revision'}).json
    eid = exam['id']
    # Cannot be marked ready (or attempted) without questions.
    assert client.post(f'/api/individual/exams/{eid}/ready', headers=me, json={'duration_minutes': 10}).status_code == 409
    assert client.post(f'/api/individual/exams/{eid}/attempts', headers=me).status_code == 409
    q = client.post(f'/api/exams/{eid}/questions', headers=me,
                    json={'prompt': '1+1?', 'options': ['2', '3'], 'correct_index': 0, 'marks': 4})
    assert q.status_code == 201
    assert client.post(f'/api/individual/exams/{eid}/ready', headers=me, json={'duration_minutes': 0}).status_code == 400
    ready = client.post(f'/api/individual/exams/{eid}/ready', headers=me, json={'duration_minutes': 10}).json
    assert ready['status'] == 'ready' and ready['total_marks'] == 4 and ready['duration_minutes'] == 10
    # Locked once ready.
    assert client.post(f'/api/exams/{eid}/questions', headers=me,
                       json={'prompt': 'x', 'options': ['a', 'b'], 'correct_index': 0}).status_code == 409

    # No start time: attempt right away. Answers are not sent to the client.
    a = client.post(f'/api/individual/exams/{eid}/attempts', headers=me).json
    assert 'correct_index' not in a['questions'][0]
    again = client.post(f'/api/individual/exams/{eid}/attempts', headers=me).json
    assert again['id'] == a['id'] and again['expires_at'] == a['expires_at']  # refresh resumes, no extra time
    assert client.get(f"/api/individual/attempts/{a['id']}", headers=me).status_code == 409  # no peeking mid-attempt

    done = client.post(f"/api/individual/attempts/{a['id']}/submit", headers=me, json={'answers': {str(q.json['id']): 0}}).json
    assert done['status'] == 'SUBMITTED' and done['score'] == 4
    assert client.post(f"/api/individual/attempts/{a['id']}/submit", headers=me, json={'answers': {}}).status_code == 409
    review = client.get(f"/api/individual/attempts/{a['id']}", headers=me).json
    assert review['questions'][0]['correct_index'] == 0 and review['questions'][0]['chosen'] == 0

    # Retake, but let the clock run out.
    b = client.post(f'/api/individual/exams/{eid}/attempts', headers=me).json
    assert b['id'] != a['id']
    from app.models import SelfAttempt
    with client.application.app_context():
        row = db.session.get(SelfAttempt, b['id'])
        row.expires_at = utcnow() - timedelta(minutes=5)
        db.session.commit()
    late = client.post(f"/api/individual/attempts/{b['id']}/submit", headers=me, json={'answers': {str(q.json['id']): 0}})
    assert late.status_code == 410
    cards = client.get('/api/individual/exams', headers=me).json
    assert cards[0]['attempts'] == 1 and cards[0]['best_score'] == 4
    assert {x['status'] for x in client.get('/api/individual/attempts', headers=me).json} == {'SUBMITTED', 'EXPIRED'}

    # Someone else cannot touch it.
    other = solo_register(client, 'other@example.com')
    assert client.post(f'/api/individual/exams/{eid}/attempts', headers=other).status_code == 404
    assert client.get(f"/api/individual/attempts/{a['id']}", headers=other).status_code == 404
    assert client.get(f'/api/exams/{eid}/questions', headers=other).status_code == 404


def test_cross_college_and_individual_cannot_reach_each_others_data(client):
    """Every id-based route, probed with another tenant's ids, must refuse."""
    ctx = open_exam(client, publish=True, slot=True)
    eid, cid, qid, sid = ctx['exam']['id'], ctx['course']['id'], ctx['question']['id'], ctx['slot']['id']
    token = join_token(client, ctx['admin'], eid)
    student_a = {'Authorization': 'Bearer ' + join_register(client, token, 'sa@example.com', 'R9').json['access_token']}
    booking = client.post('/api/bookings', headers=student_a, json={'slot_id': sid}).json

    _, admin_b = register_college(client, 'Other College', 'o@other.edu')
    me = solo_register(client, 'solo@example.com')
    for who, h in (('other admin', admin_b), ('individual', me)):
        probes = [
            client.put(f'/api/courses/{cid}', headers=h, json={'code': 'X', 'title': 'Hacked'}),
            client.delete(f'/api/courses/{cid}', headers=h),
            client.patch(f'/api/exams/{eid}', headers=h, json={'title': 'Hacked'}),
            client.patch(f'/api/exams/{eid}/status', headers=h, json={'status': 'closed'}),
            client.get(f'/api/exams/{eid}/questions', headers=h),
            client.post(f'/api/exams/{eid}/questions', headers=h, json={'prompt': 'x', 'options': ['a', 'b'], 'correct_index': 0}),
            client.get(f'/api/exams/{eid}/roster', headers=h),
            client.post(f'/api/exams/{eid}/join-link/regenerate', headers=h),
            client.get(f'/api/exams/{eid}/sources', headers=h),
            client.post(f'/api/exams/{eid}/paper/generate', headers=h, json={'topic': 'abc', 'count': 1, 'source_ids': [1]}),
            client.post(f'/api/exams/{eid}/questions/bulk', headers=h, json={'questions': []}),
            client.post('/api/slots', headers=h, json={'exam_id': eid, 'starts_at': '2099-01-01T00:00:00Z', 'capacity': 5}),
            client.post('/api/bookings', headers=h, json={'slot_id': sid}),
            client.post(f"/api/bookings/{booking['id']}/submit", headers=h, json={'answers': {}}),
            client.post(f'/api/individual/exams/{eid}/attempts', headers=h),
        ]
        assert all(r.status_code in (400, 403, 404) for r in probes), (who, [r.status_code for r in probes])
    # What each can list must not include college A's records.
    assert client.get('/api/exams', headers=admin_b).json == []
    assert client.get('/api/bookings', headers=admin_b).json == []
    assert client.get('/api/results', headers=admin_b).json == []
    assert client.get('/api/users', headers=admin_b).json[0]['email'] == 'o@other.edu'
    assert client.get('/api/exams', headers=me).json == []


def test_inactive_college_token_stops_working_and_headers_are_set(client):
    admin = auth(client)
    r = client.get('/api/auth/me', headers=admin)
    assert r.status_code == 200
    assert r.headers['X-Content-Type-Options'] == 'nosniff' and r.headers['Cache-Control'] == 'no-store'
    with client.application.app_context():
        Organization.query.first().is_active = False
        db.session.commit()
    db.session.expire_all()  # the test fixture shares one session across requests; real requests do not
    assert client.get('/api/auth/me', headers=admin).status_code == 403
    assert client.post('/api/auth/login', json={'college_code': 'TST-0001', 'email': 'admin@example.com', 'password': 'Password123'}).status_code == 401


def test_same_email_in_two_colleges_and_as_individual_stays_separate(client):
    code_b, admin_b = register_college(client, 'College B', 'shared@example.com')
    # The same address in a second college and as an individual account is allowed...
    assert client.post('/api/orgs/register', json={'college_name': 'College C', 'admin_name': 'H', 'email': 'shared@example.com', 'password': 'Password123'}).status_code == 201
    solo = solo_register(client, 'shared@example.com')
    # ...and each sign-in lands in exactly one workspace.
    c = client.post('/api/auth/login', json={'college_code': code_b, 'email': 'shared@example.com', 'password': 'Password123'}).json
    assert c['user']['role'] == 'admin' and c['user']['organization']['code'] == code_b
    assert client.get('/api/auth/me', headers=solo).json['role'] == 'individual'
    # But never twice inside one workspace.
    assert client.post('/api/individual/register', json={'name': 'Dup', 'email': 'shared@example.com', 'password': 'Password123'}).status_code == 409


def test_change_password_logs_out_other_sessions(client):
    old = auth(client)
    other_device = auth(client)
    assert client.post('/api/auth/change-password', headers=old, json={'current_password': 'wrong', 'new_password': 'NewPassword9'}).status_code == 400
    assert client.post('/api/auth/change-password', headers=old, json={'current_password': 'Password123', 'new_password': 'short'}).status_code == 400
    assert client.post('/api/auth/change-password', headers=old, json={'current_password': 'Password123', 'new_password': 'Password123'}).status_code == 400
    import time; time.sleep(1.1)  # token issue time has one-second resolution
    r = client.post('/api/auth/change-password', headers=old, json={'current_password': 'Password123', 'new_password': 'NewPassword9'})
    assert r.status_code == 200
    assert client.get('/api/auth/me', headers=other_device).status_code == 401       # old sessions end
    assert client.get('/api/auth/me', headers={'Authorization': 'Bearer ' + r.json['access_token']}).status_code == 200
    assert client.post('/api/auth/login', json={'college_code': 'TST-0001', 'email': 'admin@example.com', 'password': 'Password123'}).status_code == 401
    assert client.post('/api/auth/login', json={'college_code': 'TST-0001', 'email': 'admin@example.com', 'password': 'NewPassword9'}).status_code == 200


def test_forgot_and_reset_password_flow(client, monkeypatch):
    sent = []
    monkeypatch.setattr('app.accounts.send_email', lambda to, subject, text, html: sent.append((to, text)) or True)
    solo_register(client, 'forgetful@example.com')
    ask = lambda **b: client.post('/api/auth/forgot-password', json=b)

    # Same answer whether or not the account exists; mail goes only to real accounts.
    a = ask(college_code='TST-0001', email='teacher@example.com')
    b = ask(college_code='TST-0001', email='nobody@example.com')
    assert a.status_code == b.status_code == 200 and a.json == b.json
    assert [to for to, _ in sent] == ['teacher@example.com']
    ask(email='forgetful@example.com')                       # individual: no college code
    assert sent[-1][0] == 'forgetful@example.com'
    ask(college_code='TST-0001', email='forgetful@example.com')   # individual is not a college user
    assert len(sent) == 2

    import re
    token = re.search(r'/reset-password/(\S+)', sent[0][1]).group(1)
    assert client.post('/api/auth/reset-password', json={'token': token, 'new_password': 'short'}).status_code == 400
    assert client.post('/api/auth/reset-password', json={'token': 'not-a-token', 'new_password': 'BrandNew123'}).status_code == 400
    assert client.post('/api/auth/reset-password', json={'token': token, 'new_password': 'BrandNew123'}).status_code == 200
    assert client.post('/api/auth/reset-password', json={'token': token, 'new_password': 'Another12345'}).status_code == 400  # one use only
    assert client.post('/api/auth/login', json={'college_code': 'TST-0001', 'email': 'teacher@example.com', 'password': 'BrandNew123'}).status_code == 200

    # A newer request cancels the older link; expired links are refused.
    ask(college_code='TST-0001', email='teacher@example.com'); first = re.search(r'/reset-password/(\S+)', sent[-1][1]).group(1)
    ask(college_code='TST-0001', email='teacher@example.com'); second = re.search(r'/reset-password/(\S+)', sent[-1][1]).group(1)
    assert client.post('/api/auth/reset-password', json={'token': first, 'new_password': 'Whatever1234'}).status_code == 400
    from app.models import PasswordReset
    with client.application.app_context():
        for row in PasswordReset.query.filter_by(used_at=None):
            row.expires_at = utcnow() - timedelta(minutes=1)
        db.session.commit()
    assert client.post('/api/auth/reset-password', json={'token': second, 'new_password': 'Whatever1234'}).status_code == 400


def test_google_sign_in_for_individuals(client, monkeypatch):
    claims = {'email': 'gina@example.com', 'sub': 'g-123', 'name': 'Gina G', 'email_verified': 'true'}
    monkeypatch.setattr('app.accounts.verify_google_credential', lambda c: claims if c == 'good-credential-token-0123456789' else None)
    go = lambda c='good-credential-token-0123456789': client.post('/api/individual/google', json={'credential': c})
    assert go('bad').status_code == 401
    first = go()
    assert first.status_code == 200 and first.json['user']['role'] == 'individual' and first.json['user']['email'] == 'gina@example.com'
    h = {'Authorization': 'Bearer ' + first.json['access_token']}
    assert client.get('/api/individual/exams', headers=h).status_code == 200
    assert go().json['user']['id'] == first.json['user']['id']                 # same account next time
    # Password sign-in is impossible until she sets one.
    assert client.post('/api/individual/login', json={'email': 'gina@example.com', 'password': 'anything-guessed'}).status_code == 401
    assert client.get('/api/auth/me', headers=h).json['has_password'] is False
    # She can choose a first password without a "current" one; after that it is required.
    assert client.post('/api/auth/change-password', headers=h, json={'new_password': 'short'}).status_code == 400
    import time; time.sleep(1.1)
    set_first = client.post('/api/auth/change-password', headers=h, json={'new_password': 'MyOwnPass123'})
    assert set_first.status_code == 200
    h2 = {'Authorization': 'Bearer ' + set_first.json['access_token']}
    assert client.get('/api/auth/me', headers=h2).json['has_password'] is True
    assert client.post('/api/individual/login', json={'email': 'gina@example.com', 'password': 'MyOwnPass123'}).status_code == 200
    assert client.post('/api/auth/change-password', headers=h2, json={'new_password': 'Another12345'}).status_code == 400

    # Pre-hijack: someone registered the victim's address with their own password first.
    claims.update(email='victim@example.com', sub='g-999')
    client.post('/api/individual/register', json={'name': 'Attacker', 'email': 'victim@example.com', 'password': 'AttackerPass1'})
    assert go().status_code == 200
    assert client.post('/api/individual/login', json={'email': 'victim@example.com', 'password': 'AttackerPass1'}).status_code == 401

    # Verification itself: wrong audience, missing client id and unverified email are refused.
    from app import accounts
    monkeypatch.undo()
    monkeypatch.delenv('GOOGLE_CLIENT_ID', raising=False)                 # a developer's local .env may set it
    assert accounts.verify_google_credential('x' * 50) is None            # GOOGLE_CLIENT_ID not configured
    assert client.get('/api/public-config').json == {'google_client_id': None}


def test_individual_delete_account_and_pdf_expiry(client, monkeypatch):
    from datetime import timedelta
    from app.models import SourceDocument, SourceChunk, SelfAttempt, PasswordReset
    from app import retention, routes, accounts
    sent, removed = [], []
    monkeypatch.setattr(accounts, 'send_email', lambda to, subject, text, html: sent.append(text) or True)
    monkeypatch.setattr(retention, 'delete_storage_object', lambda key: removed.append(key))

    r = client.post('/api/individual/register', json={'name': 'Del', 'email': 'del@example.com', 'password': 'Password123'})
    h = {'Authorization': 'Bearer ' + r.json['access_token']}
    other = client.post('/api/individual/register', json={'name': 'Keep', 'email': 'keep@example.com', 'password': 'Password123'})
    exam = client.post('/api/individual/exams', headers=h, json={'title': 'Mine', 'duration_minutes': 10}).json
    with client.application.app_context():
        uid = r.json['user']['id']
        old = SourceDocument(exam_id=exam['id'], uploaded_by=uid, original_filename='old.pdf', storage_key='k/old',
                             sha256='a' * 64, page_count=1, created_at=utcnow() - timedelta(days=31))
        new = SourceDocument(exam_id=exam['id'], uploaded_by=uid, original_filename='new.pdf', storage_key='k/new',
                             sha256='b' * 64, page_count=1)
        db.session.add_all([old, new]); db.session.commit()

    # Listing shows an expiry date and lazily removes the 31-day-old PDF everywhere.
    listing = client.get(f"/api/exams/{exam['id']}/sources", headers=h).json
    assert [s['filename'] for s in listing] == ['new.pdf'] and listing[0]['expires_at'].endswith('Z')
    assert removed == ['k/old']

    # Only individuals can delete; nothing happens until the emailed link is used.
    assert client.post('/api/auth/delete-account/request', headers=auth(client)).status_code == 403
    assert client.post('/api/auth/delete-account/request', headers=h).status_code == 400          # password required
    assert client.post('/api/auth/delete-account/request', headers=h, json={'password': 'wrong-one'}).status_code == 400
    assert sent == []
    assert client.post('/api/auth/delete-account/request', headers=h, json={'password': 'Password123'}).status_code == 200
    assert 'confirm-delete/' in sent[0]
    token = sent[0].split('confirm-delete/')[1].split()[0]
    assert client.post('/api/auth/delete-account/confirm', json={'token': 'wrong'}).status_code == 400
    # A password-reset token must not delete an account.
    client.post('/api/auth/forgot-password', json={'email': 'del@example.com'})
    assert client.get('/api/auth/me', headers=h).status_code == 200

    assert client.post('/api/auth/delete-account/confirm', json={'token': token}).status_code == 200
    assert client.post('/api/auth/delete-account/confirm', json={'token': token}).status_code == 400  # single use
    assert 'k/new' in removed
    db.session.expire_all()
    with client.application.app_context():
        assert User.query.filter_by(email='del@example.com').first() is None
        assert SourceDocument.query.count() == 0 and SourceChunk.query.count() == 0
        assert Exam.query.filter_by(title='Mine').count() == 0
        assert PasswordReset.query.count() == 0
        assert Organization.query.filter(Organization.code.like('SOLO-%')).count() == 1   # the other person's
    assert client.post('/api/individual/login', json={'email': 'del@example.com', 'password': 'Password123'}).status_code == 401
    assert client.get('/api/individual/exams', headers={'Authorization': 'Bearer ' + other.json['access_token']}).status_code == 200

    # Storage failure keeps the account so nothing is orphaned.
    r2 = client.post('/api/individual/register', json={'name': 'Two', 'email': 'two@example.com', 'password': 'Password123'})
    h2 = {'Authorization': 'Bearer ' + r2.json['access_token']}
    e2 = client.post('/api/individual/exams', headers=h2, json={'title': 'T2', 'duration_minutes': 10}).json
    with client.application.app_context():
        db.session.add(SourceDocument(exam_id=e2['id'], uploaded_by=r2.json['user']['id'], original_filename='x.pdf',
                                      storage_key='k/x', sha256='c' * 64, page_count=1)); db.session.commit()
    monkeypatch.setattr(retention, 'delete_storage_object', lambda key: (_ for _ in ()).throw(RuntimeError('down')))
    client.post('/api/auth/delete-account/request', headers=h2, json={'password': 'Password123'})
    t2 = sent[-1].split('confirm-delete/')[1].split()[0]
    assert client.post('/api/auth/delete-account/confirm', json={'token': t2}).status_code == 502
    assert client.post('/api/individual/login', json={'email': 'two@example.com', 'password': 'Password123'}).status_code == 200


def test_admin_reset_and_college_member_delete_and_tab_switches(client, monkeypatch):
    from app import accounts
    from app.models import Submission, Booking, Enrollment, Availability
    sent = []
    monkeypatch.setattr(accounts, 'send_email', lambda to, subject, text, html: sent.append(text) or True)
    ctx = open_exam(client, 'PROC1', publish=True, slot=True)
    token = client.get('/api/exams', headers=ctx['admin']).json[0]['join_token']
    assert join_register(client, token, 'stu@example.com').status_code == 201
    stu = auth(client, 'stu@example.com')
    with client.application.app_context():
        stu_id = User.query.filter_by(email='stu@example.com').first().id
        admin_id = User.query.filter_by(role='admin').first().id
        teacher_id = User.query.filter_by(role='examiner').first().id

    # Admin reset: only admins, only students/examiners of the same college, never admins.
    assert client.post(f'/api/users/{stu_id}/reset-password', headers=stu).status_code == 403
    assert client.post(f'/api/users/{admin_id}/reset-password', headers=ctx['admin']).status_code == 404
    import time; time.sleep(1.1)
    reset = client.post(f'/api/users/{stu_id}/reset-password', headers=ctx['admin'])
    assert reset.status_code == 200
    temp = reset.json['temporary_password']
    assert len(temp) == 12 and 'password_hash' not in str(reset.json['user'])
    assert client.get('/api/dashboard', headers=stu).status_code == 401        # old session is signed out
    assert client.post('/api/auth/login', json={'college_code': 'TST-0001', 'email': 'stu@example.com', 'password': 'Password123'}).status_code == 401
    assert client.post('/api/auth/login', json={'college_code': 'TST-0001', 'email': 'stu@example.com', 'password': temp}).status_code == 200
    stu = auth(client, 'stu@example.com', temp)

    # Tab switches are stored with the submission and shown to the examiner.
    slot = ctx['slot']
    booking = client.post('/api/bookings', headers=stu, json={'slot_id': slot['id']}).json
    with client.application.app_context():
        db.session.get(ExamSlot, slot['id']).starts_at = utcnow() - timedelta(minutes=1)
        db.session.commit()
    done = client.post(f"/api/bookings/{booking['id']}/submit", headers=stu,
                       json={'answers': {str(ctx['question']['id']): 0}, 'tab_switches': 3})
    assert done.status_code == 201, done.json
    roster = client.get(f"/api/exams/{ctx['exam']['id']}/roster", headers=ctx['examiner']).json
    assert roster['attended'][0]['tab_switches'] == 3

    # Students delete themselves (password + emailed link); admins cannot.
    assert client.post('/api/auth/delete-account/request', headers=ctx['admin'], json={'password': 'Password123'}).status_code == 403
    assert client.post('/api/auth/delete-account/request', headers=stu, json={'password': temp}).status_code == 200
    t = sent[-1].split('confirm-delete/')[1].split()[0]
    assert client.post('/api/auth/delete-account/confirm', json={'token': t}).status_code == 200
    with client.application.app_context():
        assert User.query.filter_by(email='stu@example.com').first() is None
        assert Submission.query.count() == 0 and Booking.query.count() == 0 and Enrollment.query.count() == 0
        assert User.query.filter_by(role='admin').count() == 1                    # college itself stays
        assert Exam.query.count() == 1 and Question.query.count() == 1

    # An examiner leaves: their exams become unassigned instead of disappearing.
    ex = ctx['examiner']
    assert client.post('/api/auth/delete-account/request', headers=ex, json={'password': 'Password123'}).status_code == 200
    t = sent[-1].split('confirm-delete/')[1].split()[0]
    assert client.post('/api/auth/delete-account/confirm', json={'token': t}).status_code == 200
    with client.application.app_context():
        assert User.query.filter_by(email='teacher@example.com').first() is None
        assert Exam.query.first().examiner_id is None


def test_college_admin_must_verify_email_before_signing_in(client):
    body = {'college_name': 'Verify College', 'admin_name': 'Head', 'email': 'head@verify.edu', 'password': 'Password123'}
    r = client.post('/api/orgs/register', json=body)
    assert r.status_code == 201 and r.json['verification_required'] is True
    code = r.json['college_code']
    assert client.outbox[-1][0] == 'head@verify.edu'
    good = last_code(client)

    # Cannot sign in yet, and the answer tells the app to show the code screen.
    blocked = client.post('/api/auth/login', json={'college_code': code, 'email': 'head@verify.edu', 'password': 'Password123'})
    assert blocked.status_code == 403 and blocked.json['verification_required'] is True

    # A wrong code is refused; five wrong codes burn the code.
    wrong = '000000' if good != '000000' else '111111'
    for _ in range(5):
        assert client.post('/api/orgs/verify-email', json={'college_code': code, 'email': 'head@verify.edu', 'code': wrong}).status_code == 400
    assert client.post('/api/orgs/verify-email', json={'college_code': code, 'email': 'head@verify.edu', 'code': good}).status_code == 429

    # A new code replaces the old one and works.
    assert client.post('/api/orgs/resend-code', json={'college_code': code, 'email': 'head@verify.edu'}).status_code == 200
    fresh = last_code(client)
    ok = client.post('/api/orgs/verify-email', json={'college_code': code, 'email': 'head@verify.edu', 'code': fresh})
    assert ok.status_code == 200 and ok.json['user']['role'] == 'admin'
    assert client.get('/api/auth/me', headers={'Authorization': 'Bearer ' + ok.json['access_token']}).status_code == 200
    # Signing in now works; the same code cannot be used twice.
    assert client.post('/api/auth/login', json={'college_code': code, 'email': 'head@verify.edu', 'password': 'Password123'}).status_code == 200
    assert client.post('/api/orgs/verify-email', json={'college_code': code, 'email': 'head@verify.edu', 'code': fresh}).status_code == 400


def test_unverified_college_is_removed_and_unsendable_email_creates_nothing(client, monkeypatch):
    from app import retention
    r = client.post('/api/orgs/register', json={'college_name': 'Ghost College', 'admin_name': 'G', 'email': 'g@ghost.edu', 'password': 'Password123'})
    assert r.status_code == 201
    with client.application.app_context():
        Organization.query.filter_by(name='Ghost College').first().created_at = utcnow() - timedelta(hours=25)
        db.session.commit()
        assert retention.purge_unverified_colleges() == 1
        assert Organization.query.filter_by(name='Ghost College').first() is None
    # If the email cannot be sent, nothing is left behind.
    monkeypatch.setattr('app.college_extras.send_email', lambda *a: False)
    monkeypatch.delenv('FLASK_DEBUG', raising=False)
    r = client.post('/api/orgs/register', json={'college_name': 'No Mail College', 'admin_name': 'N', 'email': 'n@nomail.edu', 'password': 'Password123'})
    assert r.status_code == 503
    with client.application.app_context():
        assert Organization.query.filter_by(name='No Mail College').first() is None
        assert User.query.filter_by(email='n@nomail.edu').first() is None


def _png_bytes(size=(600, 300), color=(20, 120, 60, 255)):
    from io import BytesIO
    from PIL import Image
    out = BytesIO()
    Image.new('RGBA', size, color).save(out, 'PNG')
    return out.getvalue()


def test_college_logo_upload_show_and_remove(client):
    from io import BytesIO
    from PIL import Image
    admin = auth(client)
    teacher = auth(client, 'teacher@example.com')
    assert client.get('/api/org/logo', headers=admin).status_code == 404
    assert client.get('/api/auth/me', headers=admin).json['organization']['has_logo'] is False

    # Only admins upload; bad files are refused.
    assert client.put('/api/org/logo', headers=teacher, data={'logo': (BytesIO(_png_bytes()), 'l.png')}, content_type='multipart/form-data').status_code == 403
    assert client.put('/api/org/logo', headers=admin, data={'logo': (BytesIO(b'<svg onload=alert(1)></svg>'), 'l.svg')}, content_type='multipart/form-data').status_code == 400
    assert client.put('/api/org/logo', headers=admin, data={'logo': (BytesIO(b'not an image'), 'l.png')}, content_type='multipart/form-data').status_code == 400
    assert client.put('/api/org/logo', headers=admin, data={'logo': (BytesIO(b'x' * (2 * 1024 * 1024 + 10)), 'big.png')}, content_type='multipart/form-data').status_code == 413
    assert client.put('/api/org/logo', headers=admin, json={}).status_code == 400

    up = client.put('/api/org/logo', headers=admin, data={'logo': (BytesIO(_png_bytes()), 'l.png')}, content_type='multipart/form-data')
    assert up.status_code == 200 and up.json['organization']['has_logo'] is True
    # Everyone in the college can load it, resized to at most 256 px.
    for who in (admin, teacher):
        got = client.get('/api/org/logo', headers=who)
        assert got.status_code == 200 and got.mimetype == 'image/png'
        assert max(Image.open(BytesIO(got.data)).size) == 256
    assert client.get('/api/auth/me', headers=teacher).json['organization']['has_logo'] is True

    # Another college does not see it.
    _, other = register_college(client, 'Other College', 'head@other.edu')
    assert client.get('/api/org/logo', headers=other).status_code == 404

    # Removing it works.
    gone = client.delete('/api/org/logo', headers=admin)
    assert gone.status_code == 200 and gone.json['organization']['has_logo'] is False
    assert client.get('/api/org/logo', headers=teacher).status_code == 404