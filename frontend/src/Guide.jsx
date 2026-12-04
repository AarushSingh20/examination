import React from 'react';
import { SiteHeader, SiteFooter } from './SiteChrome.jsx';
import { useSmoothScroll } from './lenis.js';

const ROLES = [
    ['individual', 'Individual', 'Study from your own PDFs.', [
        ['Create your account', 'Sign up with email, or continue with Google.'],
        ['Upload a PDF', 'Open Sources, pick an exam and upload a PDF up to 20 MB.'],
        ['Index it for AI', 'Press Index for AI so questions can point to pages.'],
        ['Generate questions', 'Choose topic, count and difficulty, then read each draft.'],
        ['Mark it Ready', 'Ready papers appear in My exams.'],
        ['Attempt', 'Set the minutes. The timer starts when you press Attempt.']],
        ['Files expire', 'PDFs are deleted automatically 30 days after upload. Questions you saved stay in your paper.']],
    ['admin', 'College admin', 'Set up your college and run exams.', [
        ['Register your college', 'You get a college code. Share it with examiners and students.'],
        ['Add courses and examiners', 'Create courses, then add examiners under People.'],
        ['Create an exam', 'Choose the course and examiner, set duration and marks.'],
        ['Add a slot and publish', 'A student join link appears once the exam is published with a slot.'],
        ['Share the link', 'Students register with their name and roll number.'],
        ['Review results', 'See marks, attendance and tab exits per exam.']],
        ['Forgot password?', 'Open People and press Reset password. It shows a temporary password once.']],
    ['examiner', 'Examiner', 'Prepare the paper and watch the exam.', [
        ['Accept the invitation', 'Check Invitations and set your Availability.'],
        ['Upload and index PDFs', 'Add the source material and press Index for AI.'],
        ['Generate and review', 'Edit or drop drafts, then add the good ones to the paper.'],
        ['Check Students', 'See enrolled versus attended, marks and tab exits.']],
        ['Before publishing', 'A published exam is locked, so finish the paper first.']],
    ['student', 'Student', 'Join, book and take your exam.', [
        ['Join with the link', 'Use the link from your college and enter your roll number.'],
        ['Book a slot', 'Pick a time under Slots.'],
        ['Attempt on time', 'The exam opens at your slot time.'],
        ['Stay on the tab', 'Leaving the exam tab is recorded and shown to your examiner.'],
        ['Submit', 'Your marks appear under Results.']],
        ['Change answers', 'You can change any answer until you press Submit.']],
    ['account', 'Account and privacy', 'Your data stays under your control.', [
        ['Change password', 'Open Account. Changing it signs you out on other devices.'],
        ['Forgot password', 'Use Forgot password on sign in to get an email link.'],
        ['Delete account', 'Confirm with your password and an emailed link.'],
        ['Privacy and Terms', 'Linked in the footer and on the Account page.']],
        ['Admins', 'College admin accounts cannot be deleted here. Contact support to close a college.']],
];

export default function Guide() {
    useSmoothScroll();
    return <div className="lp lp-guide">
        <div className="lp-hero-wrap lp-guide-top">
            <SiteHeader active="guide" />
            <div className="lp-wrap lp-guide-head">
                <h1 className="lp-h1 small">How to use <em>EXAMLY</em></h1>
                <p className="lp-lead">Pick your role. Each section is a short list of steps, and the green box at the end is the thing people miss most.</p>
            </div>
        </div>
        <div className="lp-wrap lp-guide-body">
            <aside className="lp-guide-nav"><span>I AM A</span>{ROLES.map(r => <a key={r[0]} className="lp-link" href={'#' + r[0]}>{r[1]}</a>)}</aside>
            <div className="lp-guide-main">
                {ROLES.map(([id, title, sub, steps, tip]) => <section key={id} id={id} className="lp-glass lp-guide-sec">
                    <h2>{title}</h2><p className="sub">{sub}</p>
                    {steps.map(([t, d], i) => <div className="lp-step" key={t}><span>{String(i + 1).padStart(2, '0')}</span><div><strong>{t}</strong><p>{d}</p></div></div>)}
                    <div className="lp-tip"><b>{tip[0].toUpperCase()}</b><p>{tip[1]}</p></div>
                </section>)}
            </div>
        </div>
        <SiteFooter />
    </div>;
}