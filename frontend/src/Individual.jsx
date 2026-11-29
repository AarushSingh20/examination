import React, { useEffect, useRef, useState } from 'react';
import { Play, RotateCcw, Clock, CheckCircle2, XCircle, FilePlus2, PencilLine } from 'lucide-react';
import { api, errorMessage } from './api';
import { Panel, Table, Chip, Notice, Button, useLoad, date } from './App.jsx';

const PRESETS = [10, 20, 30, 45, 60, 90, 120];

/* ---------- My exams ---------- */

export function IndividualExams({ refresh, update, navigateTo }) {
    const { data, loading, error } = useLoad('/individual/exams', refresh);
    const [title, setTitle] = useState('');
    const [message, setMessage] = useState({ text: '', type: 'error' });
    const [taking, setTaking] = useState(null);
    const exams = Array.isArray(data) ? data : [];

    async function create(e) {
        e.preventDefault();
        try {
            const { data: exam } = await api.post('/individual/exams', { title });
            sessionStorage.setItem('examly_exam', String(exam.id));
            setTitle('');
            navigateTo('Sources');
        } catch (err) { setMessage({ text: errorMessage(err), type: 'error' }); }
    }

    function build(id) { sessionStorage.setItem('examly_exam', String(id)); navigateTo('Sources'); }

    async function act(path, text) {
        try { await api.post(path); setMessage({ text, type: 'success' }); update(); }
        catch (err) { setMessage({ text: errorMessage(err), type: 'error' }); }
    }

    return <>
        <Notice message={error} />
        <Notice message={message.text} type={message.type} />
        <Panel title="Create a practice exam" sub="Name it, then upload your PDFs and generate questions from them.">
            <form className="inline-form" onSubmit={create}>
                <input value={title} onChange={e => setTitle(e.target.value)} placeholder="e.g. Biology chapter 4" minLength={2} maxLength={180} required aria-label="Exam title" />
                <button className="btn primary" type="submit"><FilePlus2 size={17} /> Create and add PDFs</button>
            </form>
        </Panel>
        <Panel title="My exams" sub="Mark an exam ready to attempt it. There is no start time: the timer begins when you press Attempt.">
            {loading && !exams.length ? <p className="muted">Loading…</p> : !exams.length
                ? <p className="muted">No exams yet. Create your first one above.</p>
                : <div className="exam-cards">{exams.map(x => <ExamCard key={x.id} exam={x} build={build} act={act} onAttempt={() => setTaking(x.id)} setMessage={setMessage} update={update} />)}</div>}
        </Panel>
        {taking && <TakeExam examId={taking} onClose={() => { setTaking(null); update(); }} />}
    </>;
}

function ExamCard({ exam, build, act, onAttempt, setMessage, update }) {
    const [minutes, setMinutes] = useState(exam.duration_minutes || 30);
    const ready = exam.status === 'ready';

    async function markReady() {
        try {
            await api.post(`/individual/exams/${exam.id}/ready`, { duration_minutes: Number(minutes) });
            setMessage({ text: `“${exam.title}” is ready. Press Attempt whenever you want to start.`, type: 'success' });
            update();
        } catch (err) { setMessage({ text: errorMessage(err), type: 'error' }); }
    }

    return <div className="exam-card">
        <div className="exam-card-head">
            <strong>{exam.title}</strong>
            <Chip tone={ready ? 'green' : 'orange'}>{ready ? 'Ready' : 'Draft'}</Chip>
        </div>
        <p className="muted">
            {exam.questions} question{exam.questions === 1 ? '' : 's'}
            {ready && <> · {exam.total_marks} marks · {exam.duration_minutes} min</>}
            {exam.attempts > 0 && <> · {exam.attempts} attempt{exam.attempts === 1 ? '' : 's'}, best {exam.best_score}/{exam.total_marks}</>}
        </p>
        {ready ? <div className="inline-actions">
            <button className="btn primary small" onClick={onAttempt}>
                {exam.open_attempt_id ? <><RotateCcw size={15} /> Resume attempt</> : <><Play size={15} /> Attempt now</>}
            </button>
            <Button secondary onClick={() => act(`/individual/exams/${exam.id}/draft`, 'Moved back to draft so you can edit the paper.')}><PencilLine size={14} /> Edit paper</Button>
        </div> : <>
            <div className="duration">
                <span><Clock size={14} /> Time allowed</span>
                <div className="dur-chips">{PRESETS.map(m => <button type="button" key={m} className={Number(minutes) === m ? 'on' : ''} onClick={() => setMinutes(m)}>{m}</button>)}</div>
                <label className="dur-custom"><input type="number" min="1" max="300" value={minutes} onChange={e => setMinutes(e.target.value)} aria-label="Minutes" /> min</label>
            </div>
            <div className="inline-actions">
                <Button secondary onClick={() => build(exam.id)}>Add PDFs / questions</Button>
                <Button onClick={markReady} disabled={!exam.questions}>Mark ready</Button>
            </div>
            {!exam.questions && <small className="muted">Add at least one question to mark it ready.</small>}
        </>}
    </div>;
}

/* ---------- Taking an exam ---------- */

function fmt(ms) {
    const s = Math.max(0, Math.ceil(ms / 1000)), h = Math.floor(s / 3600), m = Math.floor((s % 3600) / 60), r = s % 60;
    const two = n => String(n).padStart(2, '0');
    return h ? `${h}:${two(m)}:${two(r)}` : `${two(m)}:${two(r)}`;
}

export function TakeExam({ examId, onClose }) {
    const [attempt, setAttempt] = useState(null);
    const [answers, setAnswers] = useState({});
    const [left, setLeft] = useState(null);
    const [error, setError] = useState('');
    const [result, setResult] = useState(null);
    const [sending, setSending] = useState(false);
    const offset = useRef(0);
    const sent = useRef(false);
    const answersRef = useRef(answers);
    answersRef.current = answers;

    useEffect(() => {
        let live = true;
        api.post(`/individual/exams/${examId}/attempts`).then(({ data }) => {
            if (!live) return;
            offset.current = new Date(data.server_now).getTime() - Date.now();
            try { const saved = JSON.parse(sessionStorage.getItem(`examly_attempt_${data.id}`) || '{}'); setAnswers(saved); } catch { /* ignore */ }
            setAttempt(data);
        }).catch(e => live && setError(errorMessage(e)));
        return () => { live = false; };
    }, [examId]);

    useEffect(() => { if (attempt) sessionStorage.setItem(`examly_attempt_${attempt.id}`, JSON.stringify(answers)); }, [answers, attempt]);

    async function submit() {
        if (sent.current || !attempt) return;
        sent.current = true; setSending(true);
        try {
            const { data } = await api.post(`/individual/attempts/${attempt.id}/submit`, { answers: answersRef.current });
            sessionStorage.removeItem(`examly_attempt_${attempt.id}`);
            setResult(data);
        } catch (e) { setError(errorMessage(e)); setResult({ failed: true }); }
        finally { setSending(false); }
    }

    useEffect(() => {
        if (!attempt || result) return;
        const tick = () => {
            const remaining = new Date(attempt.expires_at).getTime() - (Date.now() + offset.current);
            setLeft(remaining);
            if (remaining <= 0) submit();
        };
        tick();
        const id = setInterval(tick, 500);
        return () => clearInterval(id);
    }, [attempt, result]);

    useEffect(() => {
        if (!attempt || result) return;
        const warn = e => { e.preventDefault(); e.returnValue = ''; };
        window.addEventListener('beforeunload', warn);
        return () => window.removeEventListener('beforeunload', warn);
    }, [attempt, result]);

    const questions = attempt?.questions || [];
    const answered = Object.keys(answers).length;

    function finish() {
        const missing = questions.length - answered;
        if (missing > 0 && !window.confirm(`${missing} question${missing === 1 ? ' is' : 's are'} unanswered. Submit anyway?`)) return;
        submit();
    }

    if (result && !result.failed) return <div className="attempt-overlay"><div className="attempt-wrap">
        <div className="result-card">
            <CheckCircle2 size={44} />
            <h2>Exam submitted</h2>
            <div className="score-big">{result.score}<span> / {result.max_score}</span></div>
            <p className="muted">{result.max_score ? Math.round(result.score / result.max_score * 100) : 0}% · {result.exam}</p>
            <div className="inline-actions center"><button className="btn primary" onClick={onClose}>Back to my exams</button></div>
        </div>
        <ReviewBody attemptId={result.id} />
    </div></div>;

    if (error && !attempt) return <div className="attempt-overlay"><div className="attempt-wrap"><Notice message={error} /><button className="btn primary" onClick={onClose}>Back</button></div></div>;
    if (result?.failed) return <div className="attempt-overlay"><div className="attempt-wrap"><Notice message={error} /><button className="btn primary" onClick={onClose}>Back to my exams</button></div></div>;
    if (!attempt) return <div className="attempt-overlay"><div className="attempt-wrap"><p className="muted">Starting your exam…</p></div></div>;

    return <div className="attempt-overlay">
        <div className="attempt-bar">
            <div><strong>{attempt.exam}</strong><small>{answered} of {questions.length} answered</small></div>
            <div className={`timer ${left !== null && left < 60000 ? 'low' : ''}`}><Clock size={18} /> {left === null ? '--:--' : fmt(left)}</div>
            <button className="btn primary" disabled={sending} onClick={finish}>{sending ? 'Submitting…' : 'Submit exam'}</button>
        </div>
        <div className="attempt-wrap">
            <Notice message={error} />
            {questions.map((q, i) => <div className="q-card" key={q.id}>
                <div className="q-head"><span>Question {i + 1}</span><small>{q.marks} mark{q.marks === 1 ? '' : 's'}</small></div>
                <p className="q-prompt">{q.prompt}</p>
                <div className="q-options">{q.options.map((o, k) => <label key={k} className={`opt ${answers[q.id] === k ? 'picked' : ''}`}>
                    <input type="radio" name={`q${q.id}`} checked={answers[q.id] === k} onChange={() => setAnswers({ ...answers, [q.id]: k })} />
                    <span className="opt-letter">{String.fromCharCode(65 + k)}</span><span>{o}</span>
                </label>)}</div>
            </div>)}
            <div className="inline-actions center"><button className="btn primary" disabled={sending} onClick={finish}>Submit exam</button></div>
        </div>
    </div>;
}

/* ---------- Review & history ---------- */

function ReviewBody({ attemptId }) {
    const [data, setData] = useState(null);
    const [error, setError] = useState('');
    useEffect(() => { api.get(`/individual/attempts/${attemptId}`).then(r => setData(r.data)).catch(e => setError(errorMessage(e))); }, [attemptId]);
    if (error) return <Notice message={error} />;
    if (!data) return <p className="muted">Loading answers…</p>;
    return <div className="review">
        <h3>Review your answers</h3>
        {data.questions.map((q, i) => {
            const right = q.chosen === q.correct_index;
            return <div className="q-card" key={q.id}>
                <div className="q-head"><span>Question {i + 1}</span>
                    {q.chosen == null ? <Chip tone="gray">Not answered</Chip> : right ? <Chip tone="green">Correct</Chip> : <Chip tone="orange">Incorrect</Chip>}
                </div>
                <p className="q-prompt">{q.prompt}</p>
                <div className="q-options">{q.options.map((o, k) => <div key={k} className={`opt static ${k === q.correct_index ? 'correct' : k === q.chosen ? 'wrong' : ''}`}>
                    <span className="opt-letter">{String.fromCharCode(65 + k)}</span><span>{o}</span>
                    {k === q.correct_index && <CheckCircle2 size={16} />}{k === q.chosen && k !== q.correct_index && <XCircle size={16} />}
                </div>)}</div>
            </div>;
        })}
    </div>;
}

export function History({ refresh }) {
    const { data, error } = useLoad('/individual/attempts', refresh);
    const [open, setOpen] = useState(null);
    const rows = Array.isArray(data) ? data : [];
    if (open) return <><button className="btn secondary small" onClick={() => setOpen(null)}>← Back to history</button><ReviewBody attemptId={open} /></>;
    return <><Notice message={error} /><Panel title="Attempt history" sub="Every time you attempted an exam, newest first">
        <Table headers={['Exam', 'Started', 'Status', 'Score', 'Percentage', '']} empty="No attempts yet" rows={rows.map(a => [
            <strong>{a.exam}</strong>, date(a.started_at),
            <Chip tone={a.status === 'SUBMITTED' ? 'green' : a.status === 'EXPIRED' ? 'orange' : 'blue'}>{a.status === 'SUBMITTED' ? 'Submitted' : a.status === 'EXPIRED' ? 'Time ran out' : 'In progress'}</Chip>,
            a.status === 'SUBMITTED' ? <strong>{a.score} / {a.max_score}</strong> : '—',
            a.status === 'SUBMITTED' && a.max_score ? `${Math.round(a.score / a.max_score * 100)}%` : '—',
            a.status === 'SUBMITTED' ? <Button secondary onClick={() => setOpen(a.id)}>Review</Button> : '',
        ])} />
    </Panel></>;
}
