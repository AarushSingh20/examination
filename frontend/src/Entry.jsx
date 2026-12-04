import React, { useEffect, useState } from 'react';
import { Routes, Route, Navigate, Link, useNavigate, useParams, useSearchParams } from 'react-router-dom';
import { ArrowLeft, ArrowRight, ClipboardList, Copy, GraduationCap, School, ShieldCheck, UserRound, Check } from 'lucide-react';
import { api, errorMessage } from './api';
import LegalPage from './Legal.jsx';
import AuthPromo from './AuthPromo.jsx';
import Landing from './Landing.jsx';
import Guide from './Guide.jsx';

/* Screens shown before sign-in:
   /                  Individual or education organisation?
   /individual        placeholder (individual dashboard comes later)
   /college           register a college, or sign in to one
   /college/register  register a college (you become its admin)
   /college/login     choose role, then sign in with the college code
   /join/:token       students sign up through an exam link                  */

function Logo() {
    return <Link to="/" className="entry-logo" aria-label="EXAMLY home">
        <span className="brand-icon"><img src="/logo.png" alt="" /></span><strong>EXAMLY</strong>
    </Link>;
}

function Shell({ children, back, split }) {
    if (split) return <div className="entry-split">
        <AuthPromo />
        <section className="auth-pane">
            <header className="auth-pane-top">
                <Link to="/" className="auth-pane-logo" aria-label="EXAMLY home"><span className="brand-icon"><img src="/logo.png" alt="" /></span><strong>EXAMLY</strong></Link>
                {back && <Link className="entry-back" to={back}><ArrowLeft size={16} /> Back</Link>}
            </header>
            <main className="auth-pane-main">{children}</main>
            <footer className="auth-pane-foot">Online examination portal · <Link to="/privacy">Privacy</Link> · <Link to="/terms">Terms</Link></footer>
        </section>
    </div>;
    return <div className="entry">
        <header className="entry-top">
            <Logo />
            {back && <Link className="entry-back" to={back}><ArrowLeft size={16} /> Back</Link>}
        </header>
        <main className="entry-main">{children}</main>
        <footer className="entry-foot">EXAMLY · Online examination portal · <Link to="/privacy">Privacy</Link> · <Link to="/terms">Terms</Link></footer>
    </div>;
}

function Choice({ to, icon: Icon, title, text, cta }) {
    return <Link to={to} className="choice">
        <span className="choice-icon"><Icon size={26} /></span>
        <strong>{title}</strong>
        <span>{text}</span>
        <em>{cta} <ArrowRight size={16} /></em>
    </Link>;
}

let googleScript;
function loadGoogle() {
    googleScript = googleScript || new Promise((resolve, reject) => {
        if (window.google?.accounts?.id) return resolve();
        const tag = document.createElement('script');
        tag.src = 'https://accounts.google.com/gsi/client'; tag.async = true;
        tag.onload = resolve; tag.onerror = reject;
        document.head.appendChild(tag);
    });
    return googleScript;
}

/** "Continue with Google". Shown only when the backend has GOOGLE_CLIENT_ID set. */
function GoogleButton({ onLogin, onError }) {
    const holder = React.useRef(null);
    const [clientId, setClientId] = useState(null);
    useEffect(() => { api.get('/public-config').then(r => setClientId(r.data.google_client_id)).catch(() => { }); }, []);
    useEffect(() => {
        if (!clientId || !holder.current) return;
        let live = true;
        loadGoogle().then(() => {
            if (!live || !holder.current) return;
            window.google.accounts.id.initialize({
                client_id: clientId,
                callback: async ({ credential }) => {
                    try { const { data } = await api.post('/individual/google', { credential }); onLogin(data); }
                    catch (err) { onError(errorMessage(err)); }
                },
            });
            window.google.accounts.id.renderButton(holder.current, { theme: 'outline', size: 'large', text: 'continue_with', width: 320 });
        }).catch(() => onError('Could not load Google sign-in'));
        return () => { live = false; };
    }, [clientId]);
    if (!clientId) return null;
    return <div className="google-wrap"><div className="or-line"><span>or</span></div><div ref={holder} className="google-btn" /></div>;
}

function Individual({ onLogin, busy, setBusy }) {
    const [mode, setMode] = useState('register');
    const [form, setForm] = useState({ name: '', email: '', password: '' });
    const [error, setError] = useState('');
    const set = e => setForm({ ...form, [e.target.name]: e.target.value });
    const register = mode === 'register';

    async function submit(e) {
        e.preventDefault(); setError(''); setBusy(true);
        try {
            const { data } = await api.post(register ? '/individual/register' : '/individual/login', form);
            onLogin(data);
        } catch (err) { setError(errorMessage(err)); }
        finally { setBusy(false); }
    }

    return <Shell split back="/">
        <div className="entry-card">
            <h2>{register ? 'Create your free account' : 'Welcome back'}</h2>
            <p className="muted">{register ? 'Upload your notes, generate practice questions and test yourself any time.' : 'Sign in to your personal workspace.'}</p>
            <form onSubmit={submit} className="entry-form" autoComplete="off">
                {register && <Field label="Your name"><input name="name" value={form.name} onChange={set} required placeholder="Full name" /></Field>}
                <Field label="Email"><input type="email" autoComplete="off" name="email" value={form.email} onChange={set} required placeholder="you@example.com" /></Field>
                <Field label="Password"><input type="password" autoComplete="new-password" name="password" value={form.password} onChange={set} required minLength={register ? 8 : undefined} placeholder={register ? 'At least 8 characters' : 'Your password'} /></Field>
                {error && <div className="alert error">{error}</div>}
                <button className="btn primary wide" disabled={busy}>{busy ? 'Please wait…' : register ? 'Create account' : 'Sign in'}</button>
                {!register && <Link className="forgot-link" to="/forgot-password?type=individual">Forgot password?</Link>}
            </form>
            <GoogleButton onLogin={onLogin} onError={setError} />
            <p className="entry-switch muted">
                {register ? 'Already have an account?' : 'New to EXAMLY?'}{' '}
                <button type="button" className="text-button" onClick={() => { setMode(register ? 'login' : 'register'); setError(''); }}>{register ? 'Sign in' : 'Create an account'}</button>
            </p>
        </div>
    </Shell>;
}

function CollegeHome() {
    return <Shell back="/">
        <h1>Education organisation</h1>
        <p className="entry-sub">Register your college once. After that, admins, examiners and students sign in with your college code.</p>
        <div className="choice-grid">
            <Choice to="/college/register" icon={School} title="Register my college" text="New to EXAMLY? Create your college and become its administrator." cta="Register college" />
            <Choice to="/college/login" icon={ShieldCheck} title="Sign in to my college" text="Your college is already registered. Use your college code to sign in." cta="Sign in" />
        </div>
    </Shell>;
}

function Field({ label, children }) {
    return <label className="entry-field"><span>{label}</span>{children}</label>;
}


/** Step after college registration (or a sign-in attempt before verifying): enter the 6-digit code from the email. */
function VerifyEmail({ pending, onVerified, busy, setBusy, back }) {
    const [code, setCode] = useState('');
    const [error, setError] = useState('');
    const [info, setInfo] = useState(`We emailed a 6-digit code to ${pending.email}. It is valid for 15 minutes.`);
    const [wait, setWait] = useState(30);
    useEffect(() => {
        if (wait <= 0) return undefined;
        const id = setTimeout(() => setWait(wait - 1), 1000);
        return () => clearTimeout(id);
    }, [wait]);

    async function submit(e) {
        e.preventDefault(); setError(''); setInfo(''); setBusy(true);
        try { const { data } = await api.post('/orgs/verify-email', { college_code: pending.college_code, email: pending.email, code }); onVerified(data); }
        catch (err) { setError(errorMessage(err)); }
        finally { setBusy(false); }
    }
    async function resend() {
        setError(''); setInfo(''); setWait(30);
        try { await api.post('/orgs/resend-code', { college_code: pending.college_code, email: pending.email }); setInfo('If this registration is still waiting, a new code is on its way. Check your spam folder too.'); }
        catch (err) { setError(errorMessage(err)); }
    }
    return <Shell split back={back}>
        <div className="entry-card narrow">
            <span className="choice-icon"><ShieldCheck size={26} /></span>
            <h2>Verify your email</h2>
            {info && <p className="muted">{info}</p>}
            <form onSubmit={submit} className="entry-form" autoComplete="off">
                <Field label="6-digit code"><input className="code-input" inputMode="numeric" pattern="[0-9]{6}" maxLength={6} autoFocus value={code} onChange={e => setCode(e.target.value.replace(/\D/g, '').slice(0, 6))} required placeholder="123456" /></Field>
                {error && <div className="alert error">{error}</div>}
                <button className="btn primary wide" disabled={busy || code.length !== 6}>{busy ? 'Checking…' : 'Verify and continue'}</button>
            </form>
            <p className="entry-switch muted">Did not get it? <button type="button" className="text-button" disabled={wait > 0} onClick={resend}>{wait > 0 ? `Send a new code in ${wait}s` : 'Send a new code'}</button></p>
        </div>
    </Shell>;
}

function CollegeRegister({ onLogin, busy, setBusy }) {
    const [form, setForm] = useState({ college_name: '', admin_name: '', email: '', password: '' });
    const [error, setError] = useState('');
    const [created, setCreated] = useState(null);
    const [pending, setPending] = useState(null);
    const [copied, setCopied] = useState(false);
    const set = e => setForm({ ...form, [e.target.name]: e.target.value });

    async function submit(e) {
        e.preventDefault(); setError(''); setBusy(true);
        try { const { data } = await api.post('/orgs/register', form); setPending(data); }
        catch (err) { setError(errorMessage(err)); }
        finally { setBusy(false); }
    }
    async function copy() {
        try { await navigator.clipboard.writeText(created.college_code); setCopied(true); } catch { /* clipboard unavailable */ }
    }

    if (pending && !created) return <VerifyEmail pending={pending} onVerified={setCreated} busy={busy} setBusy={setBusy} />;

    if (created) return <Shell>
        <div className="entry-card narrow">
            <span className="choice-icon ok"><Check size={26} /></span>
            <h2>{created.user.organization.name} is registered</h2>
            <p className="muted">This is your college code. Examiners and students need it to sign in, so save it and share it with them.</p>
            <div className="college-code">{created.college_code}</div>
            <div className="inline-actions">
                <button type="button" className="btn secondary" onClick={copy}><Copy size={16} /> {copied ? 'Copied' : 'Copy code'}</button>
                <button type="button" className="btn primary" onClick={() => onLogin(created)}>Go to my dashboard <ArrowRight size={16} /></button>
            </div>
        </div>
    </Shell>;

    return <Shell split back="/college">
        <div className="entry-card">
            <h2>Register your college</h2>
            <p className="muted">You will be the administrator. You can add examiners and courses after this.</p>
            <form onSubmit={submit} className="entry-form" autoComplete="off">
                <Field label="College or school name"><input name="college_name" value={form.college_name} onChange={set} required minLength={2} maxLength={160} placeholder="e.g. Sunrise Engineering College" /></Field>
                <Field label="Your name"><input name="admin_name" value={form.admin_name} onChange={set} required placeholder="Full name" /></Field>
                <Field label="Your email"><input type="email" autoComplete="off" name="email" value={form.email} onChange={set} required placeholder="you@college.edu" /></Field>
                <Field label="Password"><input type="password" autoComplete="new-password" name="password" value={form.password} onChange={set} required minLength={8} placeholder="At least 8 characters" /></Field>
                {error && <div className="alert error">{error}</div>}
                <button className="btn primary wide" disabled={busy}>{busy ? 'Please wait…' : 'Register college'}</button>
            </form>
        </div>
    </Shell>;
}

const ROLES = [
    { id: 'student', title: 'Student', icon: GraduationCap, text: 'Take exams. New here? Use the link your examiner shared.' },
    { id: 'examiner', title: 'Examiner', icon: ClipboardList, text: 'Prepare question papers and see results.' },
    { id: 'admin', title: 'Admin', icon: ShieldCheck, text: 'Manage courses, exams and people.' },
];

function CollegeLogin({ onLogin, busy, setBusy }) {
    const [role, setRole] = useState(null);
    const [form, setForm] = useState({ college_code: '', email: '', password: '' });
    const [error, setError] = useState('');
    const [pending, setPending] = useState(null);
    const set = e => setForm({ ...form, [e.target.name]: e.target.value });

    async function submit(e) {
        e.preventDefault(); setError(''); setBusy(true);
        try { const { data } = await api.post('/auth/login', { ...form, role }); onLogin(data); }
        catch (err) {
            const d = err?.response?.data;
            if (d?.verification_required) {   // registered but never confirmed the email: send a fresh code
                try { await api.post('/orgs/resend-code', { college_code: d.college_code, email: d.email }); } catch { /* the code screen can resend */ }
                setPending(d);
            } else setError(errorMessage(err));
        }
        finally { setBusy(false); }
    }

    if (pending) return <VerifyEmail pending={pending} onVerified={onLogin} busy={busy} setBusy={setBusy} back="/college" />;

    if (!role) return <Shell back="/college">
        <h1>Who is signing in?</h1>
        <p className="entry-sub">Choose your role. Your account must have been created with this role.</p>
        <div className="choice-grid three">
            {ROLES.map(r => <button key={r.id} type="button" className="choice" onClick={() => setRole(r.id)}>
                <span className="choice-icon"><r.icon size={26} /></span><strong>{r.title}</strong><span>{r.text}</span>
                <em>Continue <ArrowRight size={16} /></em>
            </button>)}
        </div>
    </Shell>;

    const title = ROLES.find(r => r.id === role).title;
    const hint = { student: 'New student? Open the exam link your examiner shared to create your account.', examiner: 'Examiner accounts are created by your college admin.', admin: 'Register your college first if you have not yet.' }[role];
    return <Shell split back="/college">
        <div className="entry-card">
            <h2>Sign in as {title}</h2>
            <p className="muted">Not a {title.toLowerCase()}? <button type="button" className="text-button" onClick={() => { setRole(null); setError(''); }}>Change role</button></p>
            <form onSubmit={submit} className="entry-form" autoComplete="off">
                <Field label="College code"><input name="college_code" value={form.college_code} onChange={set} required placeholder="e.g. SUN-4821" autoCapitalize="characters" /></Field>
                <Field label="Email"><input type="email" autoComplete="off" name="email" value={form.email} onChange={set} required placeholder="you@college.edu" /></Field>
                <Field label="Password"><input type="password" autoComplete="new-password" name="password" value={form.password} onChange={set} required placeholder="Your password" /></Field>
                {error && <div className="alert error">{error}</div>}
                <button className="btn primary wide" disabled={busy}>{busy ? 'Please wait…' : 'Sign in'}</button>
                <Link className="forgot-link" to="/forgot-password?type=college">Forgot password?</Link>
            </form>
            <p className="entry-switch muted">{hint}</p>
        </div>
    </Shell>;
}

/* ---------- Exam sign-up link: /join/:token ---------- */

const startOn = section => sessionStorage.setItem('examly_start', section);

function useJoinInfo(token) {
    const [state, setState] = useState({ loading: true, info: null, error: '' });
    useEffect(() => {
        let live = true;
        api.get(`/join/${token}`)
            .then(({ data }) => live && setState({ loading: false, info: data, error: '' }))
            .catch(err => live && setState({ loading: false, info: null, error: errorMessage(err) }));
        return () => { live = false; };
    }, [token]);
    return state;
}

function LinkProblem({ message, to = '/' }) {
    return <div className="entry-card narrow">
        <span className="choice-icon"><ShieldCheck size={26} /></span>
        <h2>This link cannot be used</h2>
        <p className="muted">{message}</p>
        <Link className="btn primary" to={to}>Go to EXAMLY</Link>
    </div>;
}

function JoinPage({ onLogin, busy, setBusy }) {
    const { token } = useParams();
    const { loading, info, error: loadError } = useJoinInfo(token);
    const [signIn, setSignIn] = useState(false);
    const [form, setForm] = useState({ name: '', roll_no: '', email: '', password: '' });
    const [error, setError] = useState('');
    const set = e => setForm({ ...form, [e.target.name]: e.target.value });

    async function submit(e) {
        e.preventDefault(); setError(''); setBusy(true);
        try {
            let data;
            if (signIn) {
                ({ data } = await api.post('/auth/login', { college_code: info.college.code, email: form.email, password: form.password, role: 'student' }));
                sessionStorage.setItem('examination_token', data.access_token);   // needed for the enroll call
                await api.post(`/join/${token}/enroll`);
            } else {
                ({ data } = await api.post(`/join/${token}/register`, form));
            }
            startOn('Slots');
            onLogin(data);
        } catch (err) { sessionStorage.removeItem('examination_token'); setError(errorMessage(err)); }
        finally { setBusy(false); }
    }

    return <Shell>
        {loading && <p className="muted">Checking your link…</p>}
        {loadError && <LinkProblem message={loadError} />}
        {info && <div className="entry-card">
            <span className="pill-soft">{info.college.name}</span>
            <h2>{signIn ? 'Sign in to join' : 'Create your student account'}</h2>
            <p className="muted">You are joining <strong>{info.exam.course_code} · {info.exam.course}</strong> for the exam <strong>{info.exam.title}</strong>. Your college code is <strong>{info.college.code}</strong>. Keep it, because you need it to sign in next time.</p>
            <form onSubmit={submit} className="entry-form" autoComplete="off">
                {!signIn && <Field label="Full name"><input name="name" value={form.name} onChange={set} required placeholder="Your full name" /></Field>}
                {!signIn && <Field label="Roll number"><input name="roll_no" value={form.roll_no} onChange={set} required maxLength={40} placeholder="e.g. 21CS045" /></Field>}
                <Field label="Email"><input type="email" autoComplete="off" name="email" value={form.email} onChange={set} required placeholder="you@college.edu" /></Field>
                <Field label="Password"><input type="password" autoComplete="new-password" name="password" value={form.password} onChange={set} required minLength={signIn ? 1 : 8} placeholder={signIn ? 'Your password' : 'At least 8 characters'} /></Field>
                {error && <div className="alert error">{error}</div>}
                <button className="btn primary wide" disabled={busy}>{busy ? 'Please wait…' : signIn ? 'Sign in and join' : 'Create account and join'}</button>
            </form>
            <p className="entry-switch">{signIn ? 'New here?' : 'Already have an account?'} <button type="button" className="text-button" onClick={() => { setSignIn(!signIn); setError(''); }}>{signIn ? 'Create an account' : 'Sign in instead'}</button></p>
        </div>}
    </Shell>;
}

/* A signed-in user opened a link: students are enrolled, others get an explanation. */
export function JoinLoggedIn({ user }) {
    const { token } = useParams();
    const navigate = useNavigate();
    const { loading, info, error: loadError } = useJoinInfo(token);
    const [error, setError] = useState('');
    const [busy, setBusy] = useState(false);

    async function enroll() {
        setBusy(true); setError('');
        try { await api.post(`/join/${token}/enroll`); startOn('Slots'); navigate('/', { replace: true }); }
        catch (err) { setError(errorMessage(err)); setBusy(false); }
    }

    let body;
    if (loading) body = <p className="muted">Checking your link…</p>;
    else if (loadError) body = <LinkProblem message={loadError} />;
    else if (user.role !== 'student') body = <LinkProblem message={`Exam links are for students. You are signed in as ${user.role}.`} />;
    else if (user.organization?.code !== info.college.code) body = <LinkProblem message="This exam belongs to a different college than your account." />;
    else body = <div className="entry-card narrow">
        <span className="choice-icon"><GraduationCap size={26} /></span>
        <h2>Join {info.exam.course_code} · {info.exam.course}</h2>
        <p className="muted">Exam: <strong>{info.exam.title}</strong> at {info.college.name}. After joining you can book a slot.</p>
        {error && <div className="alert error">{error}</div>}
        <button type="button" className="btn primary" disabled={busy} onClick={enroll}>{busy ? 'Please wait…' : 'Join this course'}</button>
    </div>;
    return <Shell back="/">{body}</Shell>;
}

function ForgotPassword() {
    const [params] = useSearchParams();
    const college = params.get('type') === 'college';
    const [form, setForm] = useState({ college_code: '', email: '' });
    const [state, setState] = useState({ busy: false, done: '', error: '' });
    const set = e => setForm({ ...form, [e.target.name]: e.target.value });

    async function submit(e) {
        e.preventDefault(); setState({ busy: true, done: '', error: '' });
        try {
            const { data } = await api.post('/auth/forgot-password', college ? form : { email: form.email });
            setState({ busy: false, done: data.message, error: '' });
        } catch (err) { setState({ busy: false, done: '', error: errorMessage(err) }); }
    }

    return <Shell split back={college ? '/college/login' : '/individual'}>
        <div className="entry-card">
            <h2>Reset your password</h2>
            <p className="muted">Enter your {college ? 'college code and ' : ''}email. We will send you a link to choose a new password.</p>
            {state.done ? <div className="alert success">{state.done}</div> :
                <form onSubmit={submit} className="entry-form" autoComplete="off">
                    {college && <Field label="College code"><input name="college_code" value={form.college_code} onChange={set} required placeholder="e.g. SUN-4821" autoCapitalize="characters" /></Field>}
                    <Field label="Email"><input type="email" autoComplete="off" name="email" value={form.email} onChange={set} required placeholder="you@example.com" /></Field>
                    {state.error && <div className="alert error">{state.error}</div>}
                    <button className="btn primary wide" disabled={state.busy}>{state.busy ? 'Sending…' : 'Send reset link'}</button>
                </form>}
        </div>
    </Shell>;
}

function ResetPassword() {
    const { token } = useParams();
    const [form, setForm] = useState({ new_password: '', confirm: '' });
    const [state, setState] = useState({ busy: false, done: false, error: '' });
    const set = e => setForm({ ...form, [e.target.name]: e.target.value });

    async function submit(e) {
        e.preventDefault();
        if (form.new_password !== form.confirm) return setState({ busy: false, done: false, error: 'The passwords do not match' });
        setState({ busy: true, done: false, error: '' });
        try { await api.post('/auth/reset-password', { token, new_password: form.new_password }); setState({ busy: false, done: true, error: '' }); }
        catch (err) { setState({ busy: false, done: false, error: errorMessage(err) }); }
    }

    return <Shell split back="/">
        <div className="entry-card">
            <h2>Choose a new password</h2>
            {state.done ? <>
                <div className="alert success">Password updated. You can sign in now.</div>
                <p className="entry-switch muted"><Link to="/">Go to sign in</Link></p>
            </> : <form onSubmit={submit} className="entry-form" autoComplete="off">
                <Field label="New password"><input type="password" autoComplete="new-password" name="new_password" value={form.new_password} onChange={set} required minLength={8} maxLength={128} placeholder="At least 8 characters" /></Field>
                <Field label="Confirm new password"><input type="password" autoComplete="new-password" name="confirm" value={form.confirm} onChange={set} required minLength={8} /></Field>
                {state.error && <div className="alert error">{state.error} {state.error.includes('expired') && <Link to="/">Start again</Link>}</div>}
                <button className="btn primary wide" disabled={state.busy}>{state.busy ? 'Saving…' : 'Update password'}</button>
            </form>}
        </div>
    </Shell>;
}

function ConfirmDelete() {
    const { token } = useParams();
    const [state, setState] = useState({ busy: false, done: false, error: '' });
    async function confirm() {
        setState({ busy: true, done: false, error: '' });
        try { await api.post('/auth/delete-account/confirm', { token }); sessionStorage.removeItem('examination_token'); setState({ busy: false, done: true, error: '' }); }
        catch (err) { setState({ busy: false, done: false, error: errorMessage(err) }); }
    }
    return <Shell back="/">
        <div className="entry-card">
            <h2>Delete your account</h2>
            {state.done ? <>
                <div className="alert success">Your account and all of its data have been deleted.</div>
                <p className="entry-switch muted"><Link to="/">Back to home</Link></p>
            </> : <>
                <p className="muted">This permanently deletes your account, uploaded PDFs, question papers and results. It cannot be undone.</p>
                {state.error && <div className="alert error">{state.error}</div>}
                <button className="btn danger wide" disabled={state.busy} onClick={confirm}>{state.busy ? 'Deleting…' : 'Yes, delete everything'}</button>
            </>}
        </div>
    </Shell>;
}

export default function Entry({ onLogin, busy, setBusy }) {
    return <Routes>
        <Route path="/" element={<Landing />} />
        <Route path="/individual" element={<Individual onLogin={onLogin} busy={busy} setBusy={setBusy} />} />
        <Route path="/college" element={<CollegeHome />} />
        <Route path="/college/register" element={<CollegeRegister onLogin={onLogin} busy={busy} setBusy={setBusy} />} />
        <Route path="/college/login" element={<CollegeLogin onLogin={onLogin} busy={busy} setBusy={setBusy} />} />
        <Route path="/guide" element={<Guide />} />
        <Route path="/privacy" element={<LegalPage page="privacy" />} />
        <Route path="/terms" element={<LegalPage page="terms" />} />
        <Route path="/forgot-password" element={<ForgotPassword />} />
        <Route path="/reset-password/:token" element={<ResetPassword />} />
        <Route path="/confirm-delete/:token" element={<ConfirmDelete />} />
        <Route path="/join/:token" element={<JoinPage onLogin={onLogin} busy={busy} setBusy={setBusy} />} />
        <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>;
}