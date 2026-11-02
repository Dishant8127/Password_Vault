import React from 'react';

interface Props {
  eyebrow: string;
  title: React.ReactNode;
  lead?: string;
  align?: 'left' | 'center';
}

export const SectionHeading: React.FC<Props> = ({ eyebrow, title, lead, align = 'center' }) => (
  <div className={align === 'center' ? 'mx-auto max-w-2xl text-center' : 'max-w-xl'}>
    <p className="eyebrow">{eyebrow}</p>
    <h2 className="h-display mt-3 text-4xl sm:text-5xl">{title}</h2>
    {lead && <p className="mt-5 text-lg leading-relaxed text-cream-300">{lead}</p>}
  </div>
);
