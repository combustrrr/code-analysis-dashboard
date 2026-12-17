export function setupLandingMotion(root:ParentNode=document){
 const landing=root.querySelector<HTMLElement>('.auth-entry');
 const revealItems=Array.from(root.querySelectorAll<HTMLElement>('[data-reveal]'));
 if(!landing||!revealItems.length||document.documentElement.dataset.motion==='reduced'||matchMedia('(prefers-reduced-motion: reduce)').matches||!('IntersectionObserver' in window))return()=>{};
 landing.dataset.motionReady='true';
 const observer=new IntersectionObserver(entries=>{
  for(const entry of entries){
   if(!entry.isIntersecting)continue;
   (entry.target as HTMLElement).dataset.visible='true';
   observer.unobserve(entry.target);
  }
 },{rootMargin:'0px 0px -12% 0px',threshold:.12});
 revealItems.forEach(item=>observer.observe(item));
 return()=>observer.disconnect();
}
