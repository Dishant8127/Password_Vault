import React, { lazy, Suspense, useState } from 'react';
import { motion } from 'framer-motion';
import { Download, ArrowRight, Check } from 'lucide-react';
import { RELEASE_DATA, TECH_STRIP } from '../data/productData';

const VaultScene = lazy(() => import('../components/3d/VaultScene').then((m) => ({ default: m.VaultScene })));

export const HeroSection: React.FC = () => {
  const [open, setOpen] = useState(false);

  return (
    <section id="top" className="relative overflow-hidden pt-24 sm:pt-32">
      <div className="hairline-grid pointer-events-none absolute inset-0" />
      <div
        className="pointer-events-none absolute left-1/2 top-0 h-[520px] w-[900px] -translate-x-1/2 rounded-full"
        style={{ background: 'radial-gradient(ellipse at center, rgba(207, 127, 76, 0.12) 0%, transparent 70%)' }}
      />

      <div className="container-x relative grid items-center gap-10 lg:grid-cols-[1.05fr_0.95fr]">
        <motion.div
          initial={{ opacity: 0, y: 16 }}
          animate={{ opacity: 1, y: 0 }}
                                                                                                                              transition={{ duration: 0.5, ease: 'easeOut' }}
          style={{ willChange: 'opacity, transform' }}
        >
          <a
            href="#download"
            className="inline-flex max-w-full items-center gap-2 rounded-full border border-white/10 bg-white/[0.04] py-1 pl-1 pr-3 text-xs text-cream-200 transition-colors hover:bg-white/[0.07]"
          >
            <span className="rounded-full bg-copper-500 px-2 py-0.5 font-semibold text-ink-950">New</span>
            Version {RELEASE_DATA.version} is out — free &amp; open source
            <ArrowRight className="h-3 w-3" />
          </a>

          <h1 className="h-display mt-6 text-[2.6rem] leading-[1.04] sm:text-6xl lg:text-7xl">
            Passwords that never leave <span className="copper-text italic">your PC.</span>
          </h1>

          <p className="mt-6 max-w-xl text-lg leading-relaxed text-cream-300">
            Password Vault is a local-first password manager for Windows. Memory-hard encryption, a Secret Key bound to
            your Windows account, and no cloud to breach.
          </p>

          <div className="mt-8 flex flex-col gap-3 sm:flex-row sm:flex-wrap sm:items-center">
            <a href="#download" className="btn-primary !px-6 !py-3.5 text-base">
              <Download className="h-5 w-5" />
              Download for Windows
            </a>
            <a href="#product" className="btn-ghost !px-6 !py-3.5 text-base">
              See the app
            </a>
          </div>

          <ul className="mt-6 flex flex-wrap gap-x-6 gap-y-2 text-sm text-cream-300">
            {['No account needed', 'Works offline', `${RELEASE_DATA.fileSizeFormatted} installer`].map((t) => (
              <li key={t} className="flex items-center gap-2">
                <Check className="h-4 w-4 text-copper-400" /> {t}
              </li>
            ))}
          </ul>
        </motion.div>

        <motion.div
          className="relative mx-auto w-full max-w-[560px]"
          style={{ height: 'clamp(340px, 46vw, 520px)', willChange: 'opacity, transform' }}
          initial={{ opacity: 0, scale: 0.94 }}
          animate={{ opacity: 1, scale: 1 }}
          transition={{ duration: 0.7, delay: 0.1, ease: 'easeOut' }}
        >
          <div
            className="pointer-events-none absolute inset-6 rounded-full"
            style={{ background: 'radial-gradient(circle, rgba(207, 127, 76, 0.14) 0%, transparent 68%)' }}
          />
          <Suspense
            fallback={
              <div className="flex h-full w-full items-center justify-center">
                <img src="/logo.png" alt="" className="h-40 w-40 object-contain opacity-80" />
              </div>
            }
          >
            <VaultScene isOpen={open} onToggle={() => setOpen((v) => !v)} />
          </Suspense>

          <button
            onClick={() => setOpen((v) => !v)}
            className="absolute bottom-0 left-1/2 flex -translate-x-1/2 items-center gap-2 rounded-full border border-white/10 bg-ink-900/80 px-4 py-2 text-xs text-cream-200 backdrop-blur transition-colors hover:bg-ink-800"
          >
            <span className={`h-2 w-2 rounded-full ${open ? 'bg-sage-400' : 'bg-copper-400'}`} />
            {open ? 'Vault unlocked — click to close' : 'Vault locked — click to unlock'}
          </button>
        </motion.div>
      </div>

      <div className="container-x relative mt-12 sm:mt-16 pb-10">
        <div className="flex flex-wrap items-center justify-center gap-x-8 gap-y-3 border-y border-white/[0.06] py-5">
          {TECH_STRIP.map((t) => (
            <span key={t} className="text-sm text-cream-300">{t}</span>
          ))}
        </div>
      </div>
    </section>
  );
};
