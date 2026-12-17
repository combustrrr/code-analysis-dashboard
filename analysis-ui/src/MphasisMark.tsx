import mphasisLogo from './assets/mphasis-logo-landing.webp';

/** The Mphasis identity remains an independent image and accessibility node. */
export function MphasisMark(){
 return <span className="institutional-mark institutional-mark-mphasis">
  <img src={mphasisLogo} width="212" height="66" alt="Mphasis"/>
 </span>;
}
