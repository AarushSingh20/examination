import React, { useState } from 'react';
import { api, errorMessage } from './api';
import { Panel, Notice } from './App.jsx';
import OrgLogo from './OrgLogo.jsx';

/** Account page shown in every dashboard: who you are, and change password. */
export default function Account({ user }) {
    const [form, setForm] = useState({ current_password: '', new_password: '', confirm: '' });
    const [msg, setMsg] = useState({ text: '', type: 'error' });
    const [busy, setBusy] = useState(false);
    const [hasPassword, setHasPassword] = useState(user.has_password !== false);
    const set = e => setForm({ ...form, [e.target.name]: e.target.value });

    async function submit(e) {
        e.preventDefault();
        if (form.new_password !== form.confirm) return setMsg({ text: 'The new passwords do not match', type: 'error' });
        setBusy(true);
        try {
            const { data } = await api.post('/auth/change-password', hasPassword ? { current_password: form.current_password, new_password: form.new_password } : { new_password: form.new_password });
            sessionStorage.setItem('examination_token', data.access_token);   // other devices are signed out
            setForm({ current_password: '', new_password: '', confirm: '' });
            setMsg({ text: hasPassword ? 'Password updated. Any other device you were signed in on has been signed out.' : 'Password set. You can now sign in with your email and this password as well as with Google.', type: 'success' });
            setHasPassword(true);
        } catch (err) { setMsg({ text: errorMessage(err), type: 'error' }); }
        finally { setBusy(false); }
    }

    const [del, setDel] = useState({ busy: false, text: '', type: 'error' });
    const [delPassword, setDelPassword] = useState('');
    async function askDelete() {
        if (hasPassword && !delPassword) return setDel({ busy: false, text: 'Enter your password to continue', type: 'error' });
        if (!window.confirm('We will email you a link. Opening it permanently deletes your account and its data. Continue?')) return;
        setDel({ busy: true, text: '', type: 'error' });
        try { const { data } = await api.post('/auth/delete-account/request', hasPassword ? { password: delPassword } : {}); setDelPassword(''); setDel({ busy: false, text: data.message, type: 'success' }); }
        catch (err) { setDel({ busy: false, text: errorMessage(err), type: 'error' }); }
    }

    const [logo, setLogo] = useState({ busy: false, text: '', type: 'error' });
    async function sendLogo(e) {
        const file = e.target.files?.[0];
        e.target.value = '';
        if (!file) return;
        if (file.size > 2 * 1024 * 1024) return setLogo({ busy: false, text: 'The logo must be 2 MB or smaller', type: 'error' });
        const body = new FormData();
        body.append('logo', file);
        setLogo({ busy: true, text: '', type: 'error' });
        try { await api.put('/org/logo', body); window.dispatchEvent(new Event('examly-refresh-user')); setLogo({ busy: false, text: 'Logo saved. Your admins, examiners and students will see it in their sidebar.', type: 'success' }); }
        catch (err) { setLogo({ busy: false, text: errorMessage(err), type: 'error' }); }
    }
    async function dropLogo() {
        if (!window.confirm('Remove the college logo?')) return;
        setLogo({ busy: true, text: '', type: 'error' });
        try { await api.delete('/org/logo'); window.dispatchEvent(new Event('examly-refresh-user')); setLogo({ busy: false, text: 'Logo removed.', type: 'success' }); }
        catch (err) { setLogo({ busy: false, text: errorMessage(err), type: 'error' }); }
    }

    return <>
        {user.role === 'admin' && user.organization && <Panel title="College logo" sub="Shown in the sidebar for your admins, examiners and students">
            <Notice message={logo.text} type={logo.type} />
            <div className="logo-editor">
                <OrgLogo org={user.organization} size={84} />
                <div>
                    <p className="muted">PNG, JPG or WEBP, up to 2 MB. A square image on a plain or transparent background looks best. We shrink it to 256 px.</p>
                    <div className="inline-actions">
                        <label className={`btn primary ${logo.busy ? 'disabled' : ''}`}>{logo.busy ? 'Working…' : user.organization.has_logo ? 'Replace logo' : 'Upload logo'}
                            <input type="file" accept="image/png,image/jpeg,image/webp" hidden disabled={logo.busy} onChange={sendLogo} />
                        </label>
                        {user.organization.has_logo && <button type="button" className="btn secondary" disabled={logo.busy} onClick={dropLogo}>Remove</button>}
                    </div>
                </div>
            </div>
        </Panel>}
        <Panel title="Your account" sub="The details you sign in with">
            <dl className="account-list">
                <div><dt>Name</dt><dd>{user.name}</dd></div>
                <div><dt>Email</dt><dd>{user.email}</dd></div>
                <div><dt>Role</dt><dd style={{ textTransform: 'capitalize' }}>{user.role}</dd></div>
                {user.role !== 'individual' && user.organization && <div><dt>College</dt><dd>{user.organization.name} · {user.organization.code}</dd></div>}
            </dl>
            <p className="muted"><a href="/guide" target="_blank" rel="noreferrer">User guide</a> · <a href="/privacy" target="_blank" rel="noreferrer">Privacy policy</a> · <a href="/terms" target="_blank" rel="noreferrer">Terms of use</a></p>
        </Panel>
        <Panel title={hasPassword ? 'Change password' : 'Set a password'} sub={hasPassword ? 'Use at least 8 characters. Changing it signs you out everywhere else.' : 'You signed in with Google, so you have no password yet. Set one if you also want to sign in with your email.'}>
            <Notice message={msg.text} type={msg.type} />
            <form className="account-form" onSubmit={submit} autoComplete="off">
                {hasPassword && <label><span>Current password</span><input type="password" name="current_password" autoComplete="new-password" value={form.current_password} onChange={set} required /></label>}
                <label><span>New password</span><input type="password" name="new_password" autoComplete="new-password" value={form.new_password} onChange={set} required minLength={8} maxLength={128} /></label>
                <label><span>Confirm new password</span><input type="password" name="confirm" autoComplete="new-password" value={form.confirm} onChange={set} required minLength={8} /></label>
                <button className="btn primary" disabled={busy}>{busy ? 'Saving…' : hasPassword ? 'Update password' : 'Set password'}</button>
            </form>
        </Panel>
        {user.role !== 'admin' && <Panel title="Delete account" sub="Permanently erase your account and everything in it.">
            <Notice message={del.text} type={del.type} />
            <p className="muted">{user.role === 'individual' ? 'This removes your uploaded PDFs, indexed text, question papers, attempts and results.' : user.role === 'student' ? 'This removes your login, course enrolments, exam bookings and results. Your college keeps its own courses and exams.' : 'This removes your login, availability, invitations and any PDFs you uploaded. Exams assigned to you become unassigned.'} It cannot be undone. For safety we first email a confirmation link to {user.email}.</p>
            {hasPassword && <label className="account-form"><span>Your password</span><input type="password" autoComplete="new-password" value={delPassword} onChange={e => setDelPassword(e.target.value)} /></label>}
            <button type="button" className="btn danger" disabled={del.busy} onClick={askDelete}>{del.busy ? 'Sending…' : 'Email me a deletion link'}</button>
        </Panel>}
    </>;
}