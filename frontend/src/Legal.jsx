import React from 'react';
import { Link } from 'react-router-dom';
import { ArrowLeft } from 'lucide-react';

const CONTACT = import.meta.env.VITE_CONTACT_EMAIL || 'the EXAMLY administrator';
const UPDATED = '1 December 2026';

function Privacy() {
    return <>
        <h1>Privacy policy</h1>
        <p className="muted">Last updated {UPDATED}</p>
        <p>EXAMLY is an online examination portal. This page explains what we store, why, who else handles it, and how you can remove it.</p>

        <h2>What we collect</h2>
        <ul>
            <li><strong>Account details:</strong> your name, email, role, college code and roll number (colleges only), and a salted hash of your password. We never store your password itself. If you use Google sign-in we receive your name, email and a Google account identifier.</li>
            <li><strong>Study material:</strong> PDFs you upload, the text extracted from them, and the questions generated from them.</li>
            <li><strong>Exam activity:</strong> your answers, scores, attempt times and, for scheduled college exams, how many times you left the exam tab. This count is advisory and is shown to your examiner.</li>
            <li><strong>Technical data:</strong> basic server logs and error reports, used to keep the service working.</li>
        </ul>

        <h2>How we use it</h2>
        <p>To sign you in, generate and run exams, show results to you and, for college accounts, to your college administrators and examiners. We do not sell your data and we do not show advertising.</p>

        <h2>Who else handles it</h2>
        <ul>
            <li><strong>Supabase</strong> hosts the database and the private storage that holds uploaded PDFs.</li>
            <li><strong>Google</strong> provides sign-in, and its Gemini service receives short passages from your PDFs to create embeddings and to write questions.</li>
            <li><strong>An email provider</strong> delivers password-reset and account-deletion emails.</li>
            <li><strong>Sentry</strong>, if enabled, receives error reports that do not include your passwords or uploaded files.</li>
        </ul>

        <h2>How long we keep it</h2>
        <ul>
            <li><strong>Uploaded PDFs are deleted automatically 30 days after upload</strong>, together with their extracted and indexed text. Questions you already saved into an exam paper stay with that paper.</li>
            <li>Other data stays until you delete your account or your college removes it.</li>
            <li>Encrypted-at-rest database backups are kept for a short period, up to 14 days, so deleted data can remain in backups for that long before it expires.</li>
        </ul>

        <h2>Deleting your account</h2>
        <p>Individuals, students and examiners can delete their account from <em>Account</em> in their dashboard. You confirm with your password and a link we email you. Deletion removes your profile and your personal data from the database and storage. For individuals this includes all PDFs, papers, attempts and results. For students it removes enrolments, bookings and results. For examiners it removes availability, invitations and uploaded PDFs, and exams assigned to them become unassigned. College administrators cannot delete their account here, because it holds the college itself; contact us to close a college.</p>

        <h2>Your college</h2>
        <p>If you use EXAMLY through a college, the college decides how your exam records are used and can see them. Ask your college about its own policies.</p>

        <h2>Security</h2>
        <p>Connections use HTTPS, passwords are hashed, files sit in private storage, and sign-in attempts are rate limited. No system is perfectly secure, so please use a strong, unique password.</p>

        <h2>Children</h2>
        <p>EXAMLY is meant for students whose school or college has approved its use, and for individuals who are old enough to agree to these terms in their country.</p>

        <h2>Contact</h2>
        <p>Questions or data requests: {CONTACT}.</p>
    </>;
}

function Terms() {
    return <>
        <h1>Terms of use</h1>
        <p className="muted">Last updated {UPDATED}</p>
        <p>By creating an account or using EXAMLY you agree to these terms.</p>

        <h2>Your account</h2>
        <p>Give accurate details, keep your password private, and tell us if you think someone else has used your account. You are responsible for what happens under your account.</p>

        <h2>Your content</h2>
        <p>Only upload material you have the right to use. You keep ownership of your PDFs and questions. You allow EXAMLY to process them, including by sending short passages to AI services, solely to provide the features you ask for. Uploaded PDFs are deleted automatically after 30 days.</p>

        <h2>Fair use of exams</h2>
        <ul>
            <li>Do not cheat, share exam questions where your examiner forbids it, or let someone else sit an exam for you.</li>
            <li>For scheduled college exams, leaving the exam tab is recorded and shown to your examiner. Examiners decide what to do with that information.</li>
            <li>Do not try to break, overload or gain unauthorised access to the service or to other people's data.</li>
        </ul>

        <h2>AI-generated questions</h2>
        <p>Questions are created by AI from your material and can contain mistakes. Review them before using them for anything important. Scores are calculated automatically and are only as good as the questions.</p>

        <h2>Colleges</h2>
        <p>A college administrator is responsible for the examiners and students they add, for the exams they run, and for telling their users how exam data is used.</p>

        <h2>Availability and liability</h2>
        <p>EXAMLY is provided as is, without a guarantee that it will always be available or error free. Do not rely on it as your only means of holding a high-stakes exam. To the extent the law allows, we are not liable for indirect or consequential loss.</p>

        <h2>Ending your use</h2>
        <p>You can delete your account at any time from your dashboard. We may suspend accounts that break these terms.</p>

        <h2>Changes</h2>
        <p>We may update these terms and the privacy policy. If a change is significant we will say so in the app. Continuing to use EXAMLY after a change means you accept it.</p>

        <h2>Contact</h2>
        <p>{CONTACT}</p>
    </>;
}

export default function LegalPage({ page }) {
    return <div className="entry">
        <header className="entry-top">
            <Link to="/" className="entry-logo" aria-label="EXAMLY home"><span className="brand-icon"><img src="/logo.png" alt="" /></span><strong>EXAMLY</strong></Link>
            <Link className="entry-back" to="/"><ArrowLeft size={16} /> Back</Link>
        </header>
        <main className="entry-main"><article className="entry-card legal">{page === 'terms' ? <Terms /> : <Privacy />}</article></main>
        <footer className="entry-foot"><Link to="/privacy">Privacy policy</Link> · <Link to="/terms">Terms of use</Link></footer>
    </div>;
}