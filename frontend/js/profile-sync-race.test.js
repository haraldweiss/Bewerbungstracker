// SPDX-License-Identifier: AGPL-3.0-or-later
// © 2026 Harald Weiss
const fs = require('fs');
const path = require('path');

const indexHtml = fs.readFileSync(path.join(__dirname, '..', '..', 'index.html'), 'utf8');
const startMarker = '// localStorage als Cache;';
const endMarker = 'async function saveToStorage()';
const start = indexHtml.indexOf(startMarker);
const end = indexHtml.indexOf(endMarker, start);

function deferred() {
  let resolve;
  let reject;
  const promise = new Promise((res, rej) => { resolve = res; reject = rej; });
  return { promise, resolve, reject };
}

/**
 * Lädt den inline eingebetteten Profile-Sync-Block aus index.html in eine
 * isolierte Sandbox, damit die Reihenfolge/Race-Logik direkt testbar ist.
 */
function loadProfileSync({ authFetch }) {
  const store = new Map();
  const localStorage = {
    getItem: (k) => (store.has(k) ? store.get(k) : null),
    setItem: (k, v) => { store.set(k, String(v)); },
    removeItem: (k) => { store.delete(k); },
  };
  const state = { settings: { theme: 'dark' } };
  const showJobDiscoveryModal = jest.fn();
  const sandboxConsole = { warn: jest.fn(), log: jest.fn(), error: jest.fn() };

  const factory = new Function(
    'Auth', 'localStorage', 'state', 'showJobDiscoveryModal', 'console',
    'setTimeout', 'clearTimeout',
    `${indexHtml.slice(start, end)}
     return { syncProfileToDB, loadProfileFromDB };`
  );
  const mod = factory(
    { getToken: () => 'token', fetch: authFetch, clearUserData: () => {
      localStorage.removeItem('cvData');
      localStorage.removeItem('cvComparisons');
    } },
    localStorage,
    state,
    showJobDiscoveryModal,
    sandboxConsole,
    setTimeout,
    clearTimeout,
  );
  return { ...mod, localStorage, state };
}

describe('profile sync race protection', () => {
  beforeEach(() => {
    jest.useFakeTimers();
  });

  afterEach(() => {
    jest.clearAllTimers();
    jest.useRealTimers();
  });

  test('snapshots cvData before awaiting settings PUT', async () => {
    const settingsPut = deferred();
    const calls = [];
    const { syncProfileToDB, localStorage } = loadProfileSync({
      authFetch: jest.fn((endpoint, options = {}) => {
        calls.push({ endpoint, options });
        if (endpoint === '/settings' && options.method === 'PUT') {
          return settingsPut.promise;
        }
        return Promise.resolve({ cv: { cvData: null }, is_first_cv_upload: false });
      }),
    });
    localStorage.setItem('cvData', JSON.stringify({ text: 'Mein CV', fileName: 'cv.txt' }));

    const pending = syncProfileToDB();
    // Paralleler Tab-Load cleart localStorage, während Settings-PUT läuft.
    localStorage.removeItem('cvData');
    settingsPut.resolve({});
    await pending;

    const cvPut = calls.find(c => c.endpoint === '/profile/cv' && c.options.method === 'PUT');
    expect(cvPut).toBeTruthy();
    const body = JSON.parse(cvPut.options.body);
    expect(body.cvData).toEqual({ text: 'Mein CV', fileName: 'cv.txt' });
  });

  test('skips sync while loadProfileFromDB is restoring localStorage', async () => {
    const settingsGet = deferred();
    const calls = [];
    const { syncProfileToDB, loadProfileFromDB, localStorage } = loadProfileSync({
      authFetch: jest.fn((endpoint, options = {}) => {
        calls.push({ endpoint, options });
        if (endpoint === '/settings' && (!options.method || options.method === 'GET')) {
          return settingsGet.promise;
        }
        if (endpoint === '/profile/cv' && (!options.method || options.method === 'GET')) {
          return Promise.resolve({ cv: { cvData: { text: 'DB CV', fileName: 'db.pdf' } } });
        }
        return Promise.resolve({});
      }),
    });
    localStorage.setItem('cvData', JSON.stringify({ text: 'Alt', fileName: 'old.txt' }));

    const loading = loadProfileFromDB();
    await Promise.resolve();
    // Während des Loads ist localStorage geleert; Sync darf nichts schreiben.
    await syncProfileToDB();
    expect(calls.filter(c => c.options.method === 'PUT')).toHaveLength(0);

    settingsGet.resolve({ settings: { theme: 'dark' } });
    await loading;
    expect(JSON.parse(localStorage.getItem('cvData')).text).toBe('DB CV');

    // Nach dem Load darf Sync wieder normal schreiben.
    await syncProfileToDB();
    const cvPut = calls.find(c => c.endpoint === '/profile/cv' && c.options.method === 'PUT');
    expect(cvPut).toBeTruthy();
    expect(JSON.parse(cvPut.options.body).cvData.text).toBe('DB CV');
  });
});
