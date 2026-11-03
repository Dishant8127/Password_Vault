import React from 'react';
import { Download, AlertTriangle, Github, HardDrive } from 'lucide-react';
import { RELEASE_DATA } from '../data/productData';
import { SITE } from '../config/site';

export const DownloadSection: React.FC = () => {
  const meta = [
    { k: 'Version', v: RELEASE_DATA.version },
    { k: 'Released', v: RELEASE_DATA.releaseDate },
    { k: 'Size', v: RELEASE_DATA.fileSizeFormatted },
    { k: 'Platform', v: `${RELEASE_DATA.targetOS}, ${RELEASE_DATA.architecture}` },
  ];

  return (
    <section id="download" className="relative overflow-x-clip pt-10 pb-16 sm:pt-12 sm:pb-20 lg:pt-16 lg:pb-24">
      <div
        className="pointer-events-none absolute left-1/2 top-1/2 h-[420px] w-[820px] -translate-x-1/2 -translate-y-1/2 rounded-full"
        style={{ background: 'radial-gradient(ellipse at center, rgba(207, 127, 76, 0.12) 0%, transparent 70%)' }}
      />
      <div className="container-x relative">
        <div className="mx-auto max-w-2xl text-center">
          <img src="/logo.png" alt="" className="mx-auto h-40 w-40 object-contain drop-shadow-2xl" />
          <h2 className="h-display mt-4 text-4xl sm:text-6xl">Put your vault where it belongs.</h2>
          <p className="mt-5 text-lg text-cream-300">On your computer. Free, with no account and no sign-up.</p>
        </div>

        <div className="mx-auto mt-12 max-w-xl">
          <div className="surface rounded-2xl p-7">
            <div className="flex items-center gap-4">
              <span className="flex h-12 w-12 items-center justify-center rounded-xl border border-copper-500/25 bg-copper-500/10">
                <HardDrive className="h-6 w-6 text-copper-300" />
              </span>
              <div>
                <h3 className="font-semibold text-cream-50">Password Vault for Windows</h3>
                <p className="text-sm text-cream-400">{RELEASE_DATA.installerName}</p>
              </div>
            </div>

            <a href={RELEASE_DATA.directDownloadUrl} download={RELEASE_DATA.installerName} className="btn-primary mt-6 w-full !py-4 text-base">
              <Download className="h-5 w-5" />
              Download v{RELEASE_DATA.version}
            </a>
            {SITE.githubUrl && (
              <a href={SITE.githubUrl} target="_blank" rel="noopener noreferrer" className="btn-ghost mt-3 w-full">
                <Github className="h-4 w-4" /> View on GitHub
              </a>
            )}

            <dl className="mt-6 grid grid-cols-2 gap-3">
              {meta.map((m) => (
                <div key={m.k} className="rounded-xl bg-white/[0.03] px-3.5 py-3">
                  <dt className="text-xs text-cream-400">{m.k}</dt>
                  <dd className="mt-0.5 text-sm font-medium text-cream-100">{m.v}</dd>
                </div>
              ))}
            </dl>

            <div className="mt-6 flex gap-3 rounded-xl border border-copper-500/20 bg-copper-500/[0.05] p-4 text-sm leading-relaxed text-cream-300">
              <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-copper-400" />
              <p>
                Windows SmartScreen may say “Unknown publisher” because the installer isn’t signed with a paid
                certificate. Choose <span className="text-cream-100">More info → Run anyway</span> to continue.
              </p>
            </div>
          </div>

        </div>
      </div>
    </section>
  );
};
