import {describe,expect,it} from 'vitest';
import {admissionSummary,errorCode,isProjectScopeDenied,organizationInitials,roleLabel,tenancyMessage} from './organizationCopy';

describe('organization copy',()=>{
 it('replaces expected tenancy denials with explanatory text and keeps other messages',()=>{
  const scoped=Object.assign(new Error('This project is not bound to the active organization.'),{code:'organization_project_scope_required'});
  expect(tenancyMessage(scoped,'x')).not.toMatch(/not bound/);
  expect(tenancyMessage(scoped,'x')).toMatch(/Organization repositories/);
  expect(isProjectScopeDenied(scoped)).toBe(true);
  expect(tenancyMessage(Object.assign(new Error('boom'),{code:'organization_installation_scope_required'}),'x')).toMatch(/installation is not connected/);
  expect(tenancyMessage(new Error('GitHub unavailable'),'fallback')).toBe('GitHub unavailable');
  expect(tenancyMessage('nope','fallback')).toBe('fallback');
  expect(errorCode(new Error('x'))).toBeUndefined();
  expect(isProjectScopeDenied(Object.assign(new Error('x'),{code:'role_forbidden'}))).toBe(false);
 });
 it('derives stable initials and role labels for narrow navigation',()=>{
  expect(organizationInitials('Code Analysis Dashboard Engineering')).toBe('CA');
  expect(organizationInitials('acme-org')).toBe('AO');
  expect(organizationInitials('Acme')).toBe('AC');
  expect(organizationInitials('')).toBe('?');
  expect(roleLabel('org_admin')).toBe('org admin');
  expect(roleLabel(null)).toBe('');
 });
 it('never states an admitted repository has no report when reports cannot be listed',()=>{
  expect(admissionSummary('active',undefined,true)).toBe('Repository admitted. No report published yet.');
  expect(admissionSummary('active',undefined,false)).toMatch(/not listed on this page yet/);
  expect(admissionSummary('active',undefined,false)).not.toMatch(/No report published/);
  expect(admissionSummary('active',{published:true},true)).toMatch(/report is published/);
  expect(admissionSummary('revoked',undefined,true)).toMatch(/revoked/);
 });
});
