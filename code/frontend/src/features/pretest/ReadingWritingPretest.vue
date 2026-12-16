<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue';
import { AuthError } from '../../shared/api/auth';
import type { SavedProgress } from '../../shared/api/learning';
import { pretestApi, type PretestAnswer, type PretestAttempt, type PretestSummary } from '../../shared/api/pretest';
import ReadingWritingReport from './ReadingWritingReport.vue';

const props = defineProps<{
  disabled: boolean;
  syncProgress: (progress: SavedProgress) => Promise<void>;
}>();
const emit = defineEmits<{
  complete: [];
  restart: [];
  history: [];
  submitted: [progress: SavedProgress];
  draft: [summary: PretestSummary | null];
  busy: [value: boolean];
}>();
const attempt = ref<PretestAttempt | null>(null);
const answers = ref<Record<string, PretestAnswer>>({});
const current = ref(0);
const scope = ref('');
const total = ref(0);
const loading = ref(true);
const processing = ref(false);
const dirty = ref(false);
const error = ref('');
const conflict = ref(false);
const requestDiagnosis = ref(true);
const submittedHere = ref(false);
const question = computed(() => attempt.value?.questions[current.value]);
const textAnswer = computed({
  get() {
    const value = question.value ? answers.value[question.value.id] : null;
    return typeof value === 'string' ? value : '';
  },
  set: choose,
});
const busy = computed(() => processing.value || dirty.value);
const resolved = computed(() => Object.keys(answers.value).length);
let timer: ReturnType<typeof setTimeout> | undefined;
let inFlight: Promise<boolean> | null = null;
let disposed = false;

watch(busy, value => emit('busy', value));

function adopt(saved: PretestAttempt | null) {
  attempt.value = saved;
  answers.value = { ...saved?.answers };
  current.value = saved?.current ?? 0;
  dirty.value = false;
  conflict.value = false;
}

function publishDraft(saved: PretestAttempt) {
  emit('draft', {
    id: saved.id, answered: Object.keys(saved.answers).length,
    total: saved.questions.length, completed: false, reading_level: null,
  });
}

async function restore() {
  loading.value = true;
  error.value = '';
  clearTimeout(timer);
  try {
    const response = await pretestApi.current();
    if (disposed) return;
    await props.syncProgress(response.progress);
    if (disposed) return;
    scope.value = response.scope;
    total.value = response.attempt?.questions.length || response.total;
    adopt(response.attempt);
    if (response.attempt && !response.attempt.result) publishDraft(response.attempt);
  } catch (reason) {
    error.value = (reason as Error).message;
  } finally {
    loading.value = false;
  }
}

function failed(reason: unknown) {
  error.value = (reason as Error).message;
  conflict.value = reason instanceof AuthError && [404, 409].includes(reason.status);
}

async function start() {
  processing.value = true;
  error.value = '';
  try {
    const saved = await pretestApi.start();
    if (disposed) return;
    if (saved.result) {
      await restore();
      return;
    }
    adopt(saved);
    publishDraft(saved);
  } catch (reason) {
    failed(reason);
  } finally {
    processing.value = false;
  }
}

function persist() {
  clearTimeout(timer);
  if (inFlight) return inFlight;
  if (!dirty.value || !attempt.value || conflict.value) return Promise.resolve(!dirty.value);
  error.value = '';
  inFlight = (async () => {
    try {
      while (dirty.value && attempt.value && !disposed) {
        const saved = attempt.value;
        const draft = answers.value;
        const index = current.value;
        const next = await pretestApi.draft(saved.id, saved.revision, index, draft);
        attempt.value = next;
        if (disposed) return false;
        publishDraft(next);
        dirty.value = answers.value !== draft || current.value !== index;
      }
      return !dirty.value;
    } catch (reason) {
      failed(reason);
      return false;
    } finally {
      inFlight = null;
    }
  })();
  return inFlight;
}

function choose(value: PretestAnswer) {
  if (!question.value) return;
  const key = question.value.id;
  const revised = { ...answers.value };
  if (typeof value === 'string' && !value.trim()) delete revised[key];
  else revised[key] = value;
  answers.value = revised;
  dirty.value = true;
  clearTimeout(timer);
  timer = setTimeout(() => void persist(), typeof value === 'string' ? 400 : 0);
}

async function go(index: number) {
  current.value = index;
  dirty.value = true;
  await persist();
}

async function submit() {
  if (!attempt.value || processing.value) return;
  processing.value = true;
  error.value = '';
  try {
    if (!await persist()) return;
    const submitted = await pretestApi.submit(attempt.value.id, attempt.value.revision);
    if (disposed) return;
    submittedHere.value = requestDiagnosis.value;
    adopt(submitted.attempt);
    emit('submitted', submitted.progress);
  } catch (reason) {
    failed(reason);
  } finally {
    processing.value = false;
  }
}

function beforeUnload(event: BeforeUnloadEvent) {
  if (busy.value) { event.preventDefault(); event.returnValue = ''; }
}
onMounted(() => {
  void restore();
  window.addEventListener('beforeunload', beforeUnload);
});
onBeforeUnmount(() => {
  disposed = true;
  clearTimeout(timer);
  window.removeEventListener('beforeunload', beforeUnload);
  emit('busy', false);
});
</script>

<template>
  <section class="journey-panel pretest-panel">
    <h1>{{ attempt?.result ? '本次前测诊断' : '中文读写前测' }}</h1>
    <p v-if="loading" role="status">正在加载前测…</p>
    <template v-else-if="attempt?.result">
      <ReadingWritingReport :key="attempt.id" :report="attempt.result" can-analyze
        :auto-diagnose="submittedHere" />
      <div class="question-actions">
        <button class="secondary" @click="emit('history')">历次前测</button>
        <button class="secondary" :disabled="disabled" @click="emit('restart')">重新测评</button>
        <button class="primary" :disabled="disabled" @click="emit('complete')">选择学习方向 →</button>
      </div>
    </template>
    <template v-else-if="question && attempt">
      <div class="pretest-progress">
        <span>{{ question.skill === 'reading' ? '阅读理解' : '中文写作' }}</span>
        <span>第 {{ current + 1 }} / {{ attempt.questions.length }} 题</span>
        <span role="status">{{ dirty ? '草稿尚未保存' : '草稿已保存' }}</span>
      </div>
      <progress :value="resolved" :max="attempt.questions.length" aria-label="已处理题目" />
      <div class="question-map pretest-question-map" aria-label="前测题号">
        <button v-for="(item, index) in attempt.questions" :key="item.id" class="secondary"
          :aria-current="index === current ? 'step' : undefined"
          :class="{ answered: Object.hasOwn(answers, item.id) }" :disabled="processing || conflict"
          @click="go(index)">{{ index + 1 }}</button>
      </div>
      <fieldset :key="question.id" class="pretest-question" :disabled="processing || conflict">
        <legend class="sr-only">第 {{ current + 1 }} 题</legend>
        <p class="pretest-material">{{ question.material }}</p>
        <div class="pretest-prompt">
          <h2>{{ question.prompt }}</h2>
          <p v-if="question.prompt_en" class="pretest-prompt-en" lang="en">{{ question.prompt_en }}</p>
        </div>
        <div v-if="question.options" class="pretest-options">
          <label v-for="(option, index) in question.options" :key="option" class="practice-option"
            :class="{ selected: answers[question.id] === index }">
            <input type="radio" :name="question.id" :checked="answers[question.id] === index" @change="choose(index)">
            {{ option }}
          </label>
        </div>
        <input v-else-if="question.kind === 'fill'" type="text" :maxlength="question.max_length"
          aria-label="填写答案" v-model="textAnswer">
        <textarea v-else :maxlength="question.max_length" :rows="question.level === 3 ? 3 : 5"
          aria-label="写作答案" placeholder="请在这里写下你的答案" v-model="textAnswer" />
        <button class="text-button" type="button" @click="choose(null)">
          {{ answers[question.id] === null ? '本题已跳过，可重新作答' : '暂不会，跳过本题' }}
        </button>
      </fieldset>
      <label v-if="current + 1 === attempt.questions.length" class="diagnosis-choice">
        <input v-model="requestDiagnosis" type="checkbox" :disabled="processing">
        <span>提交后自动生成 HSK 读写诊断
          <small>将本卷题目、作答和判分结果发送至 AI 服务进行分析。取消勾选仍可查看成绩。</small>
        </span>
      </label>
      <div class="question-actions">
        <button class="secondary" :disabled="current === 0 || processing || conflict" @click="go(current - 1)">上一题</button>
        <button v-if="current + 1 < attempt.questions.length" class="secondary" :disabled="processing || conflict" @click="go(current + 1)">下一题</button>
        <button class="primary" :disabled="disabled || processing || conflict || resolved !== attempt.questions.length" @click="submit">
          {{ processing ? '正在提交…' : '提交前测' }}
        </button>
      </div>
      <p class="muted">已处理 {{ resolved }} / {{ attempt.questions.length }} 题。每题作答或跳过后即可提交。</p>
    </template>
    <template v-else-if="!error">
      <p>{{ scope }} 共 {{ total }} 题。请独立作答，遇到暂时不会的题可以跳过。</p>
      <div class="question-actions">
        <button class="primary" :disabled="processing || disabled" @click="start">开始前测 →</button>
        <button class="secondary" @click="emit('history')">历次前测</button>
      </div>
    </template>
    <div v-if="error" role="alert" class="save-status">
      <p>{{ error }}</p>
      <button v-if="dirty && !conflict" class="secondary" @click="persist">重试保存</button>
      <button v-else-if="conflict || !attempt" class="secondary" @click="restore">重新加载已保存草稿</button>
    </div>
  </section>
</template>

<style scoped>
.diagnosis-choice { display:flex; align-items:flex-start; gap:10px; margin:16px 0; cursor:pointer; }
.diagnosis-choice input { width:18px; height:18px; flex:none; accent-color:var(--accent); }
.diagnosis-choice small { display:block; line-height:1.6; color:var(--muted); margin-top:4px; }
</style>
