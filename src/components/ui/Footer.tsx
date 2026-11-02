import React from 'react';
import { Github } from 'lucide-react';
import { SITE } from '../../config/site';
import { RELEASE_DATA } from '../../data/productData';

export const Footer: React.FC = () => {
  const year = new Date().getFullYear();
  const cols = [
    {
      title: 'Product',
      links: [
        { label: 'Overview', href: '#product' },
        { label: 'Features', href: '#features' },
        { label: 'Pricing', href: '#pricing' },
        { label: 'Download', href: '#download' },
      ],
    },
    {
      title: 'Security',
      links: [
        { label: 'How it works', href: '#security' },
        { label: 'FAQ', href: '#faq' },
      ],
    },
  ];

  return (
    <footer className="border-t border-white/[0.06] bg-ink-950">
      <div className="container-x grid grid-cols-2 gap-10 py-12 md:grid-cols-[1.4fr_1fr_1fr_1fr] md:gap-12 md:py-14">
        <div className="col-span-2 md:col-span-1">
          <div className="flex items-center gap-2.5">
            <img src="/logo.png" alt="" className="h-8 w-8 object-contain" />
            <span className="font-semibold text-cream-50">Password Vault</span>
          </div>
          <p className="mt-4 max-w-xs text-sm leading-relaxed text-cream-300">
            The local-first password manager for Windows. Your vault stays on your PC, sealed with memory-hard encryption.
          </p>
        </div>

        {cols.map((c) => (
          <div key={c.title}>
            <h4 className="text-sm font-semibold text-cream-50">{c.title}</h4>
            <ul className="mt-4 space-y-3">
              {c.links.map((l) => (
                <li key={l.label}>
                  <a href={l.href} className="text-sm text-cream-300 transition-colors hover:text-cream-50">
                    {l.label}
                  </a>
                </li>
              ))}
            </ul>
          </div>
        ))}

        <div>
          <h4 className="text-sm font-semibold text-cream-50">Project</h4>
          <ul className="mt-4 space-y-3">
            {SITE.githubUrl && (
              <li>
                <a
                  href={SITE.githubUrl}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="inline-flex items-center gap-2 text-sm text-cream-300 transition-colors hover:text-cream-50"
                >
                  <Github className="h-4 w-4" /> Source code
                </a>
              </li>
            )}
            {SITE.contactEmail && (
              <li>
                <a href={`mailto:${SITE.contactEmail}`} className="text-sm text-cream-300 transition-colors hover:text-cream-50">
                  Contact
                </a>
              </li>
            )}
            <li className="text-sm text-cream-400">Version {RELEASE_DATA.version}</li>
          </ul>
        </div>
      </div>

      <div className="border-t border-white/[0.05]">
        <div className="container-x flex flex-col gap-2 py-6 text-xs text-cream-400 sm:flex-row sm:items-center sm:justify-between">
          <span>© {year} {SITE.owner}. All rights reserved.</span>
          <span>Windows is a trademark of Microsoft. Password Vault is not affiliated with Microsoft.</span>
        </div>
      </div>
    </footer>
  );
};
