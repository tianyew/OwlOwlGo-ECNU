// @vitest-environment happy-dom
import { afterEach, expect, it, vi } from 'vitest';
import { createApp, type App } from 'vue';
import VariantExercise from '../src/features/assessment/VariantExercise.vue';
import { learningApi, type ReviewItem, type ReviewVariant } from '../src/shared/api/learning';
import { click, profileFixture, resultFixture, settle } from './learning-fixtures';

const variant: ReviewVariant = {
  id: 'variant', name: '楼层位置', prompt: '图书馆在四楼的下一层，借书去几楼？',
  options: ['三楼', '四楼', '五楼'], result: null,
};
const graded = { ...variant, result: {
  selected_index: 0, correct_index: 0, is_correct: true, explanation: '四楼的下一层是三楼。',
} };
let app: App;
let host: HTMLDivElement;
async function mount(status: ReviewItem['variant_status']) {
  const result = resultFixture('unit-campus-0');
  const item: ReviewItem = {
    ...result.items[1], is_correct: false, submission_id: result.submission_id,
    source_question_id: result.items[1].question_id, quiz_id: result.quiz_id, unit_id: 'campus-0',
    topic_id: 'campus', reason: '', last_submitted_at: null, practice_available: true, variant_status: status,
  };
  const onPracticed = vi.fn();
  host = document.createElement('div');
  document.body.appendChild(host);
  app = createApp(VariantExercise, { item, onPracticed });
  app.mount(host);
  await settle();
  return onPracticed;
}
afterEach(() => { app?.unmount(); host?.remove(); vi.restoreAllMocks(); });

it('only generates on demand, retries and reports the graded profile once', async () => {
  const open = vi.spyOn(learningApi, 'openVariant')
    .mockRejectedValueOnce(new Error('暂时无法生成')).mockResolvedValue(variant);
  const profile = profileFixture();
  const answer = vi.spyOn(learningApi, 'answerVariant').mockResolvedValue({ variant: graded, profile });
  const practiced = await mount('missing');
  expect(open).not.toHaveBeenCalled();
  await click(host, '开始练习');
  expect(host.querySelector('[role=alert]')?.textContent).toContain('暂时无法生成');
  await click(host, '重新加载');
  expect(host.textContent).not.toContain(graded.result.explanation);
  expect(host.querySelector('button')?.disabled).toBe(true);
  host.querySelector('input')!.click();
  await settle();
  await click(host, '提交练习');
  expect(answer).toHaveBeenCalledWith('variant', 0);
  expect(practiced).toHaveBeenCalledOnce();
  expect(practiced).toHaveBeenCalledWith(profile);
  expect(host.textContent).toContain(graded.result.explanation);
  expect(host.querySelector('fieldset')?.disabled).toBe(true);
});

it('restores graded feedback without resubmitting an answer', async () => {
  vi.spyOn(learningApi, 'openVariant').mockResolvedValue(graded);
  const practiced = await mount('answered');
  expect(host.textContent).toContain(graded.result.explanation);
  expect(host.querySelector('input')?.checked).toBe(true);
  expect(host.querySelector('button')).toBeNull();
  expect(practiced).not.toHaveBeenCalled();
});
