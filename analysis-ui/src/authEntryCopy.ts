export const AUTH_ENTRY_TITLE='Security evidence—bound to the exact revision.';
export const AUTH_ENTRY_DESCRIPTION='GitHub verifies access before the workbench reveals a private repository or report. Every finding keeps its target, revision, and provenance attached.';
export const AUTH_ENTRY_PRIMARY_ACTION='Sign in with GitHub';
export const AUTH_ENTRY_SCOPE='Read-only analysis by default · repository writes require a separate explicit action';
export const AUTH_ENTRY_STORY_TITLE='Every finding should lead back to one exact source.';
export const AUTH_ENTRY_STORY_DESCRIPTION='The workbench keeps repository access, target identity, scanner evidence, and incomplete coverage connected—so review starts with facts instead of reconstructed context.';
export const AUTH_ENTRY_TRACK=['Repository','Target','Revision','Evidence'] as const;
export const AUTH_ENTRY_PATHS=[
 {
  number:'01',
  eyebrow:'Deterministic evidence',
  title:'Repeatable scanners establish the baseline.',
  description:'Applicable scanners run against the pinned revision and retain their rule, source, version, and attribution boundaries.',
 },
 {
  number:'02',
  eyebrow:'Governed advisory',
  title:'AI review adds context without changing the facts.',
  description:'Advisory agents remain distinct, schema-validated, budget-bounded, and visibly separated from deterministic findings.',
 },
] as const;
export const AUTH_ENTRY_TRUST_TITLE='Designed to show what is known—and what remains incomplete.';
export const AUTH_ENTRY_TRUST_DESCRIPTION='Coverage gaps, skipped tools, authorization limits, and unavailable evidence stay visible. A polished report never silently becomes a claim of safety.';
