/** Caption overlay scene (docs/15 13b) — transparent background,
 * word-group captions with pop-in + keyword colour from the preset. */
import {Layout, Txt, makeScene2D} from '@revideo/2d';
import {createRef, useScene, waitFor} from '@revideo/core';

type Word = {word: string; start: number; end: number};
type Preset = {
  font?: string; size?: number; uppercase?: boolean;
  fill?: string; keyword?: string; stroke?: number;
  animation?: string; grouping?: number; y?: number;
};

export default makeScene2D('captions', function* (view) {
  const words = useScene().variables.get<Word[]>('words', [])();
  const preset = useScene().variables.get<Preset>('preset', {})();
  const clipStart = useScene().variables.get<number>('clipStart', 0)();
  const duration = useScene().variables.get<number>('duration', 10)();

  const size = preset.size ?? 90;
  const grouping = Math.max(1, preset.grouping ?? 2);
  const row = createRef<Layout>();
  view.add(
    <Layout ref={row} layout gap={18} y={preset.y ?? 560} opacity={0} />,
  );

  const groups: Word[][] = [];
  for (let i = 0; i < words.length; i += grouping)
    groups.push(words.slice(i, i + grouping));

  let t = 0;
  for (const g of groups) {
    const start = Math.max(0, g[0].start - clipStart);
    const end = Math.min(duration, g[g.length - 1].end - clipStart);
    if (end <= t) continue;
    if (start > t) {
      row().opacity(0);
      yield* waitFor(start - t);
      t = start;
    }
    const ki = g.reduce(
      (b, w, i) => (w.word.length > g[b].word.length ? i : b), 0);
    row().removeChildren();
    g.forEach((w, i) => {
      const text = preset.uppercase ? w.word.toUpperCase() : w.word;
      row().add(
        <Txt
          text={text}
          fontFamily={preset.font ?? 'Arial'}
          fontSize={size}
          fontWeight={900}
          fill={i === ki ? (preset.keyword ?? '#FFE500') : (preset.fill ?? '#FFFFFF')}
          stroke={'#000000'}
          lineWidth={preset.stroke ?? 14}
          strokeFirst
          shadowColor={'#000000cc'}
          shadowBlur={18}
          shadowOffsetY={6}
        />,
      );
    });
    row().opacity(1);
    if (preset.animation === 'pop') {
      row().scale(0.72);
      yield* row().scale(1, 0.13);
      t += 0.13;
    }
    if (end > t) {
      yield* waitFor(end - t);
      t = end;
    }
  }
  if (t < duration) {
    row().opacity(0);
    yield* waitFor(duration - t);
  }
});
