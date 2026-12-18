import {describe,expect,it} from 'vitest';
import {displayedTargetHead,freshnessComparisonHead,revisionFreshness} from './RevisionRibbon';

describe('revision freshness',()=>{
  it('compares the report only with the selected target head',()=>{
    expect(revisionFreshness('ABC123','abc123')).toBe('current');
    expect(revisionFreshness('abc123','def456')).toBe('behind');
  });

  it('does not invent a newer revision when either identity is unavailable',()=>{
    expect(revisionFreshness('abc123',undefined)).toBe('unknown');
    expect(revisionFreshness(undefined,'abc123')).toBe('unknown');
  });
});

describe('displayedTargetHead',()=>{
 it('shows the same verified live head used for a comparable freshness decision',()=>{
  expect(displayedTargetHead('a'.repeat(40),'b'.repeat(40))).toBe('b'.repeat(40));
 });
 it('falls back to the immutable published target when no comparable live head exists',()=>{
  expect(displayedTargetHead('a'.repeat(40))).toBe('a'.repeat(40));
 });
});

describe('freshnessComparisonHead',()=>{
 it('uses a verified live head when the selected branch can be compared',()=>{
  expect(freshnessComparisonHead('a'.repeat(40),'a'.repeat(40),'b'.repeat(40))).toBe('b'.repeat(40));
 });
 it('flags an immutable target mismatch even when live freshness is unavailable',()=>{
  expect(freshnessComparisonHead('a'.repeat(40),'b'.repeat(40))).toBe('b'.repeat(40));
 });
 it('keeps a matching immutable target unknown without a live comparison',()=>{
  expect(freshnessComparisonHead('a'.repeat(40),'a'.repeat(40))).toBeUndefined();
 });
});
