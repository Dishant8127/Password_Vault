import React from 'react';
import { Check } from 'lucide-react';
import { SectionHeading } from '../components/ui/SectionHeading';
import { PLANS } from '../data/productData';

export const PricingSection: React.FC = () => (
  <section id="pricing" className="relative border-t border-white/[0.05] bg-ink-900/40 py-16 sm:py-24 lg:py-32">
    <div className="container-x">
      <SectionHeading
        eyebrow="Pricing"
        title="Free today. Room to grow tomorrow."
        lead="Password Vault is free and open source. Paid plans for sync and teams are on the roadmap — the core vault will stay free."
      />

      <div className="mx-auto mt-12 grid max-w-md gap-5 lg:max-w-none lg:grid-cols-3">
        {PLANS.map((p) => (
          <div
            key={p.name}
            className={`relative flex flex-col rounded-2xl p-7 ${
              p.highlight ? 'border border-copper-500/40 bg-gradient-to-b from-copper-500/[0.09] to-ink-800 shadow-copper' : 'surface'
            }`}
          >
            {p.highlight && (
              <span className="absolute -top-3 left-7 rounded-full bg-copper-500 px-3 py-0.5 text-xs font-semibold text-ink-950">
                Available now
              </span>
            )}
            <h3 className="text-lg font-semibold text-cream-50">{p.name}</h3>
            <p className="mt-1 text-sm text-cream-300">{p.blurb}</p>
            <p className="mt-6 flex items-baseline gap-2">
              <span className="font-display text-5xl text-cream-50">{p.price}</span>
              <span className="text-sm text-cream-400">{p.cadence}</span>
            </p>

            {p.status === 'available' ? (
              <a href="#download" className="btn-primary mt-6">{p.cta}</a>
            ) : (
              <button disabled className="btn-ghost mt-6 cursor-not-allowed opacity-60">{p.cta}</button>
            )}

            <ul className="mt-7 space-y-3 border-t border-white/[0.07] pt-6">
              {p.features.map((f) => (
                <li key={f} className="flex items-start gap-2.5 text-sm text-cream-200">
                  <Check className="mt-0.5 h-4 w-4 shrink-0 text-copper-400" />
                  {f}
                </li>
              ))}
            </ul>
          </div>
        ))}
      </div>
    </div>
  </section>
);
