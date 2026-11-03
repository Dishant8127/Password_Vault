import React, { useState } from 'react';
import { AnimatePresence, motion } from 'framer-motion';
import { Plus } from 'lucide-react';
import { SectionHeading } from '../components/ui/SectionHeading';
import { FAQ_ITEMS } from '../data/productData';
import { SITE } from '../config/site';

export const FAQSection: React.FC = () => {
  const [open, setOpen] = useState<number | null>(0);

  return (
    <section id="faq" className="relative border-t border-white/[0.05] bg-ink-900/40 pt-16 pb-10 sm:pt-24 sm:pb-12 lg:pt-32 lg:pb-16">
      <div className="container-x">
        <SectionHeading eyebrow="FAQ" title="Questions, answered plainly." />

        <div className="mx-auto mt-12 max-w-3xl divide-y divide-white/[0.07] border-y border-white/[0.07]">
          {FAQ_ITEMS.map((item, i) => {
            const isOpen = open === i;
            return (
              <div key={item.question}>
                <button
                  onClick={() => setOpen(isOpen ? null : i)}
                  aria-expanded={isOpen}
                  className="flex w-full items-center justify-between gap-6 py-5 text-left"
                >
                  <span className="text-base font-medium text-cream-50">{item.question}</span>
                  <Plus className={`h-5 w-5 shrink-0 text-copper-400 transition-transform duration-300 ${isOpen ? 'rotate-45' : ''}`} />
                </button>
                <AnimatePresence initial={false}>
                  {isOpen && (
                    <motion.div
                      initial={{ height: 0, opacity: 0 }}
                      animate={{ height: 'auto', opacity: 1 }}
                      exit={{ height: 0, opacity: 0 }}
                      transition={{ duration: 0.25 }}
                      className="overflow-hidden"
                    >
                      <p className="pb-6 pr-10 text-[15px] leading-relaxed text-cream-300">{item.answer}</p>
                    </motion.div>
                  )}
                </AnimatePresence>
              </div>
            );
          })}
        </div>

        {SITE.contactEmail && (
          <p className="mt-8 text-center text-sm text-cream-300">
            Still stuck?{' '}
            <a className="text-copper-300 underline underline-offset-4" href={`mailto:${SITE.contactEmail}`}>
              Get in touch
            </a>
            .
          </p>
        )}
      </div>
    </section>
  );
};
