import React from 'react';
import { Link } from 'react-router-dom';
import { Check } from 'lucide-react';

export function Brand() {
    return <Link to="/" className="lp-logo" aria-label="EXAMLY home">
        <span className="lp-logo-mark"><img src="/logo.png" alt="" /></span>EXAMLY
    </Link>;
}

export function SiteHeader({ active }) {
    return <header className="lp-header">
        <Brand />
        <nav className="lp-nav" aria-label="Main">
            <Link className="lp-link" to="/#how">How it works</Link>
            <Link className="lp-link" to="/#colleges">For colleges</Link>
            <Link className="lp-link" to="/#faq">FAQ</Link>
            <Link className={`lp-link ${active === 'guide' ? 'on' : ''}`} to="/guide">User guide</Link>
        </nav>
        <div className="lp-header-actions">
            <Link className="lp-link" to="/individual">Sign in</Link>
            <Link className="lp-btn lp-btn-w" to="/individual">Start free</Link>
        </div>
    </header>;
}

export function SiteFooter() {
    return <footer className="lp-footer">
        EXAMLY · Online examination portal · <Link to="/privacy">Privacy</Link> · <Link to="/terms">Terms</Link> · <Link to="/guide">User guide</Link>
    </footer>;
}

export function Tick({ children }) {
    return <span className="lp-tick"><Check size={16} />{children}</span>;
}