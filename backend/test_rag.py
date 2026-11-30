import hashlib
import math
import re
import json
import pytest
from app import create_app, rag, routes
from app.extensions import db
from app.models import Organization, User, Course, Exam, SourceDocument, SourceChunk, Question, EMBEDDING_DIM


def fake_embed(texts, task_type='RETRIEVAL_DOCUMENT'):
    """Bag-of-words hashing embedding: texts sharing words are close."""
    out = []
    for text in texts:
        v = [0.0] * EMBEDDING_DIM
        for word in re.findall(r'\w+', text.lower()):
            v[int(hashlib.md5(word.encode()).hexdigest(), 16) % EMBEDDING_DIM] += 1.0
        norm = math.sqrt(sum(x * x for x in v)) or 1.0
        out.append([x / norm for x in v])
    return out


def fake_generate(system_text, user_text):
    data = json.loads(user_text)
    p = next(x for x in data['passages'] if 'cpu' in x['text'])
    words = p['text'].split()
    return {'questions': [{
        'question': 'What does the passage discuss?',
        'options': ['A', 'B', 'C', 'D'], 'correct_index': 1,
        'source_id': p['source_id'], 'page': p['page'], 'passage_number': p['passage_number'],
        'quote': ' '.join(words[:6]),
    }, {  # hallucinated quote must be dropped
        'question': 'Bad?', 'options': ['A', 'B', 'C', 'D'], 'correct_index': 0,
        'source_id': p['source_id'], 'page': p['page'], 'passage_number': p['passage_number'],
        'quote': 'this text is not in the passage',
    }]}


class FakePage:
    def __init__(self, text): self.text = text
    def extract_text(self): return self.text


class FakeReader:
    def __init__(self, _bytes):
        self.is_encrypted = False
        self.pages = [FakePage('photosynthesis converts light energy into chemical energy in plants ' * 30),
                      FakePage('the cpu executes instructions fetched from memory in a cycle ' * 30)]


@pytest.fixture
def ctx(monkeypatch):
    monkeypatch.setattr(rag, 'embed_texts', fake_embed)
    monkeypatch.setattr(rag, 'gemini_generate_json', fake_generate)
    monkeypatch.setattr(routes, 'PdfReader', FakeReader)
    monkeypatch.setattr(routes, 'download_source_pdf', lambda doc: (b'pdf', None))
    app = create_app({'TESTING': True, 'SQLALCHEMY_DATABASE_URI': 'sqlite://', 'JWT_SECRET_KEY': 'k'})
    with app.app_context():
        db.create_all()
        org = Organization(name='Org', code='ORG-0001'); db.session.add(org); db.session.flush()
        teacher = User(organization_id=org.id, name='T', email='t@x.com', role='examiner'); teacher.set_password('Password123')
        other = User(organization_id=org.id, name='O', email='o@x.com', role='examiner'); other.set_password('Password123')
        course = Course(organization_id=org.id, code='C1', title='Course')
        db.session.add_all([teacher, other, course]); db.session.flush()
        exam = Exam(organization_id=org.id, title='E', course_id=course.id, examiner_id=teacher.id)
        db.session.add(exam); db.session.flush()
        doc = SourceDocument(exam_id=exam.id, uploaded_by=teacher.id, original_filename='a.pdf',
                             storage_key='k1', sha256='0' * 64, page_count=2, status='UPLOADED')
        db.session.add(doc); db.session.commit()
        client = app.test_client()
        def login(email):
            r = client.post('/api/auth/login', json={'college_code': 'ORG-0001', 'email': email, 'password': 'Password123'})
            return {'Authorization': 'Bearer ' + r.json['access_token']}
        yield client, login('t@x.com'), login('o@x.com'), exam.id, doc.id
        db.session.remove(); db.drop_all()


def test_index_then_generate_and_save(ctx):
    client, teacher, _, exam_id, doc_id = ctx
    r = client.post(f'/api/exams/{exam_id}/sources/{doc_id}/index', headers=teacher)
    assert r.status_code == 200 and r.json['status'] == 'READY' and r.json['chunks'] >= 2
    assert SourceChunk.query.filter_by(source_id=doc_id).count() == r.json['chunks']

    # Semantic retrieval ranks the matching page first.
    [qv] = fake_embed(['cpu instructions memory'], 'RETRIEVAL_QUERY')
    assert rag.retrieve([doc_id], qv, 1)[0]['page'] == 2

    g = client.post(f'/api/exams/{exam_id}/paper/generate', headers=teacher,
                    json={'source_ids': [doc_id], 'topic': 'cpu instructions', 'count': 3})
    assert g.status_code == 200
    assert len(g.json['questions']) == 1 and g.json['dropped'] >= 1  # ungrounded draft rejected
    draft = g.json['questions'][0]
    assert draft['page'] == 2

    saved = client.post(f'/api/exams/{exam_id}/questions/bulk', headers=teacher,
                        json={'questions': [{'prompt': draft['prompt'], 'options': draft['options'],
                                             'correct_index': draft['correct_index'], 'marks': 2}]})
    assert saved.status_code == 201 and saved.json['created'] == 1
    assert Question.query.filter_by(exam_id=exam_id).count() == 1


def test_generation_requires_indexed_owned_sources(ctx):
    client, teacher, other, exam_id, doc_id = ctx
    body = {'source_ids': [doc_id], 'topic': 'cpu', 'count': 2}
    assert client.post(f'/api/exams/{exam_id}/paper/generate', headers=teacher, json=body).status_code == 409
    assert client.post(f'/api/exams/{exam_id}/paper/generate', headers=other, json=body).status_code == 404
    assert client.post(f'/api/exams/{exam_id}/sources/{doc_id}/index', headers=other).status_code == 404
    assert client.post(f'/api/exams/{exam_id}/questions/bulk', headers=other,
                       json={'questions': []}).status_code == 404


def test_validation_and_published_lock(ctx):
    client, teacher, _, exam_id, doc_id = ctx
    client.post(f'/api/exams/{exam_id}/sources/{doc_id}/index', headers=teacher)
    for bad in ({'topic': '', 'count': 2}, {'topic': 'cpu', 'count': 99}, {'topic': 'cpu', 'count': 2, 'difficulty': 'x'}):
        r = client.post(f'/api/exams/{exam_id}/paper/generate', headers=teacher, json={'source_ids': [doc_id], **bad})
        assert r.status_code == 400
    bad_q = {'questions': [{'prompt': 'x', 'options': ['a', 'b'], 'correct_index': 5}]}
    assert client.post(f'/api/exams/{exam_id}/questions/bulk', headers=teacher, json=bad_q).status_code == 400
    db.session.get(Exam, exam_id).status = 'published'; db.session.commit()
    ok_q = {'questions': [{'prompt': 'x', 'options': ['a', 'b'], 'correct_index': 0}]}
    assert client.post(f'/api/exams/{exam_id}/questions/bulk', headers=teacher, json=ok_q).status_code == 409


def test_rate_limit_and_secret_check():
    from app import ratelimit
    ratelimit._hits.clear()
    ratelimit._fails.clear()
    app = create_app({'TESTING': True, 'SQLALCHEMY_DATABASE_URI': 'sqlite://',
                      'JWT_SECRET_KEY': 'k', 'RATELIMIT_ENABLED': True})
    with app.app_context():
        db.create_all()
        client = app.test_client()
        codes = [client.post('/api/auth/login', json={'email': f'a{i}@b.c', 'password': 'x'}).status_code
                 for i in range(12)]
        assert codes[:10] == [401] * 10 and codes[10] == 429
        db.drop_all()
    with pytest.raises(RuntimeError):
        create_app({'SQLALCHEMY_DATABASE_URI': 'sqlite://', 'JWT_SECRET_KEY': 'replace-with-a-strong-random-secret'})


def test_account_lockout_after_repeated_failures():
    from app import ratelimit
    ratelimit._hits.clear()
    ratelimit._fails.clear()
    app = create_app({'TESTING': True, 'SQLALCHEMY_DATABASE_URI': 'sqlite://',
                      'JWT_SECRET_KEY': 'k', 'RATELIMIT_ENABLED': True})
    with app.app_context():
        db.create_all()
        client = app.test_client()
        body = {'email': 'victim@b.c', 'password': 'wrong-password'}
        codes = [client.post('/api/individual/login', json=body).status_code for _ in range(9)]
        assert codes[:8] == [401] * 8 and codes[8] == 429
        db.drop_all()
    ratelimit._fails.clear()