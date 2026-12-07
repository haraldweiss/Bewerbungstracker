// The Babel 8 migration must retain TypeScript, ES imports and Jest's hoisting
// transform together. Disabling babel-preset-jest can make simple JS tests pass
// while silently removing mock hoisting.
import { basename } from 'node:path';

jest.mock('node:path', () => ({ basename: () => 'hoisted-transform' }));

test('the configured Babel transform handles TypeScript imports and mock hoisting', () => {
  const transformedValue: string = basename('/disposable/toolchain/fixture');
  expect(transformedValue).toBe('hoisted-transform');
});
