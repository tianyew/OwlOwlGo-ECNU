<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue';
import AppIcon from '../../shared/components/AppIcon.vue';
import type { CompanionQuizContext } from '../companion/demo';
import { learningApi, type Quiz, type StudyFocus, type QuizDraft, type QuizResult, type QuizSubmission, type SubmissionResponse } from '../../shared/api/learning';
const props = defineProps<{
  quizId: string; lessonId?: string; focus?: StudyFocus; disabled: boolean; signedIn: boolean; draft?: QuizDraft;
  submit: (quizId: string, body: QuizSubmission) => Promise<SubmissionResponse>;
}>();
const emit = defineEmits<{ draft: [quizId: string, draft: QuizDraft]; loaded: [quiz: Quiz]; result: [value: QuizResult]; context: [value: CompanionQuizContext] }>();
const quiz = ref<Quiz>();
const answers = ref<Record<string, number>>({});
const result = ref<QuizResult | null>(null);
const completed = ref(false);
const loading = ref(true);
const submitting = ref(false);
const error = ref('');
const page = ref(0);
const focusedQuestion = ref<string | null>(null);
const panel = ref<HTMLElement>();
let submissionId = '';
let disposed = false;
let pendingDraft = Promise.resolve();
const paginated = computed(() => quiz.value?.kind !== 'unit');
const visible = computed(() => quiz.value?.questions.map((question, index) => ({ question, index })).filter(item => !paginated.value || item.index === page.value) ?? []);
const ready = computed(() => Boolean(quiz.value?.questions.length
  && quiz.value.questions.every(q => Number.isInteger(answers.value[q.id]))));
const answered = computed(() => Object.keys(answers.value).length);
const companionQuestion = computed(() => quiz.value?.questions.find(q => q.id === focusedQuestion.value) ?? quiz.value?.questions[page.value]);
watch([companionQuestion, () => Boolean(result.value)], () => {
  const question = companionQuestion.value;
  if (question) emit('context', { quizId: props.quizId, submitted: Boolean(result.value),
    question: { id: question.id, prompt: question.prompt, category: question.category } });
}, { flush: 'post' });
async function load() {
  loading.value = true; error.value = '';
  try {
    const loaded = props.lessonId && props.signedIn
      ? await learningApi.lessonQuiz(props.quizId, props.lessonId)
      : await learningApi.quiz(props.quizId);
    if (disposed) return;
    quiz.value = loaded; completed.value = loaded.unit_completed;
    const draft = loaded.lesson_id ? loaded.draft : props.draft ?? loaded.draft;
    result.value = draft ? null : loaded.result;
    const saved = draft?.answers ?? loaded.result?.items ?? [];
    answers.value = Object.fromEntries(saved.map(item => [item.question_id, item.selected_index]));
    page.value = draft?.current ?? 0;
    emit('loaded', loaded);
  } catch (reason) {
    if (!disposed) error.value = reason instanceof Error ? reason.message : '题目加载失败，请重试。';
  } finally { loading.value = false; }
}
function saveDraft() {
  if (!props.signedIn || !quiz.value || result.value) return;
  const draft: QuizDraft = { content_version: quiz.value.content_version, current: page.value,
    answers: quiz.value.questions.filter(q => Number.isInteger(answers.value[q.id])).map(q => ({ question_id: q.id, selected_index: answers.value[q.id] })) };
  const attempt = quiz.value.attempt_id;
  if (quiz.value.lesson_id && attempt) {
    pendingDraft = pendingDraft.then(async () => {
      try { await learningApi.saveLessonDraft(attempt, draft); }
      catch { if (!disposed) error.value = '草稿保存失败，仍可直接提交本次答案。'; }
    });
  } else emit('draft', props.quizId, draft);
}
function choose(id: string, index: number) {
  focusedQuestion.value = id;
  answers.value = { ...answers.value, [id]: index }; submissionId = ''; error.value = ''; saveDraft();
}
async function turn(index: number) {
  if (!quiz.value || index < 0 || index >= quiz.value.questions.length) return;
  focusedQuestion.value = null;
  page.value = index; saveDraft(); await nextTick(); panel.value?.focus();
}
function retry() {
  focusedQuestion.value = null;
  result.value = null; answers.value = {}; page.value = 0; submissionId = ''; error.value = ''; saveDraft();
}
async function submit() {
  if (!quiz.value || !ready.value || !props.signedIn || props.disabled || submitting.value || result.value) return;
  submitting.value = true; error.value = '';
  submissionId ||= crypto.randomUUID();
  try {
    await pendingDraft;
    if (disposed) return;
    const response = await props.submit(props.quizId, {
      ...(quiz.value.lesson_id ? { lesson_id: quiz.value.lesson_id } : {}),
      submission_id: submissionId, content_version: quiz.value.content_version,
      answers: quiz.value.questions.map(q => ({ question_id: q.id, selected_index: answers.value[q.id] })),
    });
    if (disposed) return;
    error.value = ''; result.value = response.result;
    completed.value = quiz.value.kind === 'unit' && (response.progress.state.completed[response.result.topic ?? '']?.includes(response.result.unit_index ?? -1) ?? false);
    emit('result', response.result);
  } catch (reason) {
    if (!disposed) error.value = reason instanceof Error ? reason.message : '提交失败，请重试。';
  } finally { submitting.value = false; }
}
onMounted(load);
onBeforeUnmount(() => { disposed = true; });
</script>
<template>
  <section ref="panel" class="practice-quiz" :aria-label="quiz?.title ?? '测验'" :aria-busy="loading || submitting" tabindex="-1">
    <p v-if="loading" class="inline-loading" role="status">{{ lessonId ? '正在准备本课小测，首次生成需要一点时间…' : '正在加载题目…' }}</p>
    <div v-if="error" role="alert">{{ error }} <button v-if="!quiz" class="secondary" @click="load">重新加载题目</button></div>
    <template v-if="quiz && !loading">
      <div class="review-heading"><h3>{{ quiz.title }}</h3><span class="muted">{{ quiz.questions.length }} 题 · 单项选择</span></div>
      <p v-if="quiz.lesson_id" class="paper-source">
        <AppIcon name="book" />
        {{ quiz.question_source === 'rag_ai' ? 'AI 个性化小测 · 参考 HSK 大纲' : '本次使用内置小测' }}
        <span>随本版课程保存</span>
      </p>
      <details class="context-help"><summary>作答说明</summary><p>完成全部题目后提交，再查看成绩与解析。{{ quiz.kind === 'unit' ? '小测全部答对后完成本单元；再次练习会保留已通过的记录。' : '可点击题号切换题目，圆点表示已作答。' }}</p></details>
      <p v-if="!signedIn" class="guest-notice">登录后可提交测验并保存成绩；当前可浏览题目与课程。</p>
      <p v-if="paginated" class="quiz-page-status" role="status">第 {{ page + 1 }} / {{ quiz.questions.length }} 题 · 已作答 {{ answered }} / {{ quiz.questions.length }}</p>
      <progress :value="answered" :max="quiz.questions.length" aria-label="测验作答进度"></progress>
      <nav v-if="paginated" class="question-map" aria-label="快速跳转题目"><button v-for="(question, index) in quiz.questions" :key="question.id" :aria-label="`第 ${index + 1} 题，${Number.isInteger(answers[question.id]) ? '已作答' : '未作答'}`" :aria-current="page === index ? 'step' : undefined" :class="{ answered: Number.isInteger(answers[question.id]) }" :disabled="submitting" @click="turn(index)">{{ index + 1 }}<span v-if="Number.isInteger(answers[question.id])" class="answer-dot" aria-hidden="true"></span></button></nav>
      <fieldset v-for="{ question, index } in visible" :key="question.id" class="practice-question" :disabled="Boolean(result) || submitting || !signedIn" @focusin="focusedQuestion = question.id">
        <legend>{{ index + 1 }}. {{ question.prompt }}</legend><p v-if="question.example" class="question-example" style="white-space: pre-wrap">{{ question.example }}</p><p v-if="question.subtitle" class="muted" lang="en">{{ question.subtitle }}</p>
        <label v-for="(option, choice) in question.options" :key="choice" class="practice-option" :class="{
          chosen: answers[question.id] === choice,
          correct: result?.items[index].correct_index === choice,
          wrong: result && answers[question.id] === choice && !result.items[index].is_correct,
        }">
          <input type="radio" :name="question.id" :checked="answers[question.id] === choice" @change="choose(question.id, choice)"><span class="choice-letter" aria-hidden="true">{{ String.fromCharCode(65 + choice) }}</span><span>{{ option }}</span>
        </label>
        <p v-if="result" class="practice-feedback"><strong>{{ result.items[index].is_correct ? '✓ 回答正确' : '待巩固 · 正确答案：' + question.options[result.items[index].correct_index] }}</strong><br>{{ result.items[index].explanation }}</p>
        <small v-if="result?.items[index]?.reference" class="quiz-citation">
          考点「{{ result.items[index].knowledge_point }}」 · {{ result.items[index].reference?.page }}
        </small>
      </fieldset>
      <div v-if="result" class="quiz-result" role="status"><strong>{{ result.score }} 分</strong><span>答对 {{ result.correct }} / {{ result.total }} 题</span><span v-if="quiz.kind !== 'assessment'">{{ result.passed ? '本次测验已通过' : '本次尚未通过，请复习后重试' }}</span><button v-if="quiz.kind !== 'assessment'" class="secondary" :disabled="disabled" @click="retry">重新练习</button></div>
      <p v-if="result && focus" class="study-next" aria-live="polite">
        <template v-if="focus.review">下一步先练「{{ focus.review.skill }}」。本课上方已更新补练，也可以在下一课继续。</template>
        <template v-else>{{ focus.guidance }}</template>
      </p>
      <p v-if="completed" class="completion-badge">✓ 本单元已完成</p>
      <nav v-if="paginated" class="pagination" aria-label="题目分页"><button class="secondary" :disabled="page === 0 || submitting" @click="turn(page - 1)">← 上一题</button><span>第 {{ page + 1 }} / {{ quiz.questions.length }} 题</span><button v-if="page < quiz.questions.length - 1" class="primary" :disabled="submitting" @click="turn(page + 1)">下一题 →</button></nav>
      <p v-if="disabled && !result && !submitting" role="status">请等待进度保存完成后提交。</p>
      <div v-if="!result && (!paginated || page === quiz.questions.length - 1)" class="quiz-submit-area">
        <div v-if="signedIn" class="quiz-submit-hint" :class="{ 'is-ready': ready }" role="status">
          <span class="submit-hint-icon"><AppIcon :name="ready ? 'check' : 'bulb'" /></span>
          <span class="submit-hint-copy">{{ ready ? '全部题目已作答' : `还有 ${quiz.questions.length - answered} 题待完成` }}</span>
        </div>
        <button class="primary" :disabled="!ready || !signedIn || disabled || submitting" @click="submit">{{ submitting ? '正在提交…' : '提交答案' }}<AppIcon v-if="!submitting" name="arrow" /></button>
      </div>
    </template>
  </section>
</template>

<style scoped>
.paper-source {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 6px 10px;
  padding: 10px 14px;
  border-radius: 12px;
  background: #edf6ff;
  color: #12579b;
  font-size: 0.9rem;
  font-weight: 650;
}
.paper-source svg { width: 18px; height: 18px; }
.paper-source span { margin-left: auto; font-size: 0.83rem; font-weight: 400; }
.quiz-citation { display: block; color: #486581; line-height: 1.6; }
</style>
