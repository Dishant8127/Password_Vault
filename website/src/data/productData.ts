import { ReleaseInfo, Feature, Step, Plan, FAQItem } from '../types';

export const RELEASE_DATA: ReleaseInfo = {
  version: '2.0.3',
  releaseDate: 'November 2026',
  installerName: 'Password_Vault_Setup.exe',
  fileSizeFormatted: '60.8 MB',
  sha256: '7B85999E88D379E0D2EAA9B51B6481A6F921F5CDA681B4521182F4236A23F894',
  directDownloadUrl: 'https://github.com/Dishant8127/Password_Vault_Releases/releases/latest/download/Password_Vault_Setup.exe',
  targetOS: 'Windows 10 / 11',
  architecture: '64-bit (x64)',
};

export const STATS = [
  { value: '64 MiB', label: 'of RAM required for every password guess' },
  { value: '128-bit', label: 'optional Secret Key, never stored in the vault' },
  { value: '0', label: 'bytes of your vault stored in the cloud' },
  { value: 'AES-128', label: 'authenticated encryption on every entry' },
];

export const TECH_STRIP = [
  'Argon2id key derivation',
  'Fernet authenticated encryption',
  'Windows DPAPI binding',
  'TOTP two-factor',
  'Open source',
];

export const FEATURES: Feature[] = [
  {
    id: 'argon2id',
    icon: 'Cpu',
    tag: 'Encryption',
    title: 'Memory-hard Argon2id key derivation',
    description:
      'Your master password is stretched with Argon2id using 64 MiB of RAM per attempt. Anyone who steals your vault file has to spend that memory on every single guess, which makes large GPU and cloud cracking farms impractical.',
    specs: [
      '64 MiB memory, 3 passes, 4 lanes',
      'Older vaults are upgraded in one atomic step',
      'Tamper-checked key parameters',
    ],
  },
  {
    id: 'secretkey',
    icon: 'KeyRound',
    tag: 'Hardware binding',
    title: 'Secret Key sealed to your Windows account',
    description:
      'An extra 128-bit secret is mixed into your encryption key and is never written to the vault or its backups. Day to day it is sealed by Windows DPAPI; an Emergency Kit covers recovery.',
    specs: ['Bound to your Windows user', 'Printable Emergency Kit', 'Verified before it is saved'],
  },
  {
    id: 'decoy',
    icon: 'EyeOff',
    tag: 'Duress protection',
    title: 'Decoy vault',
    description:
      'Set a second password that opens a separate, believable vault. It cannot read, export or back up your real data.',
    specs: ['Fully isolated data', 'Silent audit entry', 'No access to real backups'],
  },
  {
    id: 'totp',
    icon: 'ShieldCheck',
    tag: 'Access control',
    title: 'Two-factor with recovery codes',
    description:
      'Standard authenticator-app codes (RFC 6238) that work only once, shared lockout timers, and single-use recovery codes.',
    specs: ['Replay protection', 'Escalating lockout', 'Hashed recovery codes'],
  },
  {
    id: 'hibp',
    icon: 'Search',
    tag: 'Breach monitoring',
    title: 'Private breach scanner',
    description:
      'Check passwords against known leaks without revealing them. Only a 5-character hash prefix leaves your PC; matching happens locally.',
    specs: ['k-anonymity model', 'Local matching', 'Opt-in only'],
  },
  {
    id: 'backup',
    icon: 'Cloud',
    tag: 'Resilience',
    title: 'Encrypted, cloud-aware backups',
    description:
      'Backups are encrypted before they touch disk. Detects synced folders such as OneDrive or Dropbox and can refuse to write there unless the Secret Key protects them.',
    specs: ['Authenticated encryption', 'Sync-folder detection', 'Rollback on failed restore'],
  },
];

export const STEPS: Step[] = [
  {
    title: 'You choose a strong master password',
    description:
      'The app checks length, variety and entropy, and rejects common phrases, keyboard walks and sequences. You can also add a 128-bit Secret Key for offline protection.',
  },
  {
    title: 'Argon2id turns it into a 256-bit key',
    description:
      'Deriving the key costs 64 MiB of memory and three passes. That cost is the same for an attacker, no matter how many GPUs they own.',
  },
  {
    title: 'Every entry is sealed on its own',
    description:
      'Credentials, names, categories and notes are each wrapped in an authenticated envelope and stored in a local database file. Nothing readable is left behind.',
  },
  {
    title: 'An optional second factor guards the door',
    description:
      'Authenticator-app codes work once and lock out after repeated failures, so a guessed or replayed code gets an attacker nowhere.',
  },
  {
    title: 'Your Windows account holds the Secret Key',
    description:
      'The Secret Key is sealed by Windows itself. Copying the database, backups and even guessing your password is not enough without being signed in as you.',
  },
  {
    title: 'The vault locks itself',
    description:
      'After five idle minutes the vault locks and clears keys from memory. Copied passwords are removed from the clipboard after 15 seconds.',
  },
];

export const LIMITATIONS = [
  'Without a Secret Key, a stolen vault file can be attacked offline. Argon2id slows this down a great deal, but a strong master password still matters.',
  'Two-factor here is an access gate. For true two-factor strength, enable the Secret Key as well.',
  'The app protects against other Windows accounts, not against malware running as your own user.',
];

export const COMPARISON = {
  columns: ['Password Vault', 'Typical cloud manager'],
  rows: [
    { label: 'Where your vault lives', a: 'Only on your PC', b: 'On the provider’s servers' },
    { label: 'Account or sign-up required', a: 'No', b: 'Yes' },
    { label: 'Works fully offline', a: 'Yes', b: 'Limited' },
    { label: 'Attack on a stolen vault', a: 'Memory-hard, 64 MiB per guess', b: 'Depends on provider settings' },
    { label: 'Hardware-bound secret', a: 'Windows DPAPI Secret Key', b: 'Rarely' },
    { label: 'Source code', a: 'Open', b: 'Usually closed' },
  ],
};

export const PLANS: Plan[] = [
  {
    name: 'Personal',
    price: '$0',
    cadence: 'free forever',
    blurb: 'Everything you need to keep your own passwords safe on one PC.',
    status: 'available',
    cta: 'Download for Windows',
    highlight: true,
    features: [
      'Unlimited entries',
      'Argon2id + Secret Key',
      'Two-factor and recovery codes',
      'Decoy vault',
      'Encrypted backups',
      'Private breach scanner',
    ],
  },
  {
    name: 'Pro',
    price: 'Soon',
    cadence: 'planned',
    blurb: 'For people who want more convenience across their devices.',
    status: 'soon',
    cta: 'Coming soon',
    features: ['Everything in Personal', 'Optional end-to-end encrypted sync', 'Priority support'],
  },
  {
    name: 'Teams',
    price: 'Soon',
    cadence: 'planned',
    blurb: 'Shared vaults and admin controls for small teams.',
    status: 'soon',
    cta: 'Coming soon',
    features: ['Everything in Pro', 'Shared vaults', 'Admin and audit tools'],
  },
];

export const FAQ_ITEMS: FAQItem[] = [
  {
    question: 'Is my vault stored in the cloud?',
    answer:
      'No. Passwords, usernames, notes and keys are stored only on your computer in an encrypted database. The app reaches the internet only for optional features you turn on, such as the breach check, where just a 5-character hash prefix is sent.',
  },
  {
    question: 'Why Argon2id instead of PBKDF2 or bcrypt?',
    answer:
      'Argon2id won the Password Hashing Competition and is memory-hard. PBKDF2 only costs CPU time, which cheap GPUs and ASICs speed up enormously. Argon2id forces 64 MiB of real memory per guess, so cracking at scale gets very expensive.',
  },
  {
    question: 'What is the Secret Key and should I turn it on?',
    answer:
      'It is a second, independent 128-bit secret mixed into your encryption key. It is never saved in the vault or in backups. On your PC it is sealed with Windows DPAPI. We recommend enabling it, and printing the Emergency Kit so you can recover if you reinstall Windows.',
  },
  {
    question: 'How does the decoy vault help under pressure?',
    answer:
      'You can set a separate decoy password. Entering it at the unlock screen opens an isolated, believable vault. It cannot view, export or change your real credentials or backups.',
  },
  {
    question: 'Why does Windows SmartScreen warn me?',
    answer:
      'The installer is distributed directly without a paid commercial code-signing certificate, so Windows may show “Unknown publisher” on new downloads. Choose “More info” and then “Run anyway” to continue.',
  },
  {
    question: 'What happens if I forget my master password?',
    answer:
      'Because nothing is stored in the cloud, nobody can reset it for you, including us. Keep your Emergency Kit and recovery codes somewhere safe and offline.',
  },
];
