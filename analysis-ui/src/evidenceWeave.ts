export const EVIDENCE_WEAVE_VIEWBOX='0 0 760 220';

export const EVIDENCE_WEAVE_SHAPES=[
 {className:'weave-path weave-path-a weave-path-primary',d:'M-40 35 C110 35 165 72 280 72 C385 72 402 112 510 112 L740 112'},
 {className:'weave-path weave-path-extension',d:'M740 112H790'},
 {className:'weave-path weave-path-b weave-path-secondary',d:'M-40 100 C125 100 170 135 292 135 C390 135 420 112 510 112'},
 {className:'weave-path weave-path-c weave-path-tertiary',d:'M-40 176 C120 176 186 152 310 152 C405 152 430 112 510 112'},
 {className:'weave-node weave-node-merge',cx:510,cy:112,r:8},
 {className:'weave-node weave-node-endpoint-halo',cx:740,cy:112,r:18},
 {className:'weave-node weave-node-endpoint',cx:740,cy:112,r:5},
 {className:'weave-mobile-connector',d:'M740 112V220'},
] as const;

export const EVIDENCE_WEAVE_LABEL='Pinned revision';
export const EVIDENCE_WEAVE_IDENTITY='repository / target / SHA';
