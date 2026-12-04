import React, { useEffect, useState, useCallback } from 'react';
import { Routes, Route, Navigate, useNavigate, useLocation } from 'react-router-dom';
import { LayoutDashboard, BookOpen, CalendarDays, Users, GraduationCap, ClipboardList, LogOut, Plus, Check, Clock, ChartNoAxesColumnIncreasing, Menu, Search, Bell, ChevronLeft, ChevronRight, FileQuestion, ShieldCheck, ArrowRight, LockKeyhole, Mail, UserRound, ClipboardCheck, CalendarCheck2, AlertCircle, KeyRound } from 'lucide-react';
import './source-workspace.css';
import { api, errorMessage } from './api';
import Entry, { JoinLoggedIn } from './Entry.jsx';
import { IndividualExams, History } from './Individual.jsx';
import Account from './Account.jsx';
import OrgLogo from './OrgLogo.jsx';
import LegalPage from './Legal.jsx';
import Guide from './Guide.jsx';
import ExamRunner from './ExamRunner.jsx';

const icons = { Account: KeyRound, 'My exams': ClipboardCheck, History: Clock, Students: GraduationCap, Sources: BookOpen, Invitations: Mail, Overview: LayoutDashboard, Courses: BookOpen, Exams: ClipboardList, People: Users, Slots: CalendarDays, Availability: CalendarCheck2, Bookings: CalendarDays, Questions: FileQuestion, Results: ChartNoAxesColumnIncreasing, 'My Courses': GraduationCap };
const menus = { individual: ['My exams', 'Sources', 'Questions', 'History', 'Account'], admin: ['Overview', 'Courses', 'Exams', 'Invitations', 'People', 'Slots', 'Bookings', 'Students', 'Results', 'Account'], examiner: ['Overview', 'Exams', 'Sources', 'Invitations', 'Availability', 'Questions', 'Bookings', 'Students', 'Results', 'Account'], student: ['Overview', 'My Courses', 'Exams', 'Slots', 'Bookings', 'Results', 'Account'] };
const colors = ['purple', 'blue', 'orange', 'green', 'pink'];

function App() {
    const navigate = useNavigate();
    const [user, setUser] = useState(() => { try { return JSON.parse(sessionStorage.getItem('examination_user') || 'null') } catch { return null } });
    const [busy, setBusy] = useState(false);
    function signedIn(data) { sessionStorage.setItem('examination_token', data.access_token); sessionStorage.setItem('examination_user', JSON.stringify(data.user)); setUser(data.user); navigate('/', { replace: true }) }
    function logout() { sessionStorage.removeItem('examination_token'); sessionStorage.removeItem('examination_user'); setUser(null); navigate('/', { replace: true }) }
    useEffect(() => {
        if (!user) return undefined;
        const load = () => api.get('/auth/me').then(({ data }) => { sessionStorage.setItem('examination_user', JSON.stringify(data)); setUser(data) }).catch(logout);
        load();
        window.addEventListener('examly-refresh-user', load);   // e.g. after the admin changes the college logo
        return () => window.removeEventListener('examly-refresh-user', load);
    }, [!!user]);
    if (user) return <Routes><Route path="/join/:token" element={<JoinLoggedIn user={user} />} /><Route path="/guide" element={<Guide />} /><Route path="/privacy" element={<LegalPage page="privacy" />} /><Route path="/terms" element={<LegalPage page="terms" />} /><Route path="/*" element={<Workspace user={user} logout={logout} />} /></Routes>;
    return <Entry onLogin={signedIn} busy={busy} setBusy={setBusy} />;
}

function Brand({ sub = 'EXAM PORTAL' }) { return <div className="brand"><span className="brand-icon"><img src="/logo.png" alt="" /></span><span>EXAMLY<small title={sub}>{sub}</small></span></div> }
function NotificationBell({ go }) {
    const [open, setOpen] = useState(false);
    const [count, setCount] = useState(0);
    const [page, setPage] = useState({ items: [], next_before_id: null });
    const [cursor, setCursor] = useState(null);
    const [version, setVersion] = useState(0);
    const [loading, setLoading] = useState(true);
    const [error, setError] = useState('');
    const [marking, setMarking] = useState(null);
    useEffect(() => {
        let active = true;
        let timer;
        async function load() {
            try {
                const { data } = await api.get('/notifications', { params: cursor ? { before_id: cursor } : {} });
                if (active) { setPage(data); setCount(data.unread_count); setError(''); }
            } catch (err) {
                if (active) setError(errorMessage(err));
            } finally {
                if (active) { setLoading(false); timer = setTimeout(load, 30000); }
            }
        }
        setLoading(true);
        load();
        return () => { active = false; clearTimeout(timer); };
    }, [cursor, open, version]);
    async function mark(id) {
        setMarking(id);
        try {
            await api.patch(`/notifications/${id}/read`);
            setVersion(v => v + 1);
        } catch (err) { setError(errorMessage(err)); }
        finally { setMarking(null); }
    }
    return <div style={{ position: 'relative' }}>
        <button className="btn secondary small" aria-label={`Notifications, ${count} unread`}
            aria-expanded={open} onClick={() => { setCursor(null); setOpen(!open); }}>
            <Bell size={18} />{count > 0 && <strong>{count}</strong>}
        </button>
        {open && <section aria-label="Notifications" className="panel"
            style={{ position: 'fixed', top: '4.5rem', right: '1rem', width: 'min(25rem, calc(100vw - 2rem))', maxHeight: '70vh', overflowY: 'auto', zIndex: 50, background: 'white' }}>
            <div className="panel-head"><h3>Notifications</h3><Button secondary onClick={() => setOpen(false)}>Close</Button></div>
            <Notice message={error} />
            {loading ? <p>Loading…</p> : !error && !page.items.length && <p>No notifications yet.</p>}
            {!loading && page.items.map(note => <article key={note.id} style={{ padding: '0.75rem 0', borderBottom: '1px solid #ddd' }}>
                <strong>{note.title}</strong><p>{note.body}</p><small>{date(note.created_at)}</small>
                {!note.is_read && <div><Button disabled={marking !== null} onClick={() => mark(note.id)}>Mark as read</Button></div>}
            </article>)}
            <div className="inline-actions">
                {cursor && <Button secondary onClick={() => setCursor(null)}>Newest</Button>}
                {!loading && page.next_before_id && <Button secondary onClick={() => setCursor(page.next_before_id)}>Older</Button>}
                <Button onClick={() => { setOpen(false); go('Invitations'); }}>Open invitations</Button>
            </div>
        </section>}
    </div>;
}

function Workspace({ user, logout }) {
    const [section, setSection] = useState(() => { const s = sessionStorage.getItem('examly_start'); return s && (menus[user.role] || []).includes(s) ? s : (menus[user.role] || ['Overview'])[0] }), [drawer, setDrawer] = useState(false), [refresh, setRefresh] = useState(0);
    useEffect(() => { sessionStorage.removeItem('examly_start') }, []);
    const update = () => setRefresh(n => n + 1);
    const navigate = useNavigate();
    const sections = menus[user.role] || menus.student;
    const go = s => { setSection(s); setDrawer(false) };
    return <div className="app-shell"><aside className={`sidebar ${drawer ? 'open' : ''}`}><Brand sub={user.role === 'individual' ? 'Personal workspace' : 'EXAM PORTAL'} />{user.role !== 'individual' && user.organization && <div className="org-card"><OrgLogo org={user.organization} size={44} /><div><strong title={user.organization.name}>{user.organization.name}</strong><small>College code {user.organization.code}</small></div></div>}<div className="workspace-label">WORKSPACE</div><nav>{sections.map(s => { const I = icons[s]; return <button key={s} onClick={() => go(s)} className={`nav-link ${s === section ? 'active' : ''}`}><I size={19} /><span>{s}</span>{s === section && <span className="active-indicator" />}</button> })}</nav><div className="sidebar-bottom"><button className="nav-link" onClick={logout}><LogOut size={19} /> Sign out</button></div></aside><main className="main"><header className="topbar"><div className="top-left"><button className="icon-btn mobile-menu" aria-label="Open menu" onClick={() => setDrawer(!drawer)}><Menu size={21} /></button><div className="breadcrumb">Workspace <ChevronRight size={15} /> <strong>{section}</strong></div></div><div className="top-actions">{(user.role === 'admin' || user.role === 'examiner') && <NotificationBell key={user.id} go={go} />}<span className="role-label">{user.role} workspace</span><span className="avatar">{user.name.split(' ').map(p => p[0]).slice(0, 2).join('').toUpperCase()}</span><div className="account-name"><strong>{user.name}</strong><small>{user.email}</small></div></div></header><div className="content"><div className="page-heading"><div><p className="eyebrow">{user.role.toUpperCase()} / {section.toUpperCase()}</p><h1>{section === 'Overview' ? `Good to see you, ${user.name.split(' ')[0]} 👋` : section}</h1><p className="muted">{section === 'Overview' ? `Here's what's happening across your ${user.role} workspace.` : 'Manage your examination workflow in one place.'}</p></div><div className="date-chip"><CalendarDays size={17} />{new Date().toLocaleDateString(undefined, { day: 'numeric', month: 'short', year: 'numeric' })}</div></div><Section key={`${user.role}-${section}`} section={section} user={user} refresh={refresh} update={update} navigateTo={go} /></div></main>{drawer && <div className="backdrop" onClick={() => setDrawer(false)} />}</div>;
}

function useLoad(url, refresh = 0) { const [data, setData] = useState([]), [loading, setLoading] = useState(true), [error, setError] = useState(''); useEffect(() => { let live = true; setLoading(true); api.get(url).then(r => { if (live) { setData(r.data); setError('') } }).catch(e => { if (live) setError(errorMessage(e)) }).finally(() => { if (live) setLoading(false) }); return () => { live = false } }, [url, refresh]); return { data, loading, error } }
function Notice({ message, type = 'error' }) { return message ? <div className={`alert ${type}`}>{type === 'error' ? <AlertCircle size={17} /> : <Check size={17} />} {message}</div> : null }
function ActionForm({ fields, onSave, submit = 'Create', onDone }) { const initial = Object.fromEntries(fields.map(f => [f.name, f.default ?? ''])); const [form, setForm] = useState(initial), [working, setWorking] = useState(false), [error, setError] = useState(''); async function send(e) { e.preventDefault(); setWorking(true); setError(''); try { await onSave(form); setForm(initial); onDone?.() } catch (e) { setError(errorMessage(e)) } finally { setWorking(false) } } return <form className="form-grid" onSubmit={send}>{fields.map(f => <label key={f.name} className={f.wide ? 'span-2' : ''}>{f.label}<div>{f.type === 'select' ? <select required={f.required !== false} value={form[f.name]} onChange={e => setForm({ ...form, [f.name]: e.target.value })}><option value="">{f.placeholder ?? `Select ${f.label}`}</option>{f.options?.map(o => <option key={o.value} value={o.value}>{o.label}</option>)}</select> : f.type === 'textarea' ? <textarea required={f.required !== false} value={form[f.name]} placeholder={f.placeholder || ''} onChange={e => setForm({ ...form, [f.name]: e.target.value })} /> : <input type={f.type || 'text'} autoComplete={f.type === 'password' ? 'new-password' : 'off'} value={form[f.name]} min={f.min} placeholder={f.placeholder || ''} required={f.required !== false} onChange={e => setForm({ ...form, [f.name]: e.target.value })} />}</div></label>)}<div className="span-2"><Notice message={error} /><button disabled={working} className="btn primary" type="submit"><Plus size={17} />{working ? 'Saving...' : submit}</button></div></form> }
function Panel({ title, sub, children, action }) { return <div className="panel"><div className="panel-head"><div><h3>{title}</h3>{sub && <p>{sub}</p>}</div>{action}</div>{children}</div> }
function Table({ headers, rows, empty = 'Nothing here yet' }) { return <div className="table-scroll"><table><thead><tr>{headers.map(h => <th key={h}>{h}</th>)}</tr></thead><tbody>{rows.length ? rows.map((r, i) => <tr key={i}>{r.map((v, j) => <td key={j}>{v}</td>)}</tr>) : <tr><td colSpan={headers.length} className="empty">{empty}</td></tr>}</tbody></table></div> }
function Chip({ children, tone = 'gray' }) { return <span className={`chip ${tone}`}>{children}</span> }
function date(s) { return s ? new Date(s).toLocaleString(undefined, { dateStyle: 'medium', timeStyle: 'short' }) : '—' }
function Button({ children, onClick, secondary = false, disabled = false }) { return <button disabled={disabled} className={`btn ${secondary ? 'secondary' : 'primary'} small`} onClick={onClick}>{children}</button> }
function Section({ section, user, refresh, update, navigateTo }) { switch (section) { case 'Sources': return <Sources />; case 'Invitations': return <Invitations user={user} refresh={refresh} update={update} />; case 'Overview': return <Overview user={user} refresh={refresh} navigateTo={navigateTo} />; case 'Courses': case 'My Courses': return <Courses user={user} refresh={refresh} update={update} />; case 'People': return <People refresh={refresh} update={update} />; case 'Exams': return <Exams user={user} refresh={refresh} update={update} navigateTo={navigateTo} />; case 'Availability': return <Availability refresh={refresh} update={update} />; case 'Slots': return <Slots user={user} refresh={refresh} update={update} />; case 'Bookings': return <Bookings user={user} refresh={refresh} />; case 'Questions': return <Questions user={user} refresh={refresh} update={update} />; case 'Account': return <Account user={user} />; case 'My exams': return <IndividualExams refresh={refresh} update={update} navigateTo={navigateTo} />; case 'History': return <History refresh={refresh} />; case 'Students': return <Students refresh={refresh} />; case 'Results': return <Results user={user} refresh={refresh} />; default: return null } }
function Overview({ user, refresh, navigateTo }) { const { data, loading, error } = useLoad('/dashboard', refresh); const stats = data.stats || {}; const statIcons = [Users, BookOpen, ClipboardList, CalendarDays, ChartNoAxesColumnIncreasing]; return <><Notice message={error} />{data.college && <Panel title="Your college code" sub={user.role === 'admin' ? 'Examiners and students need this code to sign in to your college.' : 'You need this code, with your email and password, to sign in next time.'}><div className="college-code">{data.college.code}</div></Panel>}<div className="stats-grid">{Object.entries(stats).map(([name, value], i) => { const I = statIcons[i % statIcons.length]; return <div className="stat-card" key={name}><div className={`stat-icon ${colors[i % colors.length]}`}><I size={22} /></div><span className="stat-label">{name}</span><div className="stat-number">{value}</div><div className="stat-foot">Live workspace data <span>↗</span></div></div> })}{loading && <p className="muted">Loading dashboard...</p>}</div><div className="overview-grid"><Panel title={user.role === 'student' ? 'Your upcoming bookings' : 'Recently managed exams'} sub="A quick look at your activity" action={<button className="text-button" onClick={() => navigateTo(user.role === 'student' ? 'Bookings' : 'Exams')}>View all <ArrowRight size={14} /></button>}>{user.role === 'student' ? <Table headers={['Exam', 'Scheduled for']} rows={(data.bookings || []).map(x => [x.exam, date(x.starts_at)])} /> : <Table headers={['Exam', 'Course', 'Status']} rows={(data.recent_exams || []).map(x => [x.title, x.course, <Chip tone={x.status === 'published' ? 'green' : 'orange'}>{x.status}</Chip>])} />}</Panel><Panel title="Quick actions" sub="Pick up where you left off"><div className="quick-actions">{(user.role === 'admin' ? [['Manage courses', 'Courses'], ['Schedule examinations', 'Exams'], ['Manage exam slots', 'Slots']] : user.role === 'examiner' ? [['View assigned exams', 'Exams'], ['Write exam questions', 'Questions'], ['Set availability', 'Availability']] : [['Find available exams', 'Exams'], ['Book a slot', 'Slots'], ['View results', 'Results']]).map(([name, target]) => <button key={name} onClick={() => navigateTo(target)}><span>{name}</span><ArrowRight size={17} /></button>)}</div></Panel></div></> }
function Courses({ user, refresh, update }) { const { data, error } = useLoad('/courses', refresh); const mine = useLoad('/enrollments/me', refresh); const [message, setMessage] = useState(''); const enrolled = new Set((mine.data || []).map(x => x.id)); async function enroll(course) { try { await api.post('/enrollments', { course_id: course.id }); setMessage('Enrolled successfully'); update() } catch (e) { setMessage(errorMessage(e)) } } return <><Notice message={error} /><Notice message={message} type={message === 'Enrolled successfully' ? 'success' : 'error'} />{user.role === 'admin' && <Panel title="Create a course" sub="Add a new course to your catalog"><ActionForm fields={[{ name: 'code', label: 'Course code', placeholder: 'CS201' }, { name: 'title', label: 'Course title', placeholder: 'Data Structures' }, { name: 'description', label: 'Description', wide: true, required: false }]} onSave={d => api.post('/courses', d)} onDone={update} /></Panel>}<Panel title="Course catalog" sub={`${data.length} available courses`}><Table headers={['Code', 'Course name', 'Description', ...(user.role === 'student' ? ['Enrollment'] : [])]} rows={data.map(c => [<strong>{c.code}</strong>, c.title, c.description || '—', ...(user.role === 'student' ? [enrolled.has(c.id) ? <Chip tone="green">Enrolled</Chip> : <Button onClick={() => enroll(c)}>Enroll</Button>] : [])])} /></Panel></> }
function People({ refresh, update }) { const { data, error } = useLoad('/users', refresh); const [reset, setReset] = useState(null), [resetError, setResetError] = useState(''); async function resetPassword(u) { if (!window.confirm(`Set a new temporary password for ${u.name}? They will be signed out everywhere.`)) return; setResetError(''); setReset(null); try { const { data: r } = await api.post(`/users/${u.id}/reset-password`, {}); setReset({ name: u.name, email: u.email, password: r.temporary_password }) } catch (e) { setResetError(errorMessage(e)) } } return <><Notice message={error || resetError} />{reset && <div className="alert success reset-box"><div>New temporary password for <strong>{reset.name}</strong> ({reset.email}): <code>{reset.password}</code><br /><small>Share it privately. It is shown only now. Ask them to change it from Account after signing in.</small></div><button type="button" className="btn secondary" onClick={() => setReset(null)}>Done</button></div>}<Panel title="Add an examiner" sub="Examiner login credentials are created here"><ActionForm fields={[{ name: 'name', label: 'Full name', placeholder: 'Dr. Aditi Sharma' }, { name: 'email', label: 'Email', type: 'email', placeholder: 'faculty@university.edu' }, { name: 'password', label: 'Temporary password', type: 'password', wide: true, placeholder: 'At least 8 characters' }]} onSave={d => api.post('/users/examiners', d)} onDone={update} /></Panel><Panel title="Directory" sub={`${data.length} registered users`}><Table headers={['Name', 'Email', 'Roll no', 'Role', 'Actions']} rows={data.map(u => [<strong>{u.name}</strong>, u.email, u.roll_no || '—', <Chip tone={u.role === 'admin' ? 'purple' : u.role === 'examiner' ? 'blue' : 'green'}>{u.role}</Chip>, u.role === 'admin' ? '—' : <Button secondary onClick={() => resetPassword(u)}>Reset password</Button>])} /></Panel></> }
function Sources() {
    const { data: exams, error, loading } = useLoad('/exams');
    const [selected, setSelected] = useState(() => sessionStorage.getItem('examly_exam') || '');
    return <>
        <Panel title="Exam sources" sub="Choose the assigned exam for this PDF.">
            <Notice message={error} />
            {loading ? <p>Loading exams…</p> : !error && (
                exams.length ? <label className="select-alone">Examination
                    <select value={selected} onChange={event => setSelected(event.target.value)}>
                        <option value="">Select an exam</option>
                        {exams.map(exam => <option key={exam.id} value={exam.id}>{exam.title} (#{exam.id})</option>)}
                    </select>
                </label> : <p>You have no assigned exams yet.</p>
            )}
        </Panel>
        {selected && <ExamSources key={selected} examId={selected} editable={exams.some(exam => String(exam.id) === selected && exam.status === 'draft')} />}
    </>;
}

function PassageSearch({ url, openPage }) {
    const [query, setQuery] = useState('');
    const [busy, setBusy] = useState(false);
    const [matches, setMatches] = useState(null);
    const [error, setError] = useState('');
    async function search(event) {
        event.preventDefault();
        if (!query.trim() || busy) return;
        setBusy('search');
        setError('');
        setMatches(null);
        try {
            const { data } = await api.get(url + '/search', { params: { q: query.trim() } });
            setMatches(data.matches);
        } catch (err) {
            setError(errorMessage(err));
        } finally {
            setBusy(false);
        }
    }
    return <section className="pdf-tools">
        <form className="pdf-search" onSubmit={search}>
            <label>Keywords in this PDF
                <input value={query} maxLength={200} disabled={!!busy}
                    onChange={event => { setQuery(event.target.value); setMatches(null); setError(''); }} />
            </label>
            <div><button className="btn primary" disabled={busy || !query.trim()}>
                {busy === 'search' ? 'Searching…' : 'Find passages'}
            </button></div>
        </form>
        <Notice message={error} />
        {matches?.length === 0 && <p>No passage contains all these keywords.</p>}
        {!!matches?.length && <details className="pdf-matches"><summary>Matching passages ({matches.length})</summary>
            {matches.map(chunk => <div className="pdf-match" key={chunk.page + '-' + chunk.number}>
                <Button secondary onClick={() => openPage(chunk.page)}>Page {chunk.page} · Passage {chunk.number}</Button>
                <p style={{ overflowWrap: 'anywhere' }}>{chunk.text}</p>
            </div>)}
        </details>}
    </section>;
}

function SourcePage({ url, page, pageCount, changePage }) {
    const { data, loading, error } = useLoad(url);
    return <section className="pdf-page">
        <div className="pdf-pagination">
            <button type="button" aria-label="Previous page" title="Previous page" disabled={page <= 1} onClick={() => changePage(page - 1)}><ChevronLeft size={20} /></button>
            <strong>Page {page} of {pageCount}</strong>
            <button type="button" aria-label="Next page" title="Next page" disabled={page >= pageCount} onClick={() => changePage(page + 1)}><ChevronRight size={20} /></button>
        </div>
        <Notice message={error} />
        {loading ? <p>Reading page…</p> : !error && <p style={{ whiteSpace: 'pre-wrap', overflowWrap: 'anywhere' }}>
            {data.text || 'No selectable text on this page. It may be blank or scanned.'}
        </p>}
        {!loading && !error && data.chunks?.length > 0 && (
            <details>
                <summary>View passages ({data.chunks.length})</summary>
                {data.chunks.map(chunk => (
                    <section key={chunk.number}>
                        <strong>Page {chunk.page} · Passage {chunk.number}</strong>
                        <p style={{ overflowWrap: 'anywhere' }}>{chunk.text}</p>
                    </section>
                ))}
            </details>
        )}
    </section>;
}

function PaperGenerator({ examId, sources }) {
    const [chosen, setChosen] = useState([]);
    const [topic, setTopic] = useState('');
    const [count, setCount] = useState(5);
    const [difficulty, setDifficulty] = useState('medium');
    const [drafts, setDrafts] = useState(null);
    const [info, setInfo] = useState('');
    const [busy, setBusy] = useState('');
    const [error, setError] = useState('');
    const [message, setMessage] = useState('');

    const toggle = id => setChosen(old => old.includes(id) ? old.filter(x => x !== id) : [...old, id]);
    const patch = (i, change) => setDrafts(old => old.map((d, j) => j === i ? { ...d, ...change } : d));

    async function generate(event) {
        event.preventDefault();
        if (busy) return;
        setBusy('generate'); setError(''); setMessage(''); setDrafts(null); setInfo('');
        try {
            const { data } = await api.post(`/exams/${examId}/paper/generate`, {
                source_ids: chosen, topic: topic.trim(), count: Number(count), difficulty
            });
            setDrafts(data.questions.map(q => ({ ...q, keep: true, marks: 1 })));
            setInfo(`${data.questions.length} question(s) drafted from ${data.passages_used} retrieved passages.` +
                (data.dropped ? ` ${data.dropped} ungrounded draft(s) were discarded.` : ''));
        } catch (err) {
            setError(errorMessage(err));
        } finally {
            setBusy('');
        }
    }

    async function save() {
        const picked = drafts.filter(d => d.keep);
        if (!picked.length || busy) return;
        setBusy('save'); setError('');
        try {
            await api.post(`/exams/${examId}/questions/bulk`, {
                questions: picked.map(d => ({ prompt: d.prompt, options: d.options, correct_index: d.correct_index, marks: Number(d.marks) }))
            });
            setMessage(`${picked.length} question(s) added to this exam paper.`);
            setDrafts(null); setInfo('');
        } catch (err) {
            setError(errorMessage(err));
        } finally {
            setBusy('');
        }
    }

    return <Panel title="Generate question paper with AI" sub="Pick indexed PDFs and a topic. Questions are drafted from the most relevant passages and cited to a page; you review them before they are added.">
        {!sources.length ? <p>Upload a PDF and wait for it to be indexed to enable generation.</p> :
            <form className="form-grid" onSubmit={generate}>
                <fieldset className="span-2"><legend>PDFs to use</legend>
                    {sources.map(source => <label key={source.id} className="option">
                        <input type="checkbox" checked={chosen.includes(source.id)} onChange={() => toggle(source.id)} />
                        {source.filename} ({source.page_count} pages)
                    </label>)}
                </fieldset>
                <label className="span-2">Topic or chapter<input value={topic} required minLength={2} maxLength={300}
                    placeholder="e.g. photosynthesis light reactions" onChange={e => setTopic(e.target.value)} /></label>
                <label>Number of questions<input type="number" min="1" max="20" step="1" required value={count} onChange={e => setCount(e.target.value)} /></label>
                <label>Difficulty<select value={difficulty} onChange={e => setDifficulty(e.target.value)}>
                    {['easy', 'medium', 'hard'].map(x => <option key={x} value={x}>{x}</option>)}
                </select></label>
                <div className="span-2"><button className="btn primary" disabled={!!busy || !chosen.length}>
                    {busy === 'generate' ? 'Generating…' : 'Generate questions'}</button></div>
            </form>}
        <Notice message={error} /><Notice message={message} type="success" />
        {drafts && <>
            <Notice message={info} type="success" />
            {drafts.map((d, i) => <div className="question" key={i}>
                <label className="option"><input type="checkbox" checked={d.keep} onChange={e => patch(i, { keep: e.target.checked })} /> Include</label>
                <label>Question<textarea value={d.prompt} onChange={e => patch(i, { prompt: e.target.value })} /></label>
                {d.options.map((opt, k) => <label key={k} className="option">
                    <input type="radio" name={`gen-${i}`} checked={d.correct_index === k} onChange={() => patch(i, { correct_index: k })} />
                    <input value={opt} onChange={e => patch(i, { options: d.options.map((o, m) => m === k ? e.target.value : o) })} />
                </label>)}
                <label>Marks<input type="number" min="1" step="1" value={d.marks} onChange={e => patch(i, { marks: e.target.value })} /></label>
                <small>Source: page {d.page}, passage {d.passage_number} — “{d.quote}”</small>
            </div>)}
            <button className="btn primary" disabled={!!busy || !drafts.some(d => d.keep)} onClick={save}>
                {busy === 'save' ? 'Adding…' : 'Add selected to question paper'}</button>
        </>}
    </Panel>;
}

function ExamSources({ examId, editable }) {
    const url = `/exams/${examId}/sources`;
    const [revision, setRevision] = useState(0);
    const { data, error, loading } = useLoad(url, revision);
    const [sending, setSending] = useState(false);
    const [uploadError, setUploadError] = useState('');
    const [message, setMessage] = useState('');
    const [indexing, setIndexing] = useState(null);

    const [selected, setSelected] = useState(null);
    const [page, setPage] = useState(1);

    async function indexSource(id) {
        setUploadError('');
        setIndexing(id);
        try {
            await api.post(`${url}/${id}/index`);
            setMessage('PDF indexed. It is ready for question generation.');
        } catch (err) {
            setMessage('');
            setUploadError(errorMessage(err));
        } finally {
            setIndexing(null);
            setRevision(value => value + 1);
        }
    }

    async function upload(event) {
        event.preventDefault();
        const form = event.currentTarget;
        const file = form.elements.pdf.files[0];
        setMessage('');
        setUploadError('');
        if (!file || !file.name.toLowerCase().endsWith('.pdf') || !file.size) {
            setUploadError('Choose a non-empty PDF file.');
            return;
        }
        if (file.size > 20 * 1024 * 1024) {
            setUploadError('Choose a PDF of 20 MB or less.');
            return;
        }
        const body = new FormData();
        body.append('file', file);
        setSending(true);
        try {
            const response = await api.post(url, body);
            const created = response.status === 201;
            form.reset();
            setRevision(value => value + 1);
            if (response.data.status !== 'READY') {
                setMessage('PDF uploaded. Indexing for question generation…');
                await indexSource(response.data.id);
            } else {
                setMessage(created ? 'PDF uploaded and indexed.' : 'This PDF already exists and is indexed.');
            }
        } catch (err) {
            setUploadError(errorMessage(err));
        } finally {
            setSending(false);
        }
    }

    return <>
        {editable && <div className="steps">{[['Upload PDF', data.length > 0], ['Index for AI', data.some(x => x.status === 'READY')], ['Generate drafts', false], ['Review and add to paper', false]].map(([label, done], i, all) => <div key={label} className={`step ${done ? 'done' : all.findIndex(x => !x[1]) === i ? 'now' : ''}`}><i>{done ? '✓' : i + 1}</i>{label}</div>)}</div>}
        <Panel title="Upload a source PDF" sub="Maximum file size is 20 MB.">
            <form className="form-grid" onSubmit={upload}>
                <label className="span-2">PDF file
                    <input name="pdf" type="file" accept=".pdf,application/pdf" required disabled={sending}
                        onChange={() => { setUploadError(''); setMessage(''); }} />
                </label>
                <div><button className="btn primary" disabled={sending}>{sending ? 'Uploading…' : 'Upload PDF'}</button></div>
            </form>
            <Notice message={uploadError} /><Notice message={message} type="success" />
        </Panel>
        {editable && <PaperGenerator examId={examId} sources={data.filter(source => source.status === 'READY')} />}
        <Panel title="Uploaded sources">
            <Notice message={error} />
            <div className="alert info retention-note">For your privacy, every uploaded PDF is deleted automatically 30 days after you upload it (the file and its indexed text). Questions you already saved to a paper are kept.</div>
            {loading ? <p>Loading sources…</p> : !error && <Table headers={['File', 'Pages', 'Status', 'Deleted on', 'Actions']}
                rows={data.map(source => [source.filename, source.page_count,
                <Chip tone={source.status === 'READY' ? 'green' : source.status === 'FAILED' ? 'orange' : 'gray'}>{indexing === source.id ? 'INDEXING' : source.status}</Chip>,
                source.expires_at ? new Date(source.expires_at).toLocaleDateString(undefined, { day: 'numeric', month: 'short', year: 'numeric' }) : '—',
                <div className="inline-actions">
                    {editable && source.status !== 'READY' && <Button disabled={indexing !== null || source.status === 'PROCESSING'} onClick={() => indexSource(source.id)}>{source.status === 'FAILED' ? 'Retry indexing' : 'Index for AI'}</Button>}
                    <Button secondary onClick={() => { setSelected(source); setPage(1); }}>Preview text</Button>
                </div>])}
                empty="No PDFs uploaded for this exam yet." />}
        </Panel>
        {selected && <div className="pdf-workspace"><Panel title={selected.filename}>
            <PassageSearch key={selected.id} url={url + '/' + selected.id} openPage={setPage} />
            <SourcePage key={selected.id + '-' + page} url={url + '/' + selected.id + '/pages/' + page}
                page={page} pageCount={selected.page_count} changePage={setPage} />
        </Panel></div>}
    </>;
}

function Invitations({ user, refresh, update }) {
    const { data, loading, error } = useLoad('/invitations', refresh);
    const [busyId, setBusyId] = useState(null);
    const [notice, setNotice] = useState(null);
    const canRespond = user.role === 'examiner';

    async function respond(invitation, decision) {
        if (busyId !== null) return;
        setBusyId(invitation.id);
        setNotice(null);
        try {
            const { data: response } = await api.post(
                `/invitations/${invitation.id}/response`, { decision }
            );
            const accepted = response.status === 'ACCEPTED';
            setNotice({
                type: 'success',
                message: accepted
                    ? `You accepted ${invitation.exam}. It is now in Exams.`
                    : `You declined ${invitation.exam}.`,
            });
        } catch (err) {
            setNotice({ type: 'error', message: errorMessage(err) });
        } finally {
            setBusyId(null);
            update();
        }
    }

    const headers = ['Exam', ...(canRespond ? [] : ['Examiner']), 'Starts', 'Ends', 'Status'];
    if (canRespond) headers.push('Response');
    const rows = data.map(invitation => {
        const status = invitation.status;
        const tone = status === 'PENDING' ? 'orange' : status === 'ACCEPTED' ? 'green' : 'gray';
        const row = [
            <strong>{invitation.exam}</strong>,
            ...(canRespond ? [] : [invitation.examiner]),
            date(invitation.starts_at), date(invitation.ends_at), <Chip tone={tone}>{status}</Chip>,
        ];
        if (canRespond) {
            const disabled = busyId !== null || loading || Boolean(error);
            row.push(status === 'PENDING' ?
                <div className="inline-actions">
                    <Button disabled={disabled} onClick={() => respond(invitation, 'accept')}>Accept</Button>
                    <Button secondary disabled={disabled} onClick={() => respond(invitation, 'decline')}>Decline</Button>
                </div> : '—');
        }
        return row;
    });

    return <Panel title={canRespond ? 'Your invitations' : 'Examiner invitations'}
        sub="Times are shown in your local timezone."
        action={<Button secondary disabled={loading || busyId !== null} onClick={update}>Refresh</Button>}>
        {notice && <div role="status"><Notice {...notice} /></div>}
        <Notice message={error} />
        {loading ? <p className="muted">Loading invitations…</p> :
            !error && <Table headers={headers} rows={rows} empty="No invitations yet." />}
    </Panel>;
}

function ExamInviteForm({ exam, examiners, usersError, refresh, onClose }) {
    const availability = useLoad('/availability', refresh);
    const [examinerId, setExaminerId] = useState('');
    const [localStart, setLocalStart] = useState('');
    const [error, setError] = useState('');
    const [receipt, setReceipt] = useState(null);
    const [sending, setSending] = useState(false);
    const durationMs = exam.duration_minutes * 60_000;
    const windows = availability.data.filter(window =>
        String(window.examiner_id) === examinerId &&
        Date.parse(window.ends_at) - Math.max(Date.now(), Date.parse(window.starts_at)) >= durationMs
    ).sort((a, b) => Date.parse(a.starts_at) - Date.parse(b.starts_at));

    async function send(event) {
        event.preventDefault();
        if (sending || receipt) return;
        setError('');
        const start = new Date(localStart);
        if (!Number.isFinite(start.getTime()) || start.getTime() <= Date.now()) {
            setError('Choose a future start time.');
            return;
        }
        const end = start.getTime() + durationMs;
        if (!windows.some(window =>
            Date.parse(window.starts_at) <= start.getTime() && end <= Date.parse(window.ends_at)
        )) {
            setError('Choose a start time that fits the full exam inside one availability window.');
            return;
        }
        setSending(true);
        try {
            const response = await api.post(`/exams/${exam.id}/invitations`, {
                examiner_id: Number(examinerId),
                starts_at: start.toISOString(),
            });
            setReceipt(response.data);
        } catch (err) {
            setError(errorMessage(err));
        } finally {
            setSending(false);
        }
    }

    return <Panel title={`Invite examiner · ${exam.title}`}
        sub={`${exam.duration_minutes} minutes · Times shown in your local timezone`}
        action={<Button secondary disabled={sending} onClick={onClose}>Close</Button>}>
        {receipt ? <div role="status"><Notice type="success"
            message={`Invitation #${receipt.id} sent · ${receipt.status}. Proposed start: ${date(receipt.starts_at)}.`} /></div> :
            <form className="form-grid" onSubmit={send}>
                <label>Examiner
                    <select autoFocus required value={examinerId} disabled={sending} onChange={e => {
                        setExaminerId(e.target.value); setLocalStart(''); setError('');
                    }}>
                        <option value="">Select examiner</option>
                        {examiners.map(person => <option key={person.id} value={person.id}>{person.name}</option>)}
                    </select>
                </label>
                <label>Proposed start
                    <input required type="datetime-local" value={localStart} disabled={sending}
                        onChange={e => { setLocalStart(e.target.value); setError(''); }} />
                </label>
                <div className="span-2">
                    <Notice message={usersError || availability.error || error} />
                    {examinerId && !availability.error && (availability.loading ?
                        <p>Loading availability…</p> : windows.length ?
                            <ul>{windows.map(window => <li key={window.id}>
                                {date(window.starts_at)} – {date(window.ends_at)}
                            </li>)}</ul> :
                            <p>No availability window fits this exam. The examiner can add one under Availability.</p>)}
                    <button className="btn primary" type="submit"
                        disabled={sending || availability.loading || Boolean(availability.error || usersError) || !windows.length}>
                        {sending ? 'Sending…' : 'Send invitation'}
                    </button>
                </div>
            </form>}
    </Panel>;
}

function ExamSchedule({ slots }) {
    if (!slots?.length) return <span className="muted">Not scheduled</span>;
    return <div>{slots.map((slot, index) =>
        <div key={index}>{date(slot.starts_at)} → {date(slot.ends_at)}</div>
    )}</div>;
}

function EditExam({ exam, courses, users, close, onSaved }) {
    const fields = [
        { name: 'title', label: 'Exam title', default: exam.title, wide: true },
        {
            name: 'course_id', label: 'Course', type: 'select', default: exam.course_id,
            options: courses.map(course => ({ value: course.id, label: course.title }))
        },
        {
            name: 'examiner_id', label: 'Examiner', type: 'select', required: false, placeholder: 'Unassigned',
            default: exam.examiner_id ?? '', options: users.filter(user => user.role === 'examiner')
                .map(user => ({ value: user.id, label: user.name }))
        },
        { name: 'duration_minutes', label: 'Duration (minutes)', type: 'number', min: 1, default: exam.duration_minutes },
        { name: 'total_marks', label: 'Total marks', type: 'number', min: 1, default: exam.total_marks },
    ];
    async function save(form) {
        const changes = {};
        for (const field of fields) {
            const key = field.name;
            const value = key === 'title' ? form[key].trim() : form[key] === '' ? null : Number(form[key]);
            if (value !== exam[key]) changes[key] = value;
        }
        if (Object.keys(changes).length) await api.patch('/exams/' + exam.id, changes);
    }
    return <div className="modal-cover"><div className="modal" role="dialog" aria-label="Edit exam">
        <Panel title={'Edit exam · ' + exam.title} action={<Button secondary onClick={close}>Cancel</Button>}>
            <ActionForm fields={fields} submit="Save changes" onSave={save} onDone={onSaved} />
        </Panel>
    </div></div>;
}

function CopyLink({ token }) {
    const [done, setDone] = useState(false);
    const url = `${window.location.origin}/join/${token}`;
    async function copy() { try { await navigator.clipboard.writeText(url); setDone(true); setTimeout(() => setDone(false), 2000) } catch { window.prompt('Copy this student link', url) } }
    return <Button onClick={copy}>{done ? 'Copied' : 'Copy student link'}</Button>
}

function Exams({ user, refresh, update, navigateTo }) { const { data, error } = useLoad('/exams', refresh), { data: courses } = useLoad('/courses', refresh), { data: users, error: usersError } = useLoad(user.role === 'admin' ? '/users' : '/auth/me', refresh); const [editing, setEditing] = useState(null); const [inviteId, setInviteId] = useState(null); const inviteExam = data.find(x => x.id === inviteId && x.status === 'draft' && x.examiner_id == null); const [message, setMessage] = useState(''); async function regenerate(id) { if (!window.confirm('Create a new link? The old link will stop working.')) return; try { await api.post(`/exams/${id}/join-link/regenerate`); setMessage('New link created. The old link no longer works.'); update() } catch (e) { setMessage(errorMessage(e)) } } async function publish(x) { if (!(x.slots && x.slots.length)) { if (window.confirm('Book a slot for this exam first.\n\nAn exam can be published only after a date and time is booked for it. Open the Slots page now?')) navigateTo('Slots'); return } setStatus(x.id, 'published') } async function setStatus(id, status) { try { await api.patch(`/exams/${id}/status`, { status }); setMessage('Status updated'); update() } catch (e) { setMessage(errorMessage(e)) } } return <><Notice message={error} /><Notice message={message} type={/^(Status updated|New link created)/.test(message) ? 'success' : 'error'} />{user.role === 'admin' && <Panel title="Create examination" sub="Choose a course. You can save the draft with the examiner unassigned."><ActionForm fields={[{ name: 'title', label: 'Exam title', wide: true, placeholder: 'Midterm Assessment' }, { name: 'course_id', label: 'Course', type: 'select', options: courses.map(x => ({ value: x.id, label: `${x.code} — ${x.title}` })) }, { name: 'examiner_id', label: 'Examiner (optional)', type: 'select', required: false, placeholder: 'Unassigned', options: (Array.isArray(users) ? users : []).filter(x => x.role === 'examiner').map(x => ({ value: x.id, label: x.name })) }, { name: 'duration_minutes', label: 'Duration (minutes)', type: 'number', default: 60, min: 1 }, { name: 'total_marks', label: 'Total marks', type: 'number', default: 100, min: 1 }]} submit="Save draft" onSave={d => api.post('/exams', { ...d, examiner_id: d.examiner_id || null })} onDone={update} /></Panel>}<Panel title={user.role === 'student' ? 'Exams in your enrolled courses' : 'Examination list'} sub={`${data.length} exams found`}><Table headers={['Title', 'Course', 'Examiner', 'Duration', 'Start → end (local time)', 'Status', ...(user.role === 'admin' ? ['Actions'] : [])]} rows={data.map(x => [user.role === 'student' ? <strong>{x.title}</strong> : <div className="exam-cell"><strong>{x.title}</strong>{x.join_token && x.status === 'published' ? <div className="inline-actions"><CopyLink token={x.join_token} />{user.role === 'admin' && <Button secondary onClick={() => regenerate(x.id)}>New link</Button>}</div> : <small className="muted">{x.status === 'published' ? 'Student link: add a slot to get it' : x.status === 'closed' ? 'Registration closed' : 'Student link: publish with a slot'}</small>}</div>, x.course, x.examiner ?? 'Unassigned', `${x.duration_minutes} min`, <ExamSchedule slots={x.slots} />, <Chip tone={x.status === 'published' ? 'green' : x.status === 'draft' ? 'orange' : 'gray'}>{x.status}</Chip>, ...(user.role === 'admin' ? [<div className="inline-actions"><Button secondary onClick={() => { setEditing(x); setInviteId(null) }}>Edit</Button>{x.status === 'draft' && x.examiner_id == null && <Button onClick={() => setInviteId(x.id)}>Invite examiner</Button>}{x.examiner_id != null && x.status !== 'published' && <Button onClick={() => publish(x)}>Publish</Button>}{x.status === 'published' && <Button secondary onClick={() => setStatus(x.id, 'closed')}>Close</Button>}{x.status === 'closed' && <Button secondary onClick={() => setStatus(x.id, 'draft')}>Reopen draft</Button>}</div>] : [])])} /></Panel>{user.role === 'admin' && editing && <EditExam key={editing.id} exam={editing} courses={courses} users={users} close={() => setEditing(null)} onSaved={() => { setEditing(null); update() }} />}{user.role === 'admin' && inviteExam && <ExamInviteForm key={inviteId} exam={inviteExam} examiners={users.filter(x => x.role === 'examiner')} usersError={usersError} refresh={refresh} onClose={() => setInviteId(null)} />}</> }
function Availability({ refresh, update }) { const { data, error } = useLoad('/availability', refresh); return <><Notice message={error} /><Panel title="Set available hours" sub="Times are entered in your local timezone"><ActionForm fields={[{ name: 'starts_at', label: 'Available from', type: 'datetime-local' }, { name: 'ends_at', label: 'Available until', type: 'datetime-local' }]} onSave={d => api.post('/availability', { starts_at: new Date(d.starts_at).toISOString(), ends_at: new Date(d.ends_at).toISOString() })} onDone={update} /></Panel><Panel title="Availability windows"><Table headers={['Start', 'End']} rows={data.map(x => [date(x.starts_at), date(x.ends_at)])} /></Panel></> }
function Slots({ user, refresh, update }) { const { data, error } = useLoad('/slots', refresh), { data: exams } = useLoad('/exams', refresh); const [message, setMessage] = useState(''); async function book(id) { try { await api.post('/bookings', { slot_id: id }); setMessage('Slot booked successfully'); update() } catch (e) { setMessage(errorMessage(e)) } } return <><Notice message={error} /><Notice message={message} type={message === 'Slot booked successfully' ? 'success' : 'error'} />{user.role === 'admin' && <Panel title="Schedule an exam slot" sub="Create a date and capacity for an examination"><ActionForm fields={[{ name: 'exam_id', label: 'Examination', type: 'select', options: exams.filter(exam => exam.examiner_id != null).map(x => ({ value: x.id, label: x.title })) }, { name: 'starts_at', label: 'Starts at', type: 'datetime-local' }, { name: 'capacity', label: 'Student capacity', type: 'number', default: 30, min: 1 }]} onSave={d => api.post('/slots', { ...d, starts_at: new Date(d.starts_at).toISOString() })} onDone={update} /></Panel>}<Panel title={user.role === 'student' ? 'Book an examination slot' : 'Scheduled slots'} sub="All times displayed in your local timezone"><Table headers={['Exam', 'Start date', 'Capacity', 'Booked', 'Available', ...(user.role === 'student' ? ['Action'] : [])]} rows={data.map(s => [<strong>{s.exam}</strong>, date(s.starts_at), s.capacity, s.booked, <Chip tone={s.available ? 'green' : 'orange'}>{s.available} left</Chip>, ...(user.role === 'student' ? [<Button disabled={!s.available} onClick={() => book(s.id)}>Book slot</Button>] : [])])} /></Panel></> }
function Bookings({ user, refresh }) { const { data, error } = useLoad('/bookings', refresh); const [working, setWorking] = useState(null), [questions, setQuestions] = useState([]), [answers, setAnswers] = useState({}), [message, setMessage] = useState(''); const [done, setDone] = useState(new Set()), [sending, setSending] = useState(false); async function openAttempt(b) { setMessage(''); const start = b.starts_at ? new Date(b.starts_at).getTime() : 0; if (start && Date.now() < start) { setMessage(`This exam has not started yet. It opens at ${date(b.starts_at)}.`); return } try { document.documentElement.requestFullscreen?.().catch(() => { }) } catch (e) { } try { const { data } = await api.get(`/exams/${b.exam_id}/questions`); setQuestions(data); setWorking(b); setAnswers({}) } catch (e) { if (document.fullscreenElement) document.exitFullscreen().catch(() => { }); setMessage(errorMessage(e)) } } async function submit(finalAnswers, auto, tabSwitches) { if (sending) return; setSending(true); try { const { data } = await api.post(`/bookings/${working.id}/submit`, { answers: finalAnswers, tab_switches: tabSwitches || 0 }); setMessage(`Submitted successfully: ${data.score}/${data.max_score} marks`); setDone(old => new Set([...old, working.id])); setWorking(null) } catch (e) { setMessage(errorMessage(e)); setWorking(null) } finally { setSending(false) } } return <><Notice message={error} /><Notice message={message} type={message.startsWith('Submitted') ? 'success' : 'error'} /><Panel title={user.role === 'student' ? 'Your exam bookings' : 'Student bookings'} sub="Exam attempts are unlocked only during your scheduled time"><Table headers={['Exam', 'Student', 'Start time', ...(user.role === 'student' ? ['Action'] : [])]} rows={data.map(b => [<strong>{b.exam}</strong>, b.student, date(b.starts_at), ...(user.role === 'student' ? [<Button disabled={done.has(b.id)} onClick={() => openAttempt(b)}>{done.has(b.id) ? 'Completed' : 'Attempt exam'}</Button>] : [])])} /></Panel>{working && <div className="attempt-overlay"><ExamRunner proctor title={working.exam} questions={questions} answers={answers} setAnswers={setAnswers} deadline={working.ends_at ? new Date(working.ends_at).getTime() : null} onSubmit={submit} sending={sending} onExit={() => { if (window.confirm('Leave the exam? Your answers will not be saved.')) setWorking(null) }} note="You can change any answer until you submit. Once submitted, your score appears under Results and the attempt cannot be repeated." /></div>}</> }
function Questions({ refresh, update }) {
    const { data: exams, error } = useLoad('/exams', refresh);
    const [selected, setSelected] = useState(() => sessionStorage.getItem('examly_exam') || '');
    const exam = exams.find(item => String(item.id) === selected);
    return <>
        <Panel title="Question bank" sub="Select your assigned exam to manage its questions">
            <Notice message={error} />
            <label className="select-alone">Examination
                <select value={selected} onChange={event => setSelected(event.target.value)}>
                    <option value="">Select an examination</option>
                    {exams.map(item => <option key={item.id} value={item.id}>{item.title} ({item.status})</option>)}
                </select>
            </label>
        </Panel>
        {exam && <ExamQuestionList key={exam.id} exam={exam} refresh={refresh} update={update} />}
    </>;
}

function ExamQuestionList({ exam, refresh, update }) {
    const selected = exam.id;
    const { data: questions, loading, error } = useLoad(`/exams/${selected}/questions`, refresh);
    return <>
        {exam?.status === 'draft' && <Panel title="Add multiple-choice question"><ActionForm fields={[{ name: 'prompt', label: 'Question', wide: true, placeholder: 'Enter your question' }, { name: 'option_1', label: 'Option A' }, { name: 'option_2', label: 'Option B' }, { name: 'option_3', label: 'Option C' }, { name: 'option_4', label: 'Option D' }, { name: 'correct_index', label: 'Correct option', type: 'select', options: [0, 1, 2, 3].map(i => ({ value: String(i), label: `Option ${'ABCD'[i]}` })) }, { name: 'marks', label: 'Marks', type: 'number', min: 1, default: 5 }]} onSave={d => api.post(`/exams/${selected}/questions`, { prompt: d.prompt, options: [d.option_1, d.option_2, d.option_3, d.option_4], correct_index: Number(d.correct_index), marks: Number(d.marks) })} onDone={update} /></Panel>}
        <Panel title="Current questions">
            <Notice message={error} />
            {loading ? <p>Loading questions…</p> : !error && <Table
                headers={['Question', 'Options', 'Correct', 'Marks']}
                rows={questions.map(q => [q.prompt, Array.isArray(q.options) ? q.options.join(' / ') : '—',
                'Option ' + 'ABCDEF'[q.correct_index], q.marks])} />}
        </Panel>
    </>;
}
function Students({ refresh }) { const { data: exams, error } = useLoad('/exams', refresh); const [examId, setExamId] = useState(''), [tab, setTab] = useState('enrolled'), [roster, setRoster] = useState(null), [err, setErr] = useState(''); const list = Array.isArray(exams) ? exams : []; useEffect(() => { if (!examId && list.length) setExamId(String(list[0].id)) }, [list.length]); useEffect(() => { if (!examId) return; let live = true; setRoster(null); api.get(`/exams/${examId}/roster`).then(r => { if (live) { setRoster(r.data); setErr('') } }).catch(e => { if (live) setErr(errorMessage(e)) }); return () => { live = false } }, [examId, refresh]); const enrolled = roster?.enrolled || [], attended = roster?.attended || []; return <><Notice message={error || err} /><Panel title="Students" sub="Who joined this exam, and who actually attended it" action={<select value={examId} onChange={e => setExamId(e.target.value)} aria-label="Choose exam">{list.map(x => <option key={x.id} value={x.id}>{x.title}</option>)}</select>}><div className="seg-tabs" role="tablist"><button role="tab" aria-selected={tab === 'enrolled'} className={tab === 'enrolled' ? 'on' : ''} onClick={() => setTab('enrolled')}>Enrolled <span>{enrolled.length}</span></button><button role="tab" aria-selected={tab === 'attended'} className={tab === 'attended' ? 'on' : ''} onClick={() => setTab('attended')}>Attended <span>{attended.length}</span></button></div>{!list.length ? <p className="muted">No exams yet.</p> : tab === 'enrolled' ? <Table headers={['Roll no', 'Name', 'Email', 'Status', 'Booked slot']} empty="No students have joined yet" rows={enrolled.map(x => [x.roll_no || '—', <strong>{x.name}</strong>, x.email, <Chip tone={x.status === 'Attended' ? 'green' : x.status === 'Booked' ? 'blue' : 'gray'}>{x.status}</Chip>, x.slot ? date(x.slot) : '—'])} /> : <Table headers={['Roll no', 'Name', 'Marks obtained', 'Percentage', 'Tab switches', 'Submitted at']} empty="Nobody has attended yet" rows={attended.map(x => [x.roll_no || '—', <strong>{x.name}</strong>, <strong>{x.score} / {x.max_score}</strong>, <Chip tone={x.max_score && x.score / x.max_score >= .5 ? 'green' : 'orange'}>{x.max_score ? Math.round(x.score / x.max_score * 100) : 0}%</Chip>, <Chip tone={x.tab_switches ? 'orange' : 'green'}>{x.tab_switches || 0}</Chip>, date(x.submitted_at)])} />}</Panel></> }
function Results({ refresh }) { const { data, error } = useLoad('/results', refresh); return <><Notice message={error} /><Panel title="Examination results" sub="Scores are calculated automatically for multiple-choice exams"><Table headers={['Examination', 'Score', 'Maximum', 'Percentage', 'Submitted at']} rows={data.map(r => [<strong>{r.exam}</strong>, <strong>{r.score}</strong>, r.max_score, <Chip tone={r.max_score && r.score / r.max_score >= .5 ? 'green' : 'orange'}>{r.max_score ? Math.round(r.score / r.max_score * 100) : 0}%</Chip>, date(r.submitted_at)])} /></Panel></> }
export default App;

export { useLoad, Notice, Panel, Table, Chip, Button, date };