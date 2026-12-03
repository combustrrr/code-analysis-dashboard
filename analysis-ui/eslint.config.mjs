import tseslint from 'typescript-eslint';
import security from 'eslint-plugin-security';
import noUnsanitized from 'eslint-plugin-no-unsanitized';
export default [
  {ignores:['dist/**','public/**','node_modules/**','playwright-report/**','test-results/**']},
  ...tseslint.configs.recommended,
  security.configs.recommended,
  {
    plugins: {'no-unsanitized': noUnsanitized},
    rules: {
      'no-unsanitized/property': 'error',
      'no-unsanitized/method': 'error',
    },
  },
];
