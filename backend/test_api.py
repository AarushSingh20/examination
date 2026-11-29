import pytest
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
        yield app.test_client()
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
    if publish:
        assert client.patch(f"/api/exams/{exam['id']}/status", headers=admin, json={'status': 'published'}).status_code == 200
    if slot:
        ctx['slot'] = add_slot(client, admin, exam['id'], hours)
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
    assert client.patch(f"/api/exams/{exam['id']}/status", headers=admin, json={'status': 'published'}).status_code == 200
    slot = add_slot(client, admin, exam['id'])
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


def register_college(client, name, email):
    r = client.post('/api/orgs/register', json={'college_name': name, 'admin_name': 'Head', 'email': email, 'password': 'Password123'})
    assert r.status_code == 201
    return r.json['college_code'], {'Authorization': 'Bearer ' + r.json['access_token']}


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

    other = open_exam(client, code='CS202', publish=True, hours=5)    # published first, no slot yet: no link
    assert join_token(client, admin, other['exam']['id']) is None
    add_slot(client, admin, other['exam']['id'], 5)           # slot added: link appears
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