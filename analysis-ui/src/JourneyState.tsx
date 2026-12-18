import type {ReactNode} from 'react';
import './journey-state.css';

export type JourneyStateMode='loading'|'empty'|'error'|'ready';
export type JourneyStateSize='route'|'section'|'compact';

type JourneyStateProps={
  eyebrow:string;
  title:string;
  description:string;
  mode?:JourneyStateMode;
  size?:JourneyStateSize;
  steps?:readonly [string,string,string];
  activeStep?:0|1|2;
  action?:ReactNode;
  detail?:ReactNode;
  className?:string;
  label?:string;
  headingLevel?:1|2|3;
};

const defaultSteps=['Request','Evidence','View'] as const;

/**
 * One visual and semantic contract for the moments between product screens.
 * It never invents backend progress: the active marker describes only the UI
 * handoff represented by the caller's labels.
 */
export function JourneyState({
  eyebrow,title,description,mode='loading',size='section',steps=defaultSteps,
  activeStep=0,action,detail,className='',label,headingLevel,
}:JourneyStateProps){
  const role=mode==='error'?'alert':'status';
  const Root=size==='route'?'main':'section';
  const Heading=size==='route'||headingLevel===1?'h1':headingLevel===3?'h3':'h2';
  return <Root
    className={`journey-state journey-state-${size} journey-state-${mode} ${className}`.trim()}
    role={size==='route'?undefined:role}
    aria-label={label}
  >
    {size==='route'&&<div className="journey-state-announcement" role={role} aria-label={label}>{title}. {description}</div>}
    {size==='route'&&<header className="journey-state-brand">
      <span aria-hidden="true">CA</span><div><strong>Code Analysis</strong><small>Security review workspace</small></div>
    </header>}
    <div className="journey-state-layout">
      <div className="journey-state-copy">
        <span className="journey-state-eyebrow">{eyebrow}</span>
        <Heading>{title}</Heading>
        <p>{description}</p>
        {detail&&<div className="journey-state-detail">{detail}</div>}
        {action&&<div className="journey-state-action">{action}</div>}
      </div>
      <ol className="journey-state-rail" aria-label="Current progress">
        {steps.map((step,index)=><li
          key={step}
          className={index<activeStep?'is-complete':index===activeStep?'is-current':'is-next'}
          aria-current={mode==='loading'&&index===activeStep?'step':undefined}
        ><span>{String(index+1).padStart(2,'0')}<i className="journey-state-sr">{index<activeStep?' completed':index===activeStep?(mode==='loading'?' in progress':mode==='error'?' unavailable':mode==='empty'?' not available':' current'):' not started'}</i></span><strong>{step}</strong></li>)}
      </ol>
    </div>
  </Root>;
}
