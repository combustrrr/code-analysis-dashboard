import {ESLint} from 'eslint';

const source = [
  "const expression = '2 + 2';",
  'eval(expression);',
  "const markup = '<strong>unsafe</strong>';",
  'document.body.innerHTML = markup;',
].join('\n');

const engine = new ESLint({cwd: process.cwd()});
const [result] = await engine.lintText(source, {filePath: 'src/security-rule-canary.js'});
const rules = new Set(result.messages.map(message => message.ruleId));
const expected = ['security/detect-eval-with-expression', 'no-unsanitized/property'];
const missing = expected.filter(rule => !rules.has(rule));
if (missing.length) {
  throw new Error(`ESLint security rule packs are not operational: ${missing.join(', ')}`);
}
console.log(JSON.stringify({verifiedRules: expected}));
