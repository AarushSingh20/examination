import React, { useEffect, useRef, useState } from 'react';
import { ClipboardCheck, Clock, ChevronLeft, ChevronRight } from 'lucide-react';

function fmt(ms) {
    const s = Math.max(0, Math.ceil(ms / 1000)), h = Math.floor(s / 3600), m = Math.floor((s % 3600) / 60), r = s % 60;
    const two = n => String(n).padStart(2, '0');
    return h ? `${h}:${two(m)}:${two(r)}` : `${two(m)}:${two(r)}`;
}

/**
 * One question at a time, with a question map and a countdown.
 * Used for college students (deadline = end of the booked window) and for individuals
 * (deadline = attempt start + duration). The server is what really enforces the time.
 *
 * deadline: client-clock epoch ms, or null for no timer.
 * onSubmit(answers, auto): called once; `auto` is true when the clock ran out.
 */
export default function ExamRunner({ title, subtitle, questions, answers, setAnswers, deadline, onSubmit, sending, onExit, note, error }) {
    const [index, setIndex] = useState(0);
    const [left, setLeft] = useState(deadline ? deadline - Date.now() : null);
    const answersRef = useRef(answers);
    answersRef.current = answers;
    const fired = useRef(false);
    const submitRef = useRef(onSubmit);
    submitRef.current = onSubmit;

    useEffect(() => {
        if (!deadline) return;
        const tick = () => {
            const remaining = deadline - Date.now();
            setLeft(remaining);
            if (remaining <= 0 && !fired.current) { fired.current = true; submitRef.current(answersRef.current, true); }
        };
        tick();
        const id = setInterval(tick, 500);
        return () => clearInterval(id);
    }, [deadline]);

    const total = questions.length;
    const q = questions[Math.min(index, total - 1)];
    const answered = questions.filter(x => answers[x.id] !== undefined).length;
    const marks = questions.reduce((n, x) => n + (x.marks || 0), 0);
    const last = index >= total - 1;

    function finish() {
        const missing = total - answered;
        if (missing > 0 && !window.confirm(`${missing} question${missing === 1 ? ' is' : 's are'} unanswered. Submit anyway?`)) return;
        if (fired.current) return;
        fired.current = true;
        submitRef.current(answersRef.current, false);
    }

    if (!q) return null;

    return <div className="run">
        <header className="run-top">
            <div className="run-title">
                <span className="run-icon"><ClipboardCheck size={20} /></span>
                <div><strong>{title}</strong><small>{subtitle ? `${subtitle} · ` : ''}{total} question{total === 1 ? '' : 's'} · {marks} mark{marks === 1 ? '' : 's'}</small></div>
            </div>
            <div className="run-actions">
                {left !== null && <span className={`run-timer ${left < 60000 ? 'low' : ''}`}><Clock size={17} /> {fmt(left)} left</span>}
                {onExit && <button type="button" className="run-exit" onClick={onExit}>Exit</button>}
                <button type="button" className="run-submit" disabled={sending} onClick={finish}>{sending ? 'Submitting…' : 'Submit exam'}</button>
            </div>
        </header>
        <div className="run-body">
            <section className="run-card">
                <div className="run-card-head"><span className="run-pill">Question {index + 1} of {total}</span><small>{q.marks} mark{q.marks === 1 ? '' : 's'}</small></div>
                {error && <div className="alert error">{error}</div>}
                <h2 className="run-q">{q.prompt}</h2>
                <div className="run-options" role="radiogroup" aria-label={`Question ${index + 1}`}>
                    {q.options.map((o, k) => <label key={k} className={`run-opt ${answers[q.id] === k ? 'picked' : ''}`}>
                        <input type="radio" name={`q${q.id}`} checked={answers[q.id] === k} onChange={() => setAnswers({ ...answers, [q.id]: k })} />
                        <span className="run-radio" /><span>{o}</span>
                    </label>)}
                </div>
                <div className="run-nav">
                    <button type="button" className="run-prev" disabled={index === 0} onClick={() => setIndex(index - 1)}><ChevronLeft size={16} /> Previous</button>
                    <span className="run-note">Answers are saved when you submit the exam.</span>
                    {last
                        ? <button type="button" className="run-next" disabled={sending} onClick={finish}>Finish &amp; submit</button>
                        : <button type="button" className="run-next" onClick={() => setIndex(index + 1)}>Next question <ChevronRight size={16} /></button>}
                </div>
            </section>
            <aside className="run-side">
                <div className="run-box">
                    <h3>Questions</h3>
                    <div className="run-map">{questions.map((x, n) => <button type="button" key={x.id} aria-label={`Go to question ${n + 1}`}
                        className={n === index ? 'current' : answers[x.id] !== undefined ? 'answered' : ''} onClick={() => setIndex(n)}>{n + 1}</button>)}</div>
                    <ul className="run-legend">
                        <li><i className="answered" /> Answered ({answered})</li>
                        <li><i className="current" /> Current</li>
                        <li><i /> Not answered ({total - answered})</li>
                    </ul>
                </div>
                <div className="run-box">
                    <h3>Before you submit</h3>
                    <p>{note}</p>
                </div>
            </aside>
        </div>
    </div>;
}