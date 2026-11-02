import React from 'react';
import { AlertTriangle, Minus, Check } from 'lucide-react';
import { SectionHeading } from '../components/ui/SectionHeading';
import { STEPS, LIMITATIONS, COMPARISON } from '../data/productData';

export const SecuritySection: React.FC = () => (
  <section id="security" className="relative overflow-x-clip py-16 sm:py-24 lg:py-32">
    <div className="container-x">
      <div className="grid gap-14 lg:grid-cols-[0.8fr_1.2fr]">
        <div className="lg:sticky lg:top-28 lg:self-start">
          <SectionHeading
            align="left"
            eyebrow="How it protects you"
            title="From master password to sealed vault."
            lead="A short, honest look at what happens each time you unlock — and what we don’t protect against."
          />
          <div className="surface mt-10 rounded-2xl border-copper-500/20 p-6">
            <div className="flex items-center gap-2 text-sm font-semibold text-copper-300">
              <AlertTriangle className="h-4 w-4" /> Honest limitations
            </div>
            <ul className="mt-4 space-y-3">
              {LIMITATIONS.map((l) => (
                <li key={l} className="flex gap-2.5 text-sm leading-relaxed text-cream-300">
                  <Minus className="mt-1 h-3.5 w-3.5 shrink-0 text-copper-500" />
                  {l}
                </li>
              ))}
            </ul>
          </div>
        </div>

        <ol className="relative space-y-4">
          <span className="pointer-events-none absolute bottom-6 left-[21px] top-6 w-px sm:left-[27px] bg-gradient-to-b from-copper-500/50 via-copper-500/20 to-transparent" />
          {STEPS.map((s, i) => (
            <li key={s.title} className="relative flex gap-3 sm:gap-5">
              <span className="relative z-10 flex h-11 w-11 shrink-0 items-center justify-center rounded-full border border-copper-500/30 bg-ink-900 font-display text-lg sm:h-14 sm:w-14 sm:text-xl text-copper-300">
                {i + 1}
              </span>
              <div className="surface flex-1 rounded-2xl p-5">
                <h3 className="text-base font-semibold text-cream-50">{s.title}</h3>
                <p className="mt-1.5 text-sm leading-relaxed text-cream-300">{s.description}</p>
              </div>
            </li>
          ))}
        </ol>
      </div>

      {/* Comparison */}
      <div className="mx-auto mt-16 sm:mt-24 max-w-4xl">
        <h3 className="h-display text-center text-3xl sm:text-4xl">Local-first, by design</h3>
        <div className="surface mt-8 overflow-x-auto rounded-2xl"><div className="min-w-[560px]">
          <div className="grid grid-cols-[1.1fr_1fr_1fr] border-b border-white/[0.07] bg-black/20 text-sm">
            <div className="p-4" />
            <div className="p-4 font-semibold text-copper-300">{COMPARISON.columns[0]}</div>
            <div className="p-4 font-medium text-cream-300">{COMPARISON.columns[1]}</div>
          </div>
          {COMPARISON.rows.map((r) => (
            <div key={r.label} className="grid grid-cols-[1.1fr_1fr_1fr] border-b border-white/[0.05] text-sm last:border-0">
              <div className="p-4 text-cream-300">{r.label}</div>
              <div className="flex items-start gap-2 bg-copper-500/[0.04] p-4 text-cream-50">
                <Check className="mt-0.5 h-4 w-4 shrink-0 text-copper-400" /> {r.a}
              </div>
              <div className="p-4 text-cream-400">{r.b}</div>
            </div>
          ))}
        </div></div>
      </div>
    </div>
  </section>
);
