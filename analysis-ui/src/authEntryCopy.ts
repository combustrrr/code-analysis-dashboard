export const AUTH_ENTRY_TITLE='Security findings tied to the exact revision.';
export const AUTH_ENTRY_DESCRIPTION='Sign in with GitHub to review private repositories and reports. Each finding includes its target, revision, and source.';
export const AUTH_ENTRY_PRIMARY_ACTION='Sign in with GitHub';
export const AUTH_ENTRY_SCOPE='Read-only analysis by default. Repository changes require a separate explicit action.';
export const AUTH_ENTRY_STORY_TITLE='Trace every finding to the code that produced it.';
export const AUTH_ENTRY_STORY_DESCRIPTION='Each report keeps the repository, revision, scanner, and coverage status together, so reviewers can verify the source without rebuilding the context.';
export const AUTH_ENTRY_TRACK=['Repository','Target','Revision','Evidence'] as const;
export const AUTH_ENTRY_PATHS=[
 {
  number:'01',
  eyebrow:'Deterministic evidence',
  title:'Repeatable scanners create the baseline.',
  description:'Applicable scanners run against the pinned revision. Each finding retains its rule, source, tool version, and attribution.',
 },
 {
  number:'02',
  eyebrow:'Governed advisory',
  title:'AI review adds context without changing the record.',
  description:'AI advice is schema-validated, subject to spending limits, and clearly separated from deterministic findings.',
 },
] as const;
export const AUTH_ENTRY_TRUST_TITLE='See what was checked and what was not.';
export const AUTH_ENTRY_TRUST_DESCRIPTION='Reports show skipped scanners, access limits, unavailable results, and other coverage gaps. A completed report is not a guarantee that the code is secure.';
