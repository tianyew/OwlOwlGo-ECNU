// @vitest-environment happy-dom
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import { createApp, type App } from 'vue';
import LearningJourney from '../src/features/assessment/LearningJourney.vue';
import ReadingWritingReport from '../src/features/pretest/ReadingWritingReport.vue';
import { AuthError } from '../src/shared/api/auth';
import { learningApi } from '../src/shared/api/learning';
import { pretestApi, type PretestAttempt, type PretestReport } from '../src/shared/api/pretest';
import { click, installLearning, settle } from './learning-fixtures';

let app: App;
let host: HTMLDivElement;

beforeEach(() => {
  host = document.createElement('div');
  document.body.appendChild(host);
});
afterEach(() => {
  app?.unmount();
  host.remove();
  vi.restoreAllMocks();
});

it('runs the signed-in read/write pretest, resumes a draft and keeps the report on AI failure', async () => {
  const store = installLearning();
  const questions: PretestAttempt['questions'] = [{
    id: 'r1', level: 1, skill: 'reading', kind: 'choice', material: '汉语课 101 教室',
    prompt: '在哪儿上课？', prompt_en: 'Where is the class?', options: ['101 教室', '102 教室'],
  }, {
    id: 'w3', level: 3, skill: 'writing', kind: 'open', material: '和同学约时间',
    prompt: '写一句话', max_length: 120,
  }];
  const meta = { version: 'fixture', standard: 'HSK 3.0', scope: '阅读与写作' };
  let persisted: PretestAttempt | null = null;
  const cloneAttempt = (value: PretestAttempt | null) => structuredClone(value);
  vi.spyOn(pretestApi, 'current').mockImplementation(async () => ({
    attempt: cloneAttempt(persisted), total: questions.length, scope: meta.scope, progress: structuredClone(store.saved),
  }));
  vi.spyOn(pretestApi, 'start').mockImplementation(async () => {
    persisted = { ...meta, id: 'attempt-1', revision: 0, current: 0, answers: {}, questions, result: null };
    return structuredClone(persisted);
  });
  vi.spyOn(pretestApi, 'draft').mockImplementation(async (_id, revision, current, answers) => {
    expect(persisted?.revision).toBe(revision);
    persisted = { ...persisted!, revision: revision + 1, current, answers: { ...answers } };
    return structuredClone(persisted);
  });
  const report: PretestReport = {
    ...meta, id: 'attempt-1', created_at: '2026-12-01T00:00:00Z', scoring_version: 'rules-1', reading_min_fraction: [2, 3],
    reading: { level: 1, bands: [{ level: 1, correct: 1, total: 1 }] },
    writing: { basic_correct: 0, basic_total: 0, open_submitted: 1 },
    advice: ['练习读短通知'], feedback: null,
    items: [{
      ...questions[0], response: 0, outcome: 'correct', answer: 0, reference: '测试依据',
    }, {
      ...questions[1], response: '我们明天见吧。', outcome: 'review',
      criteria: ['写出时间', '写出地点'], sample: '明天下午见。', reference: '测试依据',
    }],
  };
  vi.spyOn(pretestApi, 'submit').mockImplementation(async (_id, revision) => {
    expect(persisted?.revision).toBe(revision);
    expect(persisted?.answers).toEqual({ r1: 0, w3: '我们明天见吧。' });
    persisted = { ...persisted!, questions: [], result: report };
    store.saved = {
      ...store.saved, revision: 1,
      pretest: { id: report.id, answered: 2, total: 2, completed: true, reading_level: 1 },
    };
    return { attempt: structuredClone(persisted), progress: structuredClone(store.saved) };
  });
  const diagnose = vi.spyOn(pretestApi, 'diagnose')
    .mockRejectedValueOnce(new Error('成绩已保存，稍后再试'))
    .mockResolvedValue({
      summary: '已读懂课表中的地点。', priority: 'W3',
      placement: { headline: '读写综合约为 HSK 一级', basis: '先练习定位地点。', writing_focus: '交代地点' },
      tasks: [{ code: 'W3', title: '用完整句子约定时间和地点', skill: 'writing', level: 3,
        answered: 1, correct: null, numbers: [2], observation: '已写出时间。',
        practice: '写一条包含见面地点的短信。' }],
    });
  const feedbackApi = vi.spyOn(pretestApi, 'feedback');
  feedbackApi.mockRejectedValueOnce(new Error('写作反馈暂不可用'));
  feedbackApi.mockResolvedValue({
    ...report,
    feedback: { version: 'writing-feedback-2', items: [{
      question_id: 'w3',
      checks: [
        { criterion_id: 'criterion-2', met: false, quote: '' },
        { criterion_id: 'criterion-1', met: true, quote: '明天' },
      ],
      suggestion: '补充地点。',
    }] },
  });
  vi.spyOn(pretestApi, 'history').mockResolvedValue([report]);
  vi.spyOn(pretestApi, 'report').mockResolvedValue({ result: report, legacy: null });

  async function open() {
    app = createApp(LearningJourney, { userId: 'tester', displayName: '测试' });
    app.mount(host);
    await settle();
    await click(host, '学习设置');
  }
  await open();
  expect(host.textContent).toContain('共 2 题');
  expect(host.querySelector('.companion-launcher')).toBeNull();
  await click(host, '开始前测');
  expect(host.querySelector('[lang="en"]')?.textContent).toBe('Where is the class?');
  expect(host.querySelector('.pretest-options')?.textContent).not.toContain('Where is the class?');
  (host.querySelector('.pretest-options input') as HTMLInputElement).click();
  await click(host, '下一题');

  app.unmount();
  await open();
  expect(host.textContent).toContain('第 2 / 2 题');
  const answer = host.querySelector('textarea')!;
  answer.value = '我们明天见吧。';
  answer.dispatchEvent(new Event('input', { bubbles: true }));
  await settle();
  expect(host.textContent).toContain('发送至 AI 服务');
  expect(host.textContent).not.toContain('DeepSeek');
  expect(diagnose).not.toHaveBeenCalled();
  await click(host, '提交前测');
  expect(diagnose).toHaveBeenCalledWith(report.id);
  expect(host.textContent).toContain('成绩已保存，稍后再试');
  await click(host, '重试综合诊断');
  expect(host.textContent).toContain('已读懂课表中的地点。');
  expect(host.querySelector('.estimate')?.textContent).toBe('读写综合约为 HSK 一级');
  expect(host.textContent).toContain('下一步优先加强');
  expect(host.textContent).toContain('交代地点');
  expect(host.textContent).not.toMatch(/deepseek/i);
  expect(host.textContent).toContain('写作 · HSK 3 级');
  expect(host.textContent).toContain('第 2 题 · 开放作答');
  expect(host.textContent).toContain('写一条包含见面地点的短信。');
  expect(host.textContent).toContain('阅读达到一级参考任务');
  expect(host.textContent).toContain('句子表达');
  await click(host, '获取 AI 写作反馈');
  expect(host.textContent).toContain('写作反馈暂不可用');
  expect(host.textContent).toContain('明天下午见。');
  await click(host, '获取 AI 写作反馈');
  const criteria = [...host.querySelectorAll('details li')];
  expect(criteria.find(row => row.textContent?.includes('写出时间'))?.querySelector('q')?.textContent).toBe('明天');
  expect(criteria.find(row => row.textContent?.includes('写出地点'))?.textContent).toContain('可再补充');
  await click(host, '历次前测');
  expect(host.textContent).toContain('本次前测报告');
  expect(pretestApi.report).toHaveBeenCalledWith(report.id);
  expect(diagnose).toHaveBeenCalledTimes(2);
  await click(host, '返回首页');
  await click(host, '学习设置');
  await click(host, '选择学习方向');
  expect(host.querySelector('.topic-grid')).not.toBeNull();
});

const meta = { version: 'fixture', standard: 'HSK 3.0', scope: '阅读与写作' };
const draft: PretestAttempt = {
  ...meta, id: 'attempt-1', revision: 0, current: 0, answers: {}, result: null,
  questions: [{
    id: 'w3', level: 3, skill: 'writing', kind: 'open',
    material: '和同学约时间', prompt: '写一句话', max_length: 120,
  }],
};
const report: PretestReport = {
  ...meta, id: draft.id, created_at: '2026-12-02T00:00:00Z', scoring_version: 'rules-1',
  reading_min_fraction: [2, 3], reading: { level: 0, bands: [] },
  writing: { basic_correct: 0, basic_total: 0, open_submitted: 0 },
  advice: [], feedback: null, items: [],
};

async function open() {
  app = createApp(LearningJourney, { userId: 'tester', displayName: '测试' });
  app.mount(host);
  await settle();
  await click(host, '学习设置');
}

it('restores completion and the latest progress revision after another tab submits', async () => {
  const store = installLearning();
  let savedAttempt = draft;
  vi.spyOn(pretestApi, 'current').mockImplementation(async () => ({
    attempt: structuredClone(savedAttempt), total: 1, scope: meta.scope, progress: structuredClone(store.saved),
  }));
  vi.spyOn(pretestApi, 'draft').mockRejectedValue(new AuthError('试卷已提交', 409));
  vi.mocked(learningApi.save).mockImplementation(async (state, revision) => {
    if (revision !== store.saved.revision) throw new AuthError('进度已更新', 409);
    store.saved = { ...store.saved, state: structuredClone(state), revision: revision + 1 };
    return structuredClone(store.saved);
  });
  await open();
  savedAttempt = { ...draft, result: report, questions: [], revision: 1, answers: { w3: null } };
  store.saved = {
    ...store.saved, revision: 1,
    pretest: {id:draft.id, completed:true, answered:1, total:1, reading_level:0},
  };
  await click(host, '跳过本题');
  await vi.waitFor(() => expect(host.textContent).toContain('试卷已提交'), { interval: 10 });
  await click(host, '重新加载已保存草稿');
  expect(host.textContent).toContain('本次前测诊断');
  await click(host, '选择学习方向');
  expect(vi.mocked(learningApi.save).mock.calls[0][1]).toBe(1);
  expect(store.saved.state.stage).toBe('topics');
  expect(host.textContent).not.toContain('进度已更新');
});

it('keeps the composing DOM value when a previous save resolves', async () => {
  const store = installLearning();
  vi.spyOn(pretestApi, 'current').mockResolvedValue({ attempt: draft, scope: meta.scope, total: 1, progress: store.saved });
  let finishSave: (() => void) | undefined;
  vi.spyOn(pretestApi, 'draft').mockImplementation((_id, revision, current, answers) =>
    new Promise(resolve => {
      finishSave = () => resolve({...draft, revision: revision + 1, current, answers: {...answers}});
    })
  );
  await open();
  const field = host.querySelector('textarea')!;
  field.value = '我';
  field.dispatchEvent(new InputEvent('input', { bubbles: true }));
  (host.querySelector('.pretest-question-map button') as HTMLButtonElement).click();
  expect(finishSave).toBeDefined();
  field.dispatchEvent(new CompositionEvent('compositionstart', { bubbles: true }));
  field.value = '我zhoumo';
  field.dispatchEvent(new InputEvent('input', { bubbles: true, isComposing: true }));
  expect(field.value).toBe('我zhoumo');
  finishSave!();
  await settle();
  expect(field.value).toBe('我zhoumo');
  field.value = '我周末';
  field.dispatchEvent(new CompositionEvent('compositionend', { bubbles: true }));
  (host.querySelector('.pretest-question-map button') as HTMLButtonElement).click();
  expect(vi.mocked(pretestApi.draft).mock.lastCall?.[3]).toEqual({ w3: '我周末' });
  finishSave!();
  await settle();
});

it('keeps historical AI suggestions without assigning unkeyed evidence to rubric criteria', () => {
  app = createApp(ReadingWritingReport, {
    canAnalyze: false,
    report: {
      ...report,
      writing: { basic_correct: 0, basic_total: 0, open_submitted: 1 },
      items: [{
        ...draft.questions[0], response: '我们在图书馆见吧。', outcome: 'review',
        criteria: ['写出时间', '写出地点'], reference: '测试依据',
      }],
      feedback: { version: 'writing-feedback-1', items: [{
        question_id: 'w3',
        checks: [{ met: true, quote: '图书馆' }, { met: false, quote: '' }],
        suggestion: '补充见面时间。',
      }] },
    },
  });
  app.mount(host);
  expect(host.textContent).toContain('补充见面时间。');
  expect(host.querySelector('details li q')).toBeNull();
  expect(host.textContent).not.toContain('已有证据');
});

it('lets the learner submit without sending a diagnosis request', async () => {
  const store = installLearning();
  const completed = {
    ...report, items: [{ ...draft.questions[0], response: '周六在学校见。', outcome: 'review' as const, reference: '任务大纲' }],
  };
  const filled = { ...draft, answers: { w3: '周六在学校见。' } };
  vi.spyOn(pretestApi, 'current').mockResolvedValue({ attempt: filled, scope: meta.scope, total: 1, progress: store.saved });
  vi.spyOn(pretestApi, 'submit').mockResolvedValue({
    attempt: { ...filled, result: completed, questions: [] },
    progress: { ...store.saved, pretest: {id: draft.id, completed: true, answered: 1, total: 1, reading_level: 0} },
  });
  const request = vi.spyOn(pretestApi, 'diagnose');
  await open();
  const option = host.querySelector<HTMLInputElement>('.diagnosis-choice input')!;
  expect(option.checked).toBe(true);
  option.click();
  await click(host, '提交前测');
  expect(host.textContent).toContain('生成 HSK 综合诊断');
  expect(request).not.toHaveBeenCalled();
});
