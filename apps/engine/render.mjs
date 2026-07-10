// Usage: node render.mjs job.json — renders a transparent caption overlay.
import {renderVideo} from '@revideo/renderer';
import {readFileSync} from 'node:fs';

const job = JSON.parse(readFileSync(process.argv[2], 'utf8'));
const t0 = Date.now();
const file = await renderVideo({
  projectFile: './src/project.ts',
  variables: {
    words: job.words,
    preset: job.preset ?? {},
    clipStart: job.clipStart ?? 0,
    duration: job.duration,
  },
  settings: {
    outFile: job.outFile ?? 'captions.webm',
    outDir: job.outDir ?? './out',
    logProgress: false,
    workers: 1,
    projectSettings: {
      size: {x: job.width ?? 1080, y: job.height ?? 1920},
      background: null,
      range: [0, job.duration],
      exporter: {
        name: '@revideo/core/ffmpeg',
        options: {format: 'proRes'},
      },
    },
    puppeteer: {args: ['--no-sandbox']},
  },
});
console.log(JSON.stringify({file, seconds: (Date.now() - t0) / 1000}));
