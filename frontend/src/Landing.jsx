import React, { useState } from 'react';
import { Link } from 'react-router-dom';
import { FileText, Lock, ArrowRight } from 'lucide-react';
import { SiteHeader, SiteFooter, Tick } from './SiteChrome.jsx';
import { useSmoothScroll } from './lenis.js';

const OPTIONS = ['Round robin', 'Priority scheduling', 'FCFS', 'Multilevel feedback'];
const RIGHT = 1;

const FAQ = [
    ['What kind of PDFs work?', 'Text-based PDFs up to 20 MB each, such as lecture notes or textbook chapters. Scanned pages that are only pictures may not work, because EXAMLY reads the text.'],
    ['How do I know a question is correct?', 'Each question points to the page it came from, and you read every draft before it goes into a paper. If the PDF does not support it, it is rejected.'],
    ['Can I retake an exam?', 'Yes. Individuals can attempt a paper as many times as they like. Every attempt is saved, and you can review old answers.'],
    ['Who can see my PDFs?', 'Only you. They sit in private storage and are deleted automatically 30 days after upload.'],
    ['Does it stop cheating in college exams?', 'It records every time a student leaves the exam tab and shows the count to the examiner. It helps, but it is not a replacement for invigilation.'],
];

function Demo() {
    const [picked, setPicked] = useState(-1);
    return <div className="lp-glass lp-demo">
        <div className="lp-demo-file"><FileText size={16} />OperatingSystems_Unit3.pdf · sample question</div>
        <div className="lp-demo-q">Which scheduling algorithm can cause starvation?</div>
        <div className="lp-demo-opts">
            {OPTIONS.map((label, i) => <button type="button" key={label}
                className={`lp-opt ${picked === i ? (i === RIGHT ? 'right' : 'wrong') : picked >= 0 && i === RIGHT ? 'hint' : ''}`}
                onClick={() => setPicked(i)}>{label}</button>)}
        </div>
        {picked >= 0
            ? <div className="lp-demo-note"><strong>{picked === RIGHT ? 'Right.' : 'Close, but no.'}</strong>A process can wait forever if higher-priority ones keep arriving. See page 42 of your PDF.</div>
            : <div className="lp-demo-hint">Go on, pick an answer. This one is live.</div>}
    </div>;
}

function Faq() {
    const [open, setOpen] = useState(0);
    return <div className="lp-faq-list">
        {FAQ.map(([q, a], i) => <div key={q} className={`lp-faq ${open === i ? 'open' : ''}`}>
            <button type="button" aria-expanded={open === i} onClick={() => setOpen(open === i ? -1 : i)}>
                <span>{q}</span><i aria-hidden="true">+</i>
            </button>
            <div className="lp-faq-a" aria-hidden={open !== i}><div><p>{a}</p></div></div>
        </div>)}
    </div>;
}

export default function Landing() {
    useSmoothScroll();
    return <div className="lp">
        <div className="lp-hero-wrap">
            <div className="lp-glow" aria-hidden="true" />
            <SiteHeader />
            <section className="lp-hero lp-wrap">
                <div className="lp-hero-copy">
                    <div className="lp-kicker">For students, self-learners and colleges</div>
                    <h1 className="lp-h1">Your notes already hold <em>the exam.</em></h1>
                    <p className="lp-lead">Drop in a PDF. EXAMLY writes questions from its pages and tells you which page each one came from. Then sit the test whenever you feel ready.</p>
                    <div className="lp-cta">
                        <Link className="lp-btn lp-btn-w lp-btn-lg" to="/individual">Try it with your own PDF</Link>
                        <Link className="lp-btn lp-btn-o lp-btn-lg" to="/college">I run a college</Link>
                    </div>
                    <div className="lp-ticks"><Tick>Free to start</Tick><Tick>Sign in with Google</Tick><Tick>PDFs auto-delete after 30 days</Tick></div>
                </div>
                <Demo />
            </section>
        </div>

        <div className="lp-band"><section className="lp-wrap lp-section">
            <h2 className="lp-h2 lp-h2-wide">Made for people who are tired of guessing where a question came from.</h2>
            <div className="lp-bento">
                <div className="lp-card lp-b1">
                    <div className="lp-page"><span className="lp-page-tag">page 42</span>
                        {[92, 84, 96, 70].map((w, i) => <i key={i} style={{ width: w + '%' }} />)}<i className="hl" style={{ width: '88%' }} />{[60, 94, 78].map((w, i) => <i key={'b' + i} style={{ width: w + '%' }} />)}
                    </div>
                    <h3>Every question shows its page.</h3>
                    <p>Check the answer against your own notes in seconds. If the PDF does not say it, the question does not get made.</p>
                </div>
                <div className="lp-b-col">
                    <div className="lp-card lp-lime"><div className="lp-big">30:00</div><h3>The clock starts when you do.</h3><p>Not when you upload. Not when you open the page.</p></div>
                    <div className="lp-card"><h3>Retake it until it sticks.</h3>
                        <div className="lp-hist">{[[3, '17 / 20'], [2, '14 / 20'], [1, '9 / 20']].map(([n, s]) => <div key={n}><span>Attempt {n}</span><b>{s}</b></div>)}</div>
                    </div>
                </div>
                <div className="lp-card lp-ink lp-b-wide">
                    <span className="lp-ico"><Lock size={24} /></span>
                    <div><h3>Your PDFs stay yours.</h3><p>They sit in private storage and are deleted 30 days after you upload them. Delete your whole account any time.</p></div>
                </div>
            </div>
        </section>
        </div>

        <section id="how" className="lp-wrap lp-how">
            <h2 className="lp-h2">Three steps. No setup.</h2>
            <div className="lp-row">
                <div><h3>Drop in a PDF</h3><p>Lecture notes, a textbook chapter, last year's handout. Up to 20 MB each. EXAMLY reads it page by page.</p></div>
                <div className="lp-card lp-frag"><div className="lp-frag-file"><FileText size={20} />OperatingSystems_Unit3.pdf<b>Indexed</b></div><div className="lp-bar"><i /></div><small>48 pages ready for questions</small></div>
            </div>
            <div className="lp-row flip">
                <div><h3>Tell it what to test</h3><p>Pick a topic, how many questions and how hard. Read the drafts, keep the good ones, drop the rest.</p></div>
                <div className="lp-card lp-frag"><div className="lp-fields"><label>Topic<span>CPU scheduling</span></label><label>Questions<span>10</span></label><label>Difficulty<span>Medium</span></label></div><span className="lp-btn lp-btn-d">Generate drafts</span></div>
            </div>
            <div className="lp-row">
                <div><h3>Sit it when you are ready</h3><p>Choose the minutes and press Attempt. Your score and every answer are saved for later.</p></div>
                <div className="lp-card lp-frag lp-frag-timer"><div><div className="lp-big dark">30:00</div><small>You choose the time. It starts on Attempt.</small></div><span className="lp-btn lp-btn-d">Attempt</span></div>
            </div>
        </section>

        <div className="lp-band">
            <section id="colleges" className="lp-wrap lp-colleges-wrap">
                <div className="lp-colleges">
                    <div className="lp-colleges-copy">
                        <div className="lp-kicker">For colleges and schools</div>
                        <h2 className="lp-h2 light">Run the exam. Skip the spreadsheet.</h2>
                        <p>One college code. Admins, examiners and students each get their own view. Share a join link, students book a slot, and you see marks, attendance and how often anyone left the exam tab.</p>
                        <Link className="lp-btn lp-btn-w" to="/college">Set up your college <ArrowRight size={16} /></Link>
                    </div>
                    <div className="lp-glass lp-table" role="table" aria-label="Sample results">
                        <div className="lp-tr head"><span>Roll no</span><span>Name</span><span>Marks</span><span>Tab exits</span></div>
                        {[['21CS004', 'Riya S.', '18/20', 0], ['21CS011', 'Aman K.', '16/20', 0], ['21CS023', 'Neha P.', '15/20', 2], ['21CS031', 'Dev R.', '12/20', 0]].map(r => <div className="lp-tr" key={r[0]}><span>{r[0]}</span><span>{r[1]}</span><span>{r[2]}</span><span><i className={r[3] ? 'warn' : ''}>{r[3]}</i></span></div>)}
                        <small>Sample data</small>
                    </div>
                </div>
            </section>

            <section id="faq" className="lp-wrap lp-faq-wrap">
                <div><h2 className="lp-h2">Questions people ask first</h2><p className="lp-muted">Not here? The <Link to="/guide">user guide</Link> goes role by role.</p></div>
                <Faq />
            </section>
        </div>

        <section className="lp-final"><div className="lp-wrap">
            <h2 className="lp-h2 light big">Try it with a PDF you already have.</h2>
            <div className="lp-cta"><Link className="lp-btn lp-btn-w lp-btn-lg" to="/individual">Start free</Link><Link className="lp-btn lp-btn-o lp-btn-lg" to="/guide">Read the user guide</Link></div>
            <p className="lp-college-line">Part of a college? <Link to="/college/login">Sign in with your college code</Link>.</p>
        </div></section>
        <SiteFooter />
    </div>;
}