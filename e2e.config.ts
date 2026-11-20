import type { E2EConfig } from 'e2e';
import { web } from '@e2e-dev/web';

export default {
  workers: 1,
  targets: [{
    name: 'chromium',
    engine: web(),
    app: {
      url: 'http://127.0.0.1:0',
      command: {
        executable: process.env.E2E_PYTHON ?? '.venv/bin/python',
        args: ['-m', 'uvicorn', 'tests.e2e_app:app', '--host', '127.0.0.1', '--port', '{port}'],
        log: '.e2e/logs/app.log',
        env: { MFDS_API_KEY: '' },
      },
    },
  }],
} satisfies E2EConfig;
