import React from 'react';
import { Cpu, KeyRound, EyeOff, ShieldCheck, Search, Cloud, Check } from 'lucide-react';
import { SectionHeading } from '../components/ui/SectionHeading';
import { FEATURES } from '../data/productData';
import { Feature } from '../types';

const ICONS = { Cpu, KeyRound, EyeOff, ShieldCheck, Search, Cloud };

const Card: React.FC<{ f: Feature; large?: boolean }> = ({ f, large }) => {
  const Icon = ICONS[f.icon];
  return (
    <article
      className={`surface group relative flex flex-col rounded-2xl p-6 sm:p-7 transition-colors hover:border-copper-500/30 ${
        large ? 'md:col-span-2' : ''
      }`}
    >
      <div className="flex items-center justify-between">
        <span className="flex h-11 w-11 items-center justify-center rounded-xl border border-copper-500/25 bg-copper-500/10">
          <Icon className="h-5 w-5 text-copper-300" />
        </span>
        <span className="font-mono text-xs text-cream-400">{f.tag}</span>
      </div>
      <h3 className={`mt-6 font-display text-cream-50 ${large ? 'text-3xl' : 'text-2xl'}`}>{f.title}</h3>
      <p className="mt-3 text-[15px] leading-relaxed text-cream-300">{f.description}</p>
      <ul className={`mt-6 space-y-2 border-t border-white/[0.06] pt-5 ${large ? 'sm:grid sm:grid-cols-3 sm:gap-4 sm:space-y-0' : ''}`}>
        {f.specs.map((s) => (
          <li key={s} className="flex items-start gap-2 text-sm text-cream-200">
            <Check className="mt-0.5 h-4 w-4 shrink-0 text-copper-400" />
            {s}
          </li>
        ))}
      </ul>
    </article>
  );
};

export const FeaturesSection: React.FC = () => (
  <section id="features" className="relative border-t border-white/[0.05] bg-ink-900/40 py-16 sm:py-24 lg:py-32">
    <div className="container-x">
      <SectionHeading
        eyebrow="Features"
        title="Everything a vault should do, nothing it shouldn’t."
        lead="Built around one idea: your secrets should be expensive to steal and impossible to leak from someone else’s server."
      />
      <div className="mt-12 grid gap-5 md:grid-cols-2 lg:grid-cols-3">
        {FEATURES.map((f, i) => (
          <Card key={f.id} f={f} large={i === 0} />
        ))}
      </div>
    </div>
  </section>
);
