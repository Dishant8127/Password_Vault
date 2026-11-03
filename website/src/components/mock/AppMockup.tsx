import React, { useState } from 'react';
import { AnimatePresence, motion } from 'framer-motion';
import {
  Lock, Search, Plus, Folder, Mail, CreditCard, StickyNote, Star, Copy, Eye, EyeOff,
  ShieldCheck, KeyRound, Minus, Square, X, CheckCircle, AlertTriangle,
} from 'lucide-react';

/* A drawn replica of the Password Vault interface, filled with obviously fake sample data. */

const TABS = ['Vault', 'Security', 'Unlock'] as const;
type Tab = (typeof TABS)[number];

const ENTRIES = [
  { name: 'Mail account', site: 'mail.example.com', user: 'sample.user@example.com', pass: 'Gr0ve-Lantern-42!', strength: 92, tint: '#e49d6b' },
  { name: 'Online bank', site: 'bank.example.com', user: 'sample-user-01', pass: 'Tide&Anchor#2291', strength: 88, tint: '#8cc4a0' },
  { name: 'Cloud storage', site: 'drive.example.com', user: 'sample.user@example.com', pass: 'Quartz-Meadow-77', strength: 74, tint: '#c9a0e0' },
  { name: 'Shopping', site: 'shop.example.com', user: 'sample.user', pass: 'blue-kettle-5', strength: 41, tint: '#e0c070' },
  { name: 'Streaming', site: 'watch.example.com', user: 'sample.user', pass: 'Harbor!Moss!Pine9', strength: 81, tint: '#7fb4e0' },
];

const Strength: React.FC<{ value: number }> = ({ value }) => {
  const color = value > 80 ? '#8cc4a0' : value > 60 ? '#e0c070' : '#e07a5f';
  return (
    <div className="flex items-center gap-2">
      <div className="h-1.5 w-28 overflow-hidden rounded-full bg-white/10">
        <div className="h-full rounded-full" style={{ width: `${value}%`, background: color }} />
      </div>
      <span className="text-[11px] text-cream-300">{value > 80 ? 'Strong' : value > 60 ? 'Good' : 'Weak'}</span>
    </div>
  );
};

const VaultTab: React.FC = () => {
  const [sel, setSel] = useState(0);
  const [show, setShow] = useState(false);
  const e = ENTRIES[sel];
  const nav = [
    { icon: Folder, label: 'All items', n: 24 },
    { icon: Mail, label: 'Logins', n: 16 },
    { icon: CreditCard, label: 'Cards', n: 3 },
    { icon: StickyNote, label: 'Notes', n: 5 },
    { icon: Star, label: 'Favorites', n: 4 },
  ];
  return (
    <div className="grid h-full grid-cols-1 sm:grid-cols-[150px_1fr] md:grid-cols-[170px_240px_1fr]">
      <aside className="hidden border-r border-white/[0.06] p-3 sm:block">
        <button className="mb-3 flex w-full items-center justify-center gap-1.5 rounded-lg bg-copper-500 py-2 text-xs font-semibold text-ink-950">
          <Plus className="h-3.5 w-3.5" /> New entry
        </button>
        {nav.map((n, i) => (
          <div
            key={n.label}
            className={`flex items-center justify-between rounded-md px-2.5 py-2 text-xs ${
              i === 0 ? 'bg-white/[0.07] text-cream-50' : 'text-cream-300'
            }`}
          >
            <span className="flex items-center gap-2">
              <n.icon className="h-3.5 w-3.5" /> {n.label}
            </span>
            <span className="text-cream-400">{n.n}</span>
          </div>
        ))}
      </aside>

      <div className="hidden border-r border-white/[0.06] md:block">
        <div className="flex items-center gap-2 border-b border-white/[0.06] px-3 py-2.5 text-xs text-cream-400">
          <Search className="h-3.5 w-3.5" /> Search vault
        </div>
        {ENTRIES.map((x, i) => (
          <button
            key={x.name}
            onClick={() => { setSel(i); setShow(false); }}
            className={`flex w-full items-center gap-3 px-3 py-2.5 text-left transition-colors ${
              i === sel ? 'bg-white/[0.07]' : 'hover:bg-white/[0.03]'
            }`}
          >
            <span
              className="flex h-8 w-8 items-center justify-center rounded-lg text-xs font-bold text-ink-950"
              style={{ background: x.tint }}
            >
              {x.name[0]}
            </span>
            <span className="min-w-0">
              <span className="block truncate text-xs font-medium text-cream-50">{x.name}</span>
              <span className="block truncate text-[11px] text-cream-400">{x.site}</span>
            </span>
          </button>
        ))}
      </div>

      <div className="p-4 sm:p-5">
        {/* on small screens, show entry switcher */}
        <div className="mb-4 flex gap-1.5 overflow-x-auto md:hidden">
          {ENTRIES.map((x, i) => (
            <button
              key={x.name}
              onClick={() => { setSel(i); setShow(false); }}
              className={`whitespace-nowrap rounded-full px-3 py-1 text-[11px] ${
                i === sel ? 'bg-copper-500 text-ink-950' : 'bg-white/[0.06] text-cream-300'
              }`}
            >
              {x.name}
            </button>
          ))}
        </div>
        <div className="flex items-center gap-3">
          <span className="flex h-11 w-11 items-center justify-center rounded-xl text-lg font-bold text-ink-950" style={{ background: e.tint }}>
            {e.name[0]}
          </span>
          <div>
            <p className="text-sm font-semibold text-cream-50">{e.name}</p>
            <p className="text-xs text-cream-400">{e.site}</p>
          </div>
        </div>

        <dl className="mt-5 space-y-3">
          <div className="rounded-lg border border-white/[0.07] bg-white/[0.02] px-3 py-2.5">
            <dt className="text-[11px] text-cream-400">Username</dt>
            <dd className="mt-0.5 flex items-center justify-between text-xs text-cream-100">
              {e.user} <Copy className="h-3.5 w-3.5 text-cream-400" />
            </dd>
          </div>
          <div className="rounded-lg border border-white/[0.07] bg-white/[0.02] px-3 py-2.5">
            <dt className="text-[11px] text-cream-400">Password</dt>
            <dd className="mt-0.5 flex items-center justify-between font-mono text-xs text-cream-100">
              <span>{show ? e.pass : '•'.repeat(14)}</span>
              <span className="flex items-center gap-2 text-cream-400">
                <button onClick={() => setShow((v) => !v)} aria-label={show ? 'Hide password' : 'Show password'}>
                  {show ? <EyeOff className="h-3.5 w-3.5" /> : <Eye className="h-3.5 w-3.5" />}
                </button>
                <Copy className="h-3.5 w-3.5" />
              </span>
            </dd>
            <div className="mt-2"><Strength value={e.strength} /></div>
          </div>
          <div className="flex items-center justify-between rounded-lg border border-white/[0.07] bg-white/[0.02] px-3 py-2.5">
            <div>
              <dt className="text-[11px] text-cream-400">Two-factor code</dt>
              <dd className="mt-0.5 font-mono text-sm tracking-widest text-copper-300">482 913</dd>
            </div>
            <span className="text-[11px] text-cream-400">refreshes in 18s</span>
          </div>
        </dl>
      </div>
    </div>
  );
};

const SecurityTab: React.FC = () => {
  const score = 86;
  const r = 52;
  const c = 2 * Math.PI * r;
  const cards = [
    { label: 'Breached', value: '0', ok: true },
    { label: 'Weak', value: '2', ok: false },
    { label: 'Reused', value: '1', ok: false },
    { label: 'Older than 1 year', value: '3', ok: false },
  ];
  return (
    <div className="p-5 sm:p-7">
      <div className="flex flex-col gap-6 sm:flex-row sm:items-center">
        <div className="relative mx-auto h-36 w-36 shrink-0">
          <svg viewBox="0 0 120 120" className="h-full w-full -rotate-90">
            <circle cx="60" cy="60" r={r} fill="none" stroke="rgba(255,255,255,0.08)" strokeWidth="9" />
            <circle
              cx="60" cy="60" r={r} fill="none" stroke="#e49d6b" strokeWidth="9" strokeLinecap="round"
              strokeDasharray={c} strokeDashoffset={c * (1 - score / 100)}
            />
          </svg>
          <div className="absolute inset-0 flex flex-col items-center justify-center">
            <span className="font-display text-4xl text-cream-50">{score}</span>
            <span className="text-[11px] text-cream-400">Health score</span>
          </div>
        </div>
        <div className="grid flex-1 grid-cols-2 gap-3">
          {cards.map((x) => (
            <div key={x.label} className="rounded-xl border border-white/[0.07] bg-white/[0.02] p-3.5">
              <div className="flex items-center justify-between text-[11px] text-cream-400">
                {x.label}
                {x.ok ? <CheckCircle className="h-3.5 w-3.5 text-sage-400" /> : <AlertTriangle className="h-3.5 w-3.5 text-copper-400" />}
              </div>
              <p className="mt-2 font-display text-3xl text-cream-50">{x.value}</p>
            </div>
          ))}
        </div>
      </div>
      <div className="mt-6 rounded-xl border border-white/[0.07] bg-white/[0.02]">
        <p className="border-b border-white/[0.06] px-4 py-2.5 text-xs font-medium text-cream-100">Suggested fixes</p>
        {['Shopping — password is short', 'Streaming — same password used twice', 'Cloud storage — not changed in 14 months'].map((t) => (
          <div key={t} className="flex items-center justify-between border-b border-white/[0.04] px-4 py-2.5 text-xs text-cream-300 last:border-0">
            {t} <span className="text-copper-300">Review</span>
          </div>
        ))}
      </div>
    </div>
  );
};

const UnlockTab: React.FC = () => (
  <div className="flex h-full min-h-[320px] flex-col items-center justify-center p-6 text-center">
    <img src="/logo.png" alt="" className="h-20 w-20 object-contain" />
    <p className="mt-4 font-display text-2xl text-cream-50">Welcome back</p>
    <p className="mt-1 text-xs text-cream-400">Enter your master password to unlock</p>
    <div className="mt-5 flex w-full max-w-xs items-center gap-2 rounded-lg border border-copper-500/40 bg-white/[0.03] px-3 py-2.5">
      <Lock className="h-4 w-4 text-cream-400" />
      <span className="flex-1 text-left font-mono text-sm tracking-widest text-cream-200">••••••••••••</span>
      <Eye className="h-4 w-4 text-cream-400" />
    </div>
    <button className="btn-primary mt-3 w-full max-w-xs !py-2.5">Unlock vault</button>
    <p className="mt-4 flex items-center gap-1.5 text-xs text-copper-300">
      <KeyRound className="h-3.5 w-3.5" /> Use Emergency Kit Secret Key
    </p>
  </div>
);

export const AppMockup: React.FC = () => {
  const [tab, setTab] = useState<Tab>('Vault');
  return (
    <div>
      <div className="mb-5 flex justify-center">
        <div className="inline-flex rounded-xl border border-white/[0.08] bg-white/[0.03] p-1" role="tablist">
          {TABS.map((t) => (
            <button
              key={t}
              role="tab"
              aria-selected={tab === t}
              onClick={() => setTab(t)}
              className={`rounded-lg px-4 py-1.5 text-sm font-medium transition-colors ${
                tab === t ? 'bg-copper-500 text-ink-950' : 'text-cream-300 hover:text-cream-50'
              }`}
            >
              {t}
            </button>
          ))}
        </div>
      </div>

      <div className="relative">
        <div
          className="pointer-events-none absolute -inset-8 -z-10 rounded-[40px]"
          style={{ background: 'radial-gradient(ellipse at center, rgba(207, 127, 76, 0.12) 0%, transparent 70%)' }}
        />
        <div className="surface overflow-hidden rounded-2xl shadow-lift">
          {/* window chrome */}
          <div className="flex items-center justify-between border-b border-white/[0.06] bg-black/20 px-4 py-2.5">
            <div className="flex items-center gap-2 text-xs text-cream-300">
              <ShieldCheck className="h-3.5 w-3.5 text-copper-400" /> Password Vault
            </div>
            <div className="flex items-center gap-3 text-cream-400">
              <Minus className="h-3.5 w-3.5" /> <Square className="h-3 w-3" /> <X className="h-3.5 w-3.5" />
            </div>
          </div>
          <div className="min-h-[360px]">
            <AnimatePresence mode="wait">
              <motion.div
                key={tab}
                initial={{ opacity: 0, y: 6 }}
                animate={{ opacity: 1, y: 0 }}
                exit={{ opacity: 0 }}
                transition={{ duration: 0.18 }}
                className="h-full"
              >
                {tab === 'Vault' && <VaultTab />}
                {tab === 'Security' && <SecurityTab />}
                {tab === 'Unlock' && <UnlockTab />}
              </motion.div>
            </AnimatePresence>
          </div>
        </div>
      </div>
      <p className="mt-4 text-center text-xs text-cream-400">Interface preview with sample data. Try clicking around.</p>
    </div>
  );
};
