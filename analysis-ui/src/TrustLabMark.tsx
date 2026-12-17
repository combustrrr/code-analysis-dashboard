import trustLabLogo from './assets/trustlab-logo-landing.webp';

/** The Trust Lab identity remains an independent image and accessibility node. */
export function TrustLabMark(){
 return <span className="institutional-mark institutional-mark-trustlab">
  <img src={trustLabLogo} width="124" height="78" alt="IIT Bombay Trust Lab"/>
 </span>;
}
