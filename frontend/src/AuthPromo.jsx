import React, { useEffect, useRef, useState } from 'react';
import { BarChart3, Check, Clock, FileText } from 'lucide-react';

const TABS = [
    { icon: FileText, label: 'Make questions' },
    { icon: Clock, label: 'Sit the exam' },
    { icon: BarChart3, label: 'See results' },
];

const QUESTIONS = [
    { page: 12, text: 'Which scheduling algorithm can cause starvation?' },
    { page: 14, text: 'What are the four conditions for a deadlock?' },
    { page: 21, text: 'What does a page table store?' },
];

const OPTIONS = ['Round robin', 'Priority scheduling', 'FCFS', 'Multilevel feedback'];
const RIGHT = 1;

function MakeQuestions() {
    return <div className="ap-screen" key="make">
        <div className="ap-file"><FileText size={16} /><span>OperatingSystems_Unit3.pdf</span><em>24 pages</em></div>
        <p className="ap-cap">Questions written from your pages</p>
        {QUESTIONS.map((q, i) => <div className="ap-q" style={{ animationDelay: `${0.15 + i * 0.28}s` }} key={q.page}>
            <span>{q.text}</span><b>p.{q.page}</b>
        </div>)}
        <div className="ap-foot"><span>10 questions ready</span><div className="ap-progress"><i style={{ width: '100%' }} /></div></div>
    </div>;
}

function SitExam({ picked, setPicked }) {
    return <div className="ap-screen" key="sit">
        <div className="ap-exam-top"><span>Question 4 of 10</span><span className="ap-timer"><Clock size={14} /> 42:10</span></div>
        <div className="ap-progress"><i style={{ width: '40%' }} /></div>
        <p className="ap-question">Which scheduling algorithm can cause starvation?</p>
        {OPTIONS.map((text, i) => {
            const state = picked === null ? '' : i === RIGHT ? 'right' : i === picked ? 'wrong' : '';
            return <button type="button" key={text} className={`ap-opt ${state}`} onClick={() => setPicked(i)}>
                <span>{text}</span>{state === 'right' && <Check size={16} />}
            </button>;
        })}
        <p className="ap-hint">{picked === null ? 'Go on, pick an answer.' : picked === RIGHT ? 'Correct. Answers stay hidden in a real exam until you submit.' : 'Not this one. In a real exam you only see marks after you submit.'}</p>
    </div>;
}

function Results() {
    return <div className="ap-screen" key="res">
        <div className="ap-result">
            <svg viewBox="0 0 84 84" width="96" height="96" aria-hidden="true">
                <circle cx="42" cy="42" r="34" fill="none" stroke="rgba(255,255,255,.12)" strokeWidth="9" />
                <circle className="ap-ring" cx="42" cy="42" r="34" fill="none" stroke="#B6F23C" strokeWidth="9" strokeLinecap="round" strokeDasharray="213.6" strokeDashoffset="42.7" transform="rotate(-90 42 42)" />
            </svg>
            <div><strong>8 / 10</strong><span>Well done. Here is what to revise.</span></div>
        </div>
        <p className="ap-cap">Missed questions, with the page to reread</p>
        <div className="ap-q" style={{ animationDelay: '.2s' }}><span>Deadlock conditions</span><b>p.14</b></div>
        <div className="ap-q" style={{ animationDelay: '.45s' }}><span>Page table contents</span><b>p.21</b></div>
        <div className="ap-foot"><span>Time taken 38 min</span><span>Attempt 2 of 2</span></div>
    </div>;
}

/** Left side of the sign-in and register pages: a small interactive tour of what EXAMLY does. */
export default function AuthPromo() {
    const [tab, setTab] = useState(0);
    const [touched, setTouched] = useState(false);
    const [picked, setPicked] = useState(null);
    const stage = useRef(null);
    const still = typeof window !== 'undefined' && window.matchMedia?.('(prefers-reduced-motion: reduce)').matches;

    useEffect(() => {
        if (touched || still) return undefined;
        const id = setInterval(() => setTab(t => (t + 1) % TABS.length), 6500);
        return () => clearInterval(id);
    }, [touched, still]);
    useEffect(() => { setPicked(null); }, [tab]);

    function choose(i) { setTouched(true); setTab(i); }
    function move(e) {
        const el = stage.current;
        if (!el || still) return;
        const r = el.getBoundingClientRect();
        el.style.setProperty('--ry', `${((e.clientX - r.left) / r.width - 0.5) * 16}deg`);
        el.style.setProperty('--rx', `${-((e.clientY - r.top) / r.height - 0.5) * 12}deg`);
    }
    function leave() {
        const el = stage.current;
        if (el) { el.style.setProperty('--ry', '-9deg'); el.style.setProperty('--rx', '4deg'); }
    }

    return <aside className="auth-promo" aria-label="About EXAMLY">
        <div className="ap-copy">
            <p className="ap-kicker">Notes in. Exam out.</p>
            <h2>Your notes already hold <em>the exam.</em></h2>
            <p className="ap-lead">Drop in a PDF. EXAMLY writes the questions, tells you which page each came from, and lets you sit the test when you are ready.</p>
        </div>

        <div className="ap-tabs" role="tablist">
            {TABS.map(({ icon: Icon, label }, i) => <button key={label} type="button" role="tab" aria-selected={tab === i} className={tab === i ? 'on' : ''} onClick={() => choose(i)}>
                <Icon size={15} /> {label}
            </button>)}
        </div>

        <div className="ap-stage" ref={stage} onMouseMove={move} onMouseLeave={leave}>
            <div className="ap-card">
                {tab === 0 && <MakeQuestions />}
                {tab === 1 && <SitExam picked={picked} setPicked={p => { setTouched(true); setPicked(p); }} />}
                {tab === 2 && <Results />}
            </div>
        </div>

        <ul className="ap-points">
            <li><Check size={15} /> Free to start</li>
            <li><Check size={15} /> Every question points to a page</li>
            <li><Check size={15} /> PDFs auto-delete after 30 days</li>
        </ul>
    </aside>;
}