export interface ReleaseInfo {
  version: string;
  releaseDate: string;
  installerName: string;
  fileSizeFormatted: string;
  sha256: string;
  directDownloadUrl: string;
  targetOS: string;
  architecture: string;
}

export interface Feature {
  id: string;
  icon: 'Cpu' | 'KeyRound' | 'EyeOff' | 'ShieldCheck' | 'Search' | 'Cloud';
  tag: string;
  title: string;
  description: string;
  specs: string[];
}

export interface Step {
  title: string;
  description: string;
}

export interface Plan {
  name: string;
  price: string;
  cadence: string;
  blurb: string;
  status: 'available' | 'soon';
  cta: string;
  features: string[];
  highlight?: boolean;
}

export interface FAQItem {
  question: string;
  answer: string;
}
