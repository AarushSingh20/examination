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
const MAX_SWITCHES = 4;  // the 5th time a student leaves the exam tab, the paper is submitted automatically

export default function ExamRunner({ title, subtitle, questions, answers, setAnswers, deadline, onSubmit, sending, onExit, note, error, proctor }) {
    const [index, setIndex] = useState(0);
    const [left, setLeft] = useState(deadline ? deadline - Date.now() : null);
    const answersRef = useRef(answers);
    answersRef.current = answers;
    const fired = useRef(false);
    const submitRef = useRef(onSubmit);
    submitRef.current = onSubmit;
    const switches = useRef(0);
    const lastSwitch = useRef(0);
    const [switchCount, setSwitchCount] = useState(0);
    const canFs = typeof document !== 'undefined' && !!document.documentElement.requestFullscreen;
    const [isFs, setIsFs] = useState(typeof document !== 'undefined' && !!document.fullscreenElement);
    const [done, setDone] = useState(false);

    // Advisory proctoring: count every time the student leaves the exam tab or window.
    useEffect(() => {
        if (!proctor) return;
        const left = () => {
            const now = Date.now();
            if (fired.current || now - lastSwitch.current < 1000) return;  // blur + hidden fire together
            lastSwitch.current = now;
            switches.current += 1;
            setSwitchCount(switches.current);
            if (switches.current > MAX_SWITCHES) {
                fired.current = true; setDone(true);
                submitRef.current(answersRef.current, true, switches.current);
            }
        };
        const hidden = () => { if (document.hidden) left(); };
        const fsChange = () => {
            const on = !!document.fullscreenElement;
            setIsFs(on);
            if (!on) left();  // leaving full screen counts like leaving the tab
        };
        document.addEventListener('visibilitychange', hidden);
        window.addEventListener('blur', left);
        document.addEventListener('fullscreenchange', fsChange);
        // Full screen normally starts from the Attempt click; try again here in case it did not.
        if (canFs && !document.fullscreenElement) document.documentElement.requestFullscreen().catch(() => { });
        return () => {
            document.removeEventListener('visibilitychange', hidden);
            window.removeEventListener('blur', left);
            document.removeEventListener('fullscreenchange', fsChange);
            if (document.fullscreenElement) document.exitFullscreen().catch(() => { });
        };
    }, [proctor]);

    useEffect(() => {
        if (!deadline) return;
        const tick = () => {
            const remaining = deadline - Date.now();
            setLeft(remaining);
            if (remaining <= 0 && !fired.current) { fired.current = true; submitRef.current(answersRef.current, true, switches.current); }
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
        submitRef.current(answersRef.current, false, switches.current);
    }

    if (!q) return null;

    const guard = proctor ? { onCopy: e => e.preventDefault(), onCut: e => e.preventDefault(), onPaste: e => e.preventDefault(), onContextMenu: e => e.preventDefault() } : {};

    const needFs = proctor && canFs && !isFs && !done && !fired.current;
    return <div className={`run ${proctor ? 'proctored' : ''}`} {...guard}>
        {needFs && <div className="run-fs-block"><div>
            <h3>Return to full screen</h3>
            <p>This exam must stay in full screen. Leaving full screen is recorded{switchCount > 0 ? ` (${switchCount} so far)` : ''}, and after {MAX_SWITCHES} times your exam is submitted automatically.</p>
            <button type="button" className="run-submit" onClick={() => document.documentElement.requestFullscreen().catch(() => { })}>Continue in full screen</button>
        </div></div>}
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
        {proctor && <div className={`run-proctor ${switchCount ? 'warn' : ''}`}>{switchCount
            ? (switchCount >= MAX_SWITCHES
                ? `You left the exam ${switchCount} times. One more and your exam will be submitted automatically.`
                : `You left the exam ${switchCount} time${switchCount === 1 ? '' : 's'}. ${MAX_SWITCHES - switchCount + 1} more and your exam is submitted automatically. Your examiner can see this.`)
            : `Stay on this tab during the exam. If you leave it more than ${MAX_SWITCHES} times, your exam is submitted automatically.`}</div>}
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