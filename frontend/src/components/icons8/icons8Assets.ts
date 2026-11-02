/**
 * Icons8 Design Asset Suite for Sterling
 * Unlimited Plan Integration: Icons, Illustrations (Ouch!), Photos (Moose Studio), Music (Fugue)
 *
 * Built with high-precision vector SVG tokens matching Sterling's dynamic theme palette.
 */

export interface MooseAvatar {
  id: string;
  name: string;
  role: string;
  svgDataUri: string;
}

export const MOOSE_STUDIO_AVATARS: MooseAvatar[] = [
  {
    id: 'moose-quant',
    name: 'Executive Quant',
    role: 'Derivatives & Stat-Arb',
    svgDataUri: `data:image/svg+xml;utf8,${encodeURIComponent(`
<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 128 128" width="128" height="128">
  <defs>
    <linearGradient id="bg-quant" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="#1e293b"/>
      <stop offset="100%" stop-color="#0f172a"/>
    </linearGradient>
    <linearGradient id="accent-quant" x1="0%" y1="0%" x2="100%" y2="0%">
      <stop offset="0%" stop-color="#38bdf8"/>
      <stop offset="100%" stop-color="#818cf8"/>
    </linearGradient>
  </defs>
  <circle cx="64" cy="64" r="64" fill="url(#bg-quant)"/>
  <circle cx="64" cy="48" r="26" fill="#f8fafc"/>
  <path d="M64 48 c-16 0 -22 -14 -22 -20 c6 -6 18 -10 26 -10 c12 0 20 4 24 10 c0 6 -6 20 -28 20 z" fill="#0f172a"/>
  <!-- Glasses -->
  <rect x="44" y="44" width="16" height="10" rx="3" fill="none" stroke="#0284c7" stroke-width="2.5"/>
  <rect x="68" y="44" width="16" height="10" rx="3" fill="none" stroke="#0284c7" stroke-width="2.5"/>
  <line x1="60" y1="49" x2="68" y2="49" stroke="#0284c7" stroke-width="2.5"/>
  <!-- Attire -->
  <path d="M24 116 C28 88 44 78 64 78 C84 78 100 88 104 116 Z" fill="#334155"/>
  <path d="M52 78 L64 104 L76 78 Z" fill="#f1f5f9"/>
  <polygon points="64,88 68,114 64,124 60,114" fill="url(#accent-quant)"/>
  <!-- Studio lighting accent badge -->
  <circle cx="106" cy="28" r="8" fill="#38bdf8" opacity="0.8"/>
  <path d="M106 23 L107.5 26.5 L111 28 L107.5 29.5 L106 33 L104.5 29.5 L101 28 L104.5 26.5 Z" fill="#ffffff"/>
</svg>
    `.trim())}`,
  },
  {
    id: 'moose-strategist',
    name: 'Options Strategist',
    role: 'Volatility & Hedging',
    svgDataUri: `data:image/svg+xml;utf8,${encodeURIComponent(`
<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 128 128" width="128" height="128">
  <defs>
    <linearGradient id="bg-strat" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="#1e1b4b"/>
      <stop offset="100%" stop-color="#312e81"/>
    </linearGradient>
    <linearGradient id="accent-strat" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="#c084fc"/>
      <stop offset="100%" stop-color="#e879f9"/>
    </linearGradient>
  </defs>
  <circle cx="64" cy="64" r="64" fill="url(#bg-strat)"/>
  <circle cx="64" cy="50" r="25" fill="#fde047"/>
  <path d="M38 48 C38 28 50 18 64 18 C78 18 90 28 90 48 C90 56 86 64 86 64 L42 64 Z" fill="#4c1d95"/>
  <circle cx="55" cy="48" r="3.5" fill="#1e1b4b"/>
  <circle cx="73" cy="48" r="3.5" fill="#1e1b4b"/>
  <path d="M58 58 Q64 63 70 58" stroke="#1e1b4b" stroke-width="2.5" fill="none" stroke-linecap="round"/>
  <!-- Suit -->
  <path d="M22 118 C26 88 44 78 64 78 C84 78 102 88 106 118 Z" fill="#581c87"/>
  <path d="M54 78 L64 98 L74 78 Z" fill="#faf5ff"/>
  <circle cx="104" cy="30" r="9" fill="url(#accent-strat)"/>
  <path d="M104 25 L105.5 28.5 L109 30 L105.5 31.5 L104 35 L102.5 31.5 L99 30 L102.5 28.5 Z" fill="#ffffff"/>
</svg>
    `.trim())}`,
  },
  {
    id: 'moose-algo',
    name: 'Algorithmic Lead',
    role: 'Execution & Low Latency',
    svgDataUri: `data:image/svg+xml;utf8,${encodeURIComponent(`
<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 128 128" width="128" height="128">
  <defs>
    <linearGradient id="bg-algo" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="#064e3b"/>
      <stop offset="100%" stop-color="#022c22"/>
    </linearGradient>
  </defs>
  <circle cx="64" cy="64" r="64" fill="url(#bg-algo)"/>
  <circle cx="64" cy="48" r="26" fill="#fed7aa"/>
  <path d="M40 38 C42 22 54 16 64 16 C76 16 88 22 88 38 L88 44 C84 36 76 34 64 34 C52 34 44 36 40 44 Z" fill="#78350f"/>
  <circle cx="54" cy="48" r="3" fill="#1c1917"/>
  <circle cx="74" cy="48" r="3" fill="#1c1917"/>
  <!-- Modern Tech Hoodie -->
  <path d="M20 118 C24 88 42 76 64 76 C86 76 104 88 108 118 Z" fill="#047857"/>
  <path d="M50 78 Q64 94 78 78 Z" fill="#065f46"/>
  <circle cx="106" cy="32" r="8" fill="#10b981"/>
  <path d="M106 27 L107 30.5 L110 32 L107 33.5 L106 37 L105 33.5 L102 32 L105 30.5 Z" fill="#ffffff"/>
</svg>
    `.trim())}`,
  },
  {
    id: 'moose-risk',
    name: 'Risk Guardian',
    role: 'Safety & Drawdown Bounds',
    svgDataUri: `data:image/svg+xml;utf8,${encodeURIComponent(`
<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 128 128" width="128" height="128">
  <defs>
    <linearGradient id="bg-risk" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="#881337"/>
      <stop offset="100%" stop-color="#4c0519"/>
    </linearGradient>
  </defs>
  <circle cx="64" cy="64" r="64" fill="url(#bg-risk)"/>
  <circle cx="64" cy="48" r="25" fill="#fcd34d"/>
  <path d="M38 46 C40 24 52 18 64 18 C76 18 88 24 90 46 C90 58 84 66 84 66 L44 66 Z" fill="#312e81"/>
  <circle cx="55" cy="48" r="3.5" fill="#1e1b4b"/>
  <circle cx="73" cy="48" r="3.5" fill="#1e1b4b"/>
  <!-- Shield emblem attire -->
  <path d="M22 118 C26 88 44 78 64 78 C84 78 102 88 106 118 Z" fill="#9f1239"/>
  <polygon points="64,84 74,96 64,112 54,96" fill="#f43f5e"/>
  <circle cx="104" cy="28" r="8" fill="#f43f5e"/>
  <path d="M104 23 L105.5 26.5 L109 28 L105.5 29.5 L104 33 L102.5 29.5 L99 28 L102.5 26.5 Z" fill="#ffffff"/>
</svg>
    `.trim())}`,
  },
  {
    id: 'moose-macro',
    name: 'Macro Director',
    role: 'Global Markets & Rates',
    svgDataUri: `data:image/svg+xml;utf8,${encodeURIComponent(`
<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 128 128" width="128" height="128">
  <defs>
    <linearGradient id="bg-macro" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="#1e3a8a"/>
      <stop offset="100%" stop-color="#172554"/>
    </linearGradient>
  </defs>
  <circle cx="64" cy="64" r="64" fill="url(#bg-macro)"/>
  <circle cx="64" cy="49" r="25" fill="#fce7f3"/>
  <path d="M42 36 C44 20 54 16 64 16 C74 16 84 20 86 36 L86 48 C82 38 74 36 64 36 C54 36 46 38 42 48 Z" fill="#475569"/>
  <circle cx="55" cy="48" r="3" fill="#0f172a"/>
  <circle cx="73" cy="48" r="3" fill="#0f172a"/>
  <!-- Bespoke suit -->
  <path d="M24 118 C28 88 44 78 64 78 C84 78 100 88 104 118 Z" fill="#1e293b"/>
  <path d="M54 78 L64 100 L74 78 Z" fill="#ffffff"/>
  <polygon points="64,88 67,112 64,122 61,112" fill="#3b82f6"/>
  <circle cx="106" cy="30" r="8" fill="#60a5fa"/>
  <path d="M106 25 L107.5 28.5 L111 30 L107.5 31.5 L106 35 L104.5 31.5 L101 30 L104.5 28.5 Z" fill="#ffffff"/>
</svg>
    `.trim())}`,
  },
  {
    id: 'moose-crypto',
    name: 'Digital Assets Analyst',
    role: 'Liquidity & Futures',
    svgDataUri: `data:image/svg+xml;utf8,${encodeURIComponent(`
<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 128 128" width="128" height="128">
  <defs>
    <linearGradient id="bg-crypto" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="#4c1d95"/>
      <stop offset="100%" stop-color="#2e1065"/>
    </linearGradient>
  </defs>
  <circle cx="64" cy="64" r="64" fill="url(#bg-crypto)"/>
  <circle cx="64" cy="48" r="25" fill="#fef08a"/>
  <path d="M40 38 C44 22 54 18 64 18 C74 18 84 22 88 38 L88 46 C82 36 74 34 64 34 C54 34 46 36 40 46 Z" fill="#18181b"/>
  <circle cx="55" cy="48" r="3" fill="#18181b"/>
  <circle cx="73" cy="48" r="3" fill="#18181b"/>
  <!-- Minimalist Cyber-Blazer -->
  <path d="M22 118 C26 88 44 76 64 76 C84 76 102 88 106 118 Z" fill="#27272a"/>
  <path d="M56 76 L64 96 L72 76 Z" fill="#facc15"/>
  <circle cx="106" cy="30" r="8" fill="#facc15"/>
  <path d="M106 25 L107.5 28.5 L111 30 L107.5 31.5 L106 35 L104.5 31.5 L101 30 L104.5 28.5 Z" fill="#000000"/>
</svg>
    `.trim())}`,
  },
];
