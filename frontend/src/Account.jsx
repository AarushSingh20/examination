import React, { useState } from 'react';
import { api, errorMessage } from './api';
import { Panel, Notice } from './App.jsx';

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

    return <>
        <Panel title="Your account" sub="The details you sign in with">
            <dl className="account-list">
                <div><dt>Name</dt><dd>{user.name}</dd></div>
                <div><dt>Email</dt><dd>{user.email}</dd></div>
                <div><dt>Role</dt><dd style={{ textTransform: 'capitalize' }}>{user.role}</dd></div>
                {user.role !== 'individual' && user.organization && <div><dt>College</dt><dd>{user.organization.name} · {user.organization.code}</dd></div>}
            </dl>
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
    </>;
}