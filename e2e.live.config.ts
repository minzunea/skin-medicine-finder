import type { E2EConfig } from 'e2e';
import { web } from '@e2e-dev/web';

export default {
  tests: 'tests/live/**/*.live.ts',
  workers: 1,
  output: '.e2e/live',
  targets: [{
    name: 'real-data-chromium', engine: web(),
    app: {
      url: 'http://127.0.0.1:0',
      command: {
        executable: process.env.E2E_PYTHON ?? '.venv/bin/python',
        args: ['-m', 'uvicorn', 'app.main:app', '--host', '127.0.0.1', '--port', '{port}'],
        env: { INGREDIENT_DB_PATH: process.env.INGREDIENT_DB_PATH ?? 'data/ingredients.db' },
        log: '.e2e/logs/live-app.log',
      },
    },
  }],
} satisfies E2EConfig;
