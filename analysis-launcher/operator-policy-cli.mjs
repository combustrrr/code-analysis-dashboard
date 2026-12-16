import {readFileSync} from 'node:fs';
import {resolveOperatorPolicy} from './operator-policy.mjs';

const MAX_INPUT_BYTES=512*1024;

try {
  const bytes=readFileSync(0);
  if(bytes.length>MAX_INPUT_BYTES)throw new TypeError('Operator policy input exceeds its bounded size.');
  const result=await resolveOperatorPolicy(JSON.parse(bytes.toString('utf8')));
  process.stdout.write(JSON.stringify(result));
} catch(error) {
  process.stderr.write(`operator policy resolution failed: ${String(error?.message||error)}\n`);
  process.exitCode=1;
}
