// @vitest-environment happy-dom
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import { createApp, nextTick, type App } from 'vue';
import GeneratedLesson from '../src/features/assessment/GeneratedLesson.vue';
import LearningJourney from '../src/features/assessment/LearningJourney.vue';
import { lessonApi, type GeneratedLesson as Lesson } from '../src/shared/api/lessons';
import { planApi } from '../src/shared/api/planning';
import { installLearning, withAssessment, topics, settle, click } from './learning-fixtures';

const text = { text: '请问，图书馆在哪儿？', pinyin: 'Qǐngwèn, túshūguǎn zài nǎr?', translation: 'Where is the library?' };
function response(status: Lesson['status'] = 'ready'): Lesson {
  return {
    status, unit_id: 'travel-0', plan_id: 'accepted-plan', title: '礼貌问路', goal: '问路',
    lesson_id: 'saved-lesson', model: 'test-model', generated_at: '2026-12-10T00:00:00Z',
    failure_code: status === 'failed' ? 'generation_unavailable' : null, prompt_version: 'lesson-body-v1',
    content: status !== 'ready' ? null : {
      unit_id: 'travel-0', overview: '针对前测表现，今天练习礼貌询问图书馆的位置。',
      vocabulary: [{ word: '图书馆', pinyin: 'túshūguǎn', meaning: 'library' }],
      grammar: { explanation: '先用请问礼貌开头。', examples: [text] }, passage: text,
      dialogue: [{ ...text, speaker: '游客' }],
      exercises: [{ instruction: '询问博物馆的位置。', reference_answer: '请问，博物馆在哪儿？', explanation: '用在哪儿询问位置。' }],
      self_check: ['我能礼貌地询问位置。'],
    },
  };
}
let app: App;
let host: HTMLDivElement;
beforeEach(() => { host = document.createElement('div'); document.body.appendChild(host); });
afterEach(() => { app?.unmount(); host.remove(); vi.restoreAllMocks(); vi.useRealTimers(); });
function mount() {
  app = createApp(GeneratedLesson, { unit: topics[0].units[0], planId: 'accepted-plan', signedIn: true });
  app.mount(host);
}

it('reads saved course prose without another model call', async () => {
  vi.spyOn(lessonApi, 'get').mockResolvedValue(response());
  const generate = vi.spyOn(lessonApi, 'generate');
  mount(); await settle();
  expect(host.textContent).toContain('针对前测表现');
  expect(host.textContent).toContain('已保存');
  expect(host.textContent).toContain(text.translation);
  expect(host.querySelector('details')?.open).toBe(false);
  expect(generate).not.toHaveBeenCalled();
});

it('generates a missing lesson and restores it after remount', async () => {
  const get = vi.spyOn(lessonApi, 'get').mockResolvedValueOnce(response('missing')).mockResolvedValue(response());
  const generate = vi.spyOn(lessonApi, 'generate').mockResolvedValue(response());
  mount(); await settle();
  expect(generate).toHaveBeenCalledWith('travel-0', 'accepted-plan', expect.any(String));
  expect(host.textContent).toContain('针对前测表现');
  app.unmount(); mount(); await settle();
  expect(get).toHaveBeenCalledTimes(2);
  expect(generate).toHaveBeenCalledTimes(1);
});

it('keeps failed output distinct from foundation content and retries explicitly', async () => {
  vi.spyOn(lessonApi, 'get').mockResolvedValue(response('failed'));
  const generate = vi.spyOn(lessonApi, 'generate').mockResolvedValue(response());
  mount(); await settle();
  expect(host.textContent).toContain('生成未成功');
  expect(host.textContent).not.toContain('AI 生成课程');
  expect(generate).not.toHaveBeenCalled();
  await click(host, '重试生成正文');
  expect(host.textContent).toContain('AI 生成课程');
  expect(generate).toHaveBeenCalledTimes(1);
});

it('checks an unknown network result without repeating generation', async () => {
  vi.spyOn(lessonApi, 'get').mockResolvedValueOnce(response('missing')).mockResolvedValue(response());
  const generate = vi.spyOn(lessonApi, 'generate').mockRejectedValue(new Error('连接中断'));
  mount(); await settle();
  expect(host.textContent).toContain('连接中断');
  await click(host, '重新读取结果');
  expect(host.textContent).toContain('已保存');
  expect(generate).toHaveBeenCalledTimes(1);
});

it('polls an existing generation without a paid retry', async () => {
  vi.useFakeTimers();
  vi.spyOn(lessonApi, 'get').mockResolvedValueOnce(response('running')).mockResolvedValue(response());
  const generate = vi.spyOn(lessonApi, 'generate');
  mount(); await settle();
  expect(host.textContent).toContain('正在确认结果');
  await vi.advanceTimersByTimeAsync(2000); await settle();
  expect(host.textContent).toContain('已保存');
  expect(generate).not.toHaveBeenCalled();
});

it('ignores late content from a previous unit', async () => {
  let finish!: (value: Lesson) => void;
  vi.spyOn(lessonApi, 'get').mockImplementationOnce(() => new Promise(resolve => { finish = resolve; }))
    .mockResolvedValue(response('failed'));
  const props = { unit: topics[0].units[0], planId: 'accepted-plan', signedIn: true };
  const { reactive, h } = await import('vue');
  const state = reactive(props);
  app = createApp({ render: () => h(GeneratedLesson, state) }); app.mount(host); await nextTick();
  state.unit = topics[0].units[1]; await settle();
  finish(response()); await settle();
  expect(host.textContent).not.toContain('针对前测表现');
  expect(host.textContent).toContain(topics[0].units[1].example);
});

it('shows generated prose in the real learning page alongside the formal quiz', async () => {
  const store = installLearning();
  withAssessment(store.saved, 'travel'); store.saved.state.onboarding_complete = true;
  vi.mocked(planApi.current).mockResolvedValue({ requires_replanning: false, candidate: null, plan: {
    plan_id: 'accepted-plan', status: 'accepted', version: 1, topic_id: 'travel', goal: '问路',
    daily_minutes: 30, units: [], days: [], diff: [], created_at: 'now', accepted_at: 'now',
  } });
  vi.mocked(lessonApi.get).mockResolvedValue(response());
  app = createApp(LearningJourney, { userId: 'tester' }); app.mount(host); await settle();
  await click(host, '继续学习');
  expect(host.textContent).toContain('针对前测表现');
  expect(host.querySelector('.practice-quiz')).not.toBeNull();
});
