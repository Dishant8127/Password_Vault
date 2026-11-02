import React from 'react';
import { SectionHeading } from '../components/ui/SectionHeading';
import { AppMockup } from '../components/mock/AppMockup';
import { STATS } from '../data/productData';

export const ProductSection: React.FC = () => (
  <section id="product" className="relative overflow-x-clip py-16 sm:py-24 lg:py-32">
    <div className="container-x">
      <SectionHeading
        eyebrow="The app"
        title="Calm on the surface. Serious underneath."
        lead="A clean desktop app that makes strong security the easy path — every entry encrypted, every unlock rate-limited, every backup sealed."
      />

      <div className="mx-auto mt-14 max-w-4xl">
        <AppMockup />
      </div>

      <dl className="mt-20 grid grid-cols-2 gap-px overflow-hidden rounded-2xl border border-white/[0.08] bg-white/[0.06] lg:grid-cols-4">
        {STATS.map((s) => (
          <div key={s.label} className="bg-ink-900 px-6 py-8">
            <dt className="font-display text-4xl text-cream-50 sm:text-5xl">{s.value}</dt>
            <dd className="mt-2 text-sm leading-snug text-cream-300">{s.label}</dd>
          </div>
        ))}
      </dl>
    </div>
  </section>
);
