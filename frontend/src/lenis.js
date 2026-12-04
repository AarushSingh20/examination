import { useEffect } from 'react';
import { useLocation } from 'react-router-dom';
import Lenis from 'lenis';

/**
 * Smooth scrolling for the public pages (landing, guide) with Lenis.
 * Also makes in-page "#section" links glide, and honours /#section when arriving from another page.
 * It is switched off for people who ask their device to reduce motion.
 */
export function useSmoothScroll() {
    const { hash, pathname } = useLocation();
    useEffect(() => {
        if (window.matchMedia('(prefers-reduced-motion: reduce)').matches) return;
        const lenis = new Lenis({ duration: 1.1, smoothWheel: true });
        window.__lenis = lenis;
        let frame = requestAnimationFrame(function raf(time) { lenis.raf(time); frame = requestAnimationFrame(raf); });
        const onClick = event => {
            const link = event.target.closest && event.target.closest('a[href^="#"]');
            if (!link || link.getAttribute('href') === '#') return;
            const target = document.querySelector(link.getAttribute('href'));
            if (target) { event.preventDefault(); lenis.scrollTo(target, { offset: -16 }); }
        };
        document.addEventListener('click', onClick);
        if (hash) {
            const target = document.querySelector(hash);
            if (target) setTimeout(() => lenis.scrollTo(target, { offset: -16, immediate: false }), 60);
        }
        return () => { cancelAnimationFrame(frame); document.removeEventListener('click', onClick); lenis.destroy(); window.__lenis = null; };
    }, [hash, pathname]);
}