import {MphasisMark} from './MphasisMark';
import {TrustLabMark} from './TrustLabMark';
import './institutional-marks.css';

export function InstitutionalMarks({className=''}:{className?:string}){
 return <span className={`institutional-marks ${className}`.trim()} role="group" aria-label="Institutional contributors">
  <TrustLabMark/>
  <span className="institutional-marks-separator" aria-hidden="true"/>
  <MphasisMark/>
 </span>;
}
