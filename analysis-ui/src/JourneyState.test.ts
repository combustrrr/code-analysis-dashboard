import {createElement} from 'react';
import {renderToStaticMarkup} from 'react-dom/server';
import {describe,expect,it} from 'vitest';
import {JourneyState} from './JourneyState';

describe('JourneyState',()=>{
  it('expresses a truthful three-step loading handoff',()=>{
    const html=renderToStaticMarkup(createElement(JourneyState,{eyebrow:'Opening evidence',title:'Preparing the selected report',description:'The immutable report remains selected while its view loads.',steps:['Revision','Evidence','View'],activeStep:1}));
    expect(html).toContain('role="status"');
    expect(html).not.toContain('aria-busy');
    expect(html).toContain('aria-current="step"');
    expect(html).toContain('completed');
    expect(html.match(/<li/g)).toHaveLength(3);
    expect(html).toContain('Revision');
    expect(html).toContain('Evidence');
    expect(html).toContain('View');
  });

  it('announces unavailable evidence as an alert without claiming activity',()=>{
    const html=renderToStaticMarkup(createElement(JourneyState,{eyebrow:'Evidence unavailable',title:'The report could not be opened',description:'Retry the verified report request.',mode:'error'}));
    expect(html).toContain('role="alert"');
    expect(html).not.toContain('aria-busy');
    expect(html).toContain('journey-state-error');
  });

  it('adds product identity only to full-route handoffs',()=>{
    const route=renderToStaticMarkup(createElement(JourneyState,{eyebrow:'Opening workspace',title:'Preparing your projects',description:'Loading the project register.',size:'route'}));
    const panel=renderToStaticMarkup(createElement(JourneyState,{eyebrow:'Opening workspace',title:'Preparing your projects',description:'Loading the project register.'}));
    expect(route).toContain('Code Analysis');
    expect(route).toContain('Security review workspace');
    expect(route).toContain('<main');
    expect(route).toContain('<h1>Preparing your projects</h1>');
    expect(panel).not.toContain('journey-state-brand');
  });

  it('does not present empty or ready states as work in progress',()=>{
    for(const mode of ['empty','ready'] as const){
      const html=renderToStaticMarkup(createElement(JourneyState,{eyebrow:'Evidence state',title:'No report selected',description:'Choose an available report.',mode,activeStep:1}));
      expect(html).not.toContain('aria-current');
      expect(html).not.toContain('aria-busy');
    }
  });

  it('includes route error detail in the alert announcement',()=>{
    const html=renderToStaticMarkup(createElement(JourneyState,{eyebrow:'Access error',title:'The workspace could not be opened',description:'The verified session was revoked.',size:'route',mode:'error'}));
    expect(html).toContain('role="alert"');
    expect(html).toContain('The workspace could not be opened. The verified session was revoked.');
  });

  it('fits an embedded transition into its surrounding heading hierarchy',()=>{
    const html=renderToStaticMarkup(createElement(JourneyState,{eyebrow:'Scanner readiness',title:'No scanner channels are configured',description:'No reviewed channels are available.',size:'compact',mode:'empty',headingLevel:3}));
    expect(html).toContain('<h3>No scanner channels are configured</h3>');
    expect(html).not.toContain('<h2>');
  });
});
