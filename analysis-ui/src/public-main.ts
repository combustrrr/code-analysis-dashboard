import './landing-fonts.css';
import './document.css';
import './landing-controls.css';
import './institutional-lockup.css';
import './auth-entry.css';
import {landingShell} from './landing-shell';
import {setupLandingMotion} from './landingMotion';
import {beginGitHubSignIn,readSessionHandle} from './authClient';
import {preloadAuthenticatedBootstrap,validBootstrapEndpoint} from './authBootstrap';

const callback = new URLSearchParams(location.hash.slice(1));
const sessionHandle=readSessionHandle();
const needsApplication = location.hash.startsWith('#/') || callback.has('analysis_auth') || callback.has('analysis_auth_error') || Boolean(sessionHandle);

if (needsApplication) {
  performance.mark('analysis-auth-app-import-start');
  const application=import('./main');
  const endpoint=validBootstrapEndpoint(import.meta.env.VITE_LAUNCH_ENDPOINT);
  if(endpoint&&sessionHandle){performance.mark('analysis-auth-bootstrap-start');void preloadAuthenticatedBootstrap(endpoint,sessionHandle)?.catch(()=>{});}
  void application;
} else {
  const root = document.getElementById('root');
  if (!root) throw new Error('Application root is missing.');
  const motion = (() => { try { return localStorage.getItem('analysis-motion') === 'reduced' ? 'reduced' : 'system'; } catch { return 'system'; } })();
  document.documentElement.dataset.motion = motion;
  root.innerHTML = landingShell();
  setupLandingMotion(root);
  const appearance = (() => { try { return localStorage.getItem('analysis-theme') === 'light' ? 'light' : 'dark'; } catch { return 'dark'; } })();
  const setAppearance = (value: 'dark'|'light') => {
    document.documentElement.dataset.theme = value;
    try { localStorage.setItem('analysis-theme', value); } catch {}
    document.querySelectorAll<HTMLButtonElement>('[data-theme-value]').forEach(button => button.setAttribute('aria-pressed', String(button.dataset.themeValue === value)));
  };
  setAppearance(appearance);
  document.querySelectorAll<HTMLButtonElement>('[data-theme-value]').forEach(button => button.addEventListener('click', () => setAppearance(button.dataset.themeValue === 'light' ? 'light' : 'dark')));
  document.querySelectorAll<HTMLButtonElement>('[data-marquee-toggle]').forEach(button => button.addEventListener('click', () => {
    const frame=button.closest<HTMLElement>('.auth-entry-marquee-frame');
    const paused=frame?.dataset.paused!=='true';
    if(frame)frame.dataset.paused=String(paused);
    button.textContent=paused?'Resume motion':'Pause motion';
  }));
  const endpoint = (() => { try { const value = new URL(import.meta.env.VITE_LAUNCH_ENDPOINT || ''); return value.protocol === 'https:' && value.pathname === '/' && !value.search && !value.hash && !value.username && !value.password ? value.origin : undefined; } catch { return undefined; } })();
  const status = document.querySelector<HTMLElement>('.landing-status');
  const actions = Array.from(document.querySelectorAll<HTMLButtonElement>('[data-sign-in]'));
  const announce = (message: string, error = false) => { if (!status) return; status.className = `landing-status${error ? ' landing-error' : ''}`; status.setAttribute('role', error ? 'alert' : 'status'); status.textContent = message; };
  const setPending = (pending: boolean) => actions.forEach(action => {
    action.disabled = pending || !endpoint;
    const label = action.querySelector<HTMLElement>('[data-sign-in-label]');
    action.querySelector<SVGElement>('.ui-icon')?.toggleAttribute('hidden',pending);
    const text = pending ? 'Signing in…' : action.dataset.idleLabel || 'Sign in with GitHub';
    if (label) label.textContent = text;
    else action.textContent = text;
  });
  setPending(false);
  if (!endpoint) announce('GitHub sign-in is temporarily unavailable. Try again shortly.', true);
  const signIn = async () => {
    if (!endpoint) return;
    setPending(true);
    announce('Opening GitHub. Continue securely to confirm your identity.');
    try {
      await beginGitHubSignIn(endpoint);
    } catch {
      setPending(false);
      announce('GitHub sign-in could not start. Try again.', true);
    }
  };
  actions.forEach(action => action.addEventListener('click', () => { void signIn(); }));
}
