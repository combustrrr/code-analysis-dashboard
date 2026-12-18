import type {SVGProps} from 'react';
import {GITHUB_ICON_PATH} from './iconPaths';

export function GithubProviderIcon(props:SVGProps<SVGSVGElement>){
 return <svg {...props} className={`ui-icon ${props.className||''}`} viewBox="0 0 24 24" fill="currentColor" aria-hidden="true"><path d={GITHUB_ICON_PATH}/></svg>;
}
