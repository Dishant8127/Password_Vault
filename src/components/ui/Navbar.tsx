import React, { useEffect, useState } from 'react';
import { Menu, X, Download } from 'lucide-react';
import { RELEASE_DATA } from '../../data/productData';

const LINKS = [
  { label: 'Product', href: '#product' },
  { label: 'Features', href: '#features' },
  { label: 'Security', href: '#security' },
  { label: 'Pricing', href: '#pricing' },
  { label: 'FAQ', href: '#faq' },
];

export const Navbar: React.FC = () => {
  const [scrolled, setScrolled] = useState(false);
  const [open, setOpen] = useState(false);

  useEffect(() => {
    let ticking = false;
    const onScroll = () => {
      if (!ticking) {
        window.requestAnimationFrame(() => {
          setScrolled(window.scrollY > 10);
          ticking = false;
        });
        ticking = true;
      }
    };
    onScroll();
    window.addEventListener('scroll', onScroll, { passive: true });
    return () => window.removeEventListener('scroll', onScroll);
  }, []);

  return (
    <header
      className={`fixed inset-x-0 top-0 z-50 transition-colors duration-200 ${
        scrolled || open ? 'bg-[#0a0908]/95 border-b border-white/[0.08]' : 'bg-transparent'
      }`}
    >
      <div className="container-x flex h-16 items-center justify-between">
        <a href="#top" className="flex items-center gap-2.5" aria-label="Password Vault home">
          <img src="/logo.png" alt="" className="h-8 w-8 object-contain" />
          <span className="text-[15px] font-semibold tracking-tight text-cream-50">Password Vault</span>
        </a>

        <nav className="hidden items-center gap-8 lg:flex" aria-label="Primary">
          {LINKS.map((l) => (
            <a key={l.href} href={l.href} className="text-sm text-cream-300 transition-colors hover:text-cream-50">
              {l.label}
            </a>
          ))}
        </nav>

        <div className="hidden items-center gap-3 lg:flex">
          <span className="font-mono text-xs text-cream-400">v{RELEASE_DATA.version}</span>
          <a href="#download" className="btn-primary !py-2 !px-4">
            <Download className="h-4 w-4" />
            Download
          </a>
        </div>

        <button
          className="rounded-lg p-2 text-cream-200 lg:hidden"
          onClick={() => setOpen((v) => !v)}
          aria-label={open ? 'Close menu' : 'Open menu'}
          aria-expanded={open}
        >
          {open ? <X className="h-5 w-5" /> : <Menu className="h-5 w-5" />}
        </button>
      </div>

      {open && (
        <div className="border-t border-white/[0.06] bg-[#0a0908] lg:hidden">
          <div className="container-x flex max-h-[calc(100vh-4rem)] flex-col overflow-y-auto py-3">
            {LINKS.map((l) => (
              <a
                key={l.href}
                href={l.href}
                onClick={() => setOpen(false)}
                className="border-b border-white/[0.05] py-3 text-cream-200"
              >
                {l.label}
              </a>
            ))}
            <a href="#download" onClick={() => setOpen(false)} className="btn-primary mt-4">
              <Download className="h-4 w-4" />
              Download for Windows
            </a>
          </div>
        </div>
      )}
    </header>
  );
};
