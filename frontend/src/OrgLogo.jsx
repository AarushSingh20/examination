import React, { useEffect, useState } from 'react';
import { api } from './api';

/** Loads the college logo (needs the sign-in token, so it is fetched as a blob). */
export function useOrgLogo(org) {
    const [url, setUrl] = useState('');
    const has = !!org?.has_logo, version = org?.logo_version || 0;
    useEffect(() => {
        if (!has) { setUrl(''); return undefined; }
        let live = true, made = '';
        api.get('/org/logo', { params: { v: version }, responseType: 'blob' })
            .then(({ data }) => { if (live) { made = URL.createObjectURL(data); setUrl(made); } })
            .catch(() => { if (live) setUrl(''); });
        return () => { live = false; if (made) URL.revokeObjectURL(made); };
    }, [has, version]);
    return url;
}

/** The college logo, or the first letter of its name when none was uploaded. */
export default function OrgLogo({ org, size = 44 }) {
    const url = useOrgLogo(org);
    const letter = (org?.name || '?').trim().charAt(0).toUpperCase();
    return <span className="org-logo" style={{ width: size, height: size, fontSize: Math.round(size * 0.46) }}>
        {url ? <img src={url} alt={`${org.name} logo`} /> : <b aria-hidden="true">{letter}</b>}
    </span>;
}