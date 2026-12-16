<script setup lang="ts">
import { onBeforeUnmount, ref, watch } from 'vue';
import LessonBody from './LessonBody.vue';
import type { Unit } from '../../shared/api/curriculum';
import { lessonApi, type GeneratedLesson } from '../../shared/api/lessons';
import { newRequestId } from '../../shared/api/planning';

const props = defineProps<{ unit: Unit; planId?: string; planVersion?: number; signedIn: boolean }>();
const state = ref<GeneratedLesson | null>(null);
const emit = defineEmits<{ reading: [lessonId: string | undefined, previewing: boolean, unitId?: string] }>();
const loading = ref(false);
const error = ref('');
const unknownResult = ref(false);
const preview = ref<GeneratedLesson | null>(null);
onBeforeUnmount(() => emit('reading', undefined, false));
const confirming = ref(false);
const changing = ref(false);
const changeError = ref('');
async function changeVersion(usePreview: boolean) {
  const original = state.value?.lesson_id;
  if (changing.value || !props.planId || !props.planVersion || !original) return;
  const id = sequence;
  changing.value = true; confirming.value = false; changeError.value = '';
  try {
    const result = usePreview && preview.value?.lesson_id
      ? await lessonApi.select(props.unit.id, props.planId, props.planVersion, original, preview.value.lesson_id)
      : await lessonApi.preview(props.unit.id, props.planId, original, newRequestId());
    if (id !== sequence) return;
    if (result.status !== 'ready') {
      changeError.value = '新版尚未生成成功，原文已保留。可在我的课程中查看已保存的版本。';
    } else if (usePreview) {
      state.value = result; preview.value = null;
    } else { preview.value = result; }
  } catch (reason) {
    if (id === sequence) changeError.value = reason instanceof Error ? reason.message : '请到我的课程确认版本。';
  } finally { if (id === sequence) changing.value = false; }
}
function regenerate() { void changeVersion(false); }
function adopt() { void changeVersion(true); }
let sequence = 0;
let timer: ReturnType<typeof setTimeout> | undefined;
let polls = 0;
function cancel() { sequence++; clearTimeout(timer); }
onBeforeUnmount(cancel);

function schedule(id: number) {
  if (++polls > 75) {
    loading.value = false;
    unknownResult.value = true;
    error.value = '生成仍未确认，请重新读取结果。';
    return;
  }
  timer = setTimeout(() => { void load(false, id); }, 2000);
}
async function load(autoGenerate = false, activeId?: number) {
  if (!props.signedIn || !props.planId) return;
  if (activeId === undefined) { clearTimeout(timer); polls = 0; }
  const id = activeId ?? ++sequence;
  const unitId = props.unit.id, planId = props.planId;
  loading.value = true; error.value = ''; unknownResult.value = false;
  try {
    let result = await lessonApi.get(unitId, planId);
    if (id !== sequence) return;
    if (result.status === 'missing' && autoGenerate) {
      result = await lessonApi.generate(unitId, planId, newRequestId());
      if (id !== sequence) return;
    }
    state.value = result;
    if (result.status === 'running') { schedule(id); return; }
    loading.value = false;
  } catch (reason) {
    if (id !== sequence) return;
    error.value = reason instanceof Error ? reason.message : '课程加载失败，请重新读取。';
    unknownResult.value = true;
    loading.value = false;
  }
}
async function retry() {
  if (!props.planId || loading.value) return;
  const id = ++sequence;
  clearTimeout(timer); polls = 0;
  loading.value = true; error.value = ''; unknownResult.value = false;
  try {
    const result = await lessonApi.generate(props.unit.id, props.planId, newRequestId());
    if (id !== sequence) return;
    state.value = result;
    if (result.status === 'running') { schedule(id); return; }
    loading.value = false;
  } catch (reason) {
    if (id !== sequence) return;
    error.value = reason instanceof Error ? reason.message : '生成结果未确认，请重新读取。';
    unknownResult.value = true;
    loading.value = false;
  }
}
watch(() => [props.unit.id, props.planId, props.signedIn], () => {
  cancel(); preview.value = null; confirming.value = false; changing.value = false; changeError.value = '';
  polls = 0; state.value = null; error.value = ''; loading.value = false;
  unknownResult.value = false;
  void load(true);
}, { immediate: true });
watch([state, preview, loading, () => props.unit.id], () => emit('reading',
  state.value?.status === 'ready' ? state.value.lesson_id ?? undefined : undefined,
  Boolean(preview.value), loading.value ? undefined : props.unit.id), { immediate: true });
</script>

<template>
  <section class="generated-lesson" aria-label="课程正文" :aria-busy="loading">
    <p v-if="loading" role="status">{{ state?.status === 'running' ? '课程正在生成，正在确认结果…' : '正在读取或生成本课正文，首次生成需要一些时间…' }}</p>
    <div v-if="error" role="alert"><p>{{ error }}</p><button class="secondary" :disabled="loading" @click="load(false)">重新读取结果</button></div>
    <template v-if="state?.status === 'ready' && state.content">
      <div v-if="preview" class="version-actions">
        <strong>新正文预览 · 尚未启用</strong>
        <button class="primary" :disabled="changing" @click="adopt">使用新版正文</button>
        <button class="secondary" :disabled="changing" @click="preview = null">保留原文</button>
      </div>
      <div v-else-if="planVersion && state.lesson_id" class="version-actions">
        <button v-if="!confirming" class="text-button" :disabled="changing" @click="confirming = true">
          {{ changing ? '正在生成新版，原文仍可阅读…' : '重新生成正文' }}
        </button>
        <template v-else>
          <p>生成本课的新版本？你可以先预览再决定是否使用。原文和成绩都会保留。</p>
          <button class="primary" @click="regenerate">确认生成新版</button>
          <button class="secondary" @click="confirming = false">取消</button>
        </template>
      </div>
      <p v-if="changeError" role="alert">{{ changeError }}</p>
      <LessonBody :lesson="preview ?? state" />
    </template>
    <template v-else>
      <div v-if="state?.status === 'failed'" role="alert"><p>本课正文生成未成功，结果没有作为课程保存。{{ state.failure_code === 'content_validation_failed' ? '生成内容未通过完整性检查。' : state.failure_code === 'generation_interrupted' ? '上次生成已中断。' : '生成服务暂不可用。' }}你可以重试，或先阅读下方基础课程。</p><button class="primary" :disabled="loading || unknownResult" @click="retry">重试生成正文</button></div>
      <button v-else-if="state?.status === 'missing' && !loading && !unknownResult" class="primary" @click="retry">生成本课正文</button>
      <p v-if="signedIn && !planId" class="muted">正在读取已接受的学习计划；接受计划后可生成个性化正文。</p>
      <details :open="!signedIn || !planId" class="context-help"><summary>基础课程内容</summary>
        <h3>这一课，你可以做到</h3><p>{{ unit.goal }}</p><p><strong>词汇与拼音：</strong>{{ unit.words }}</p>
        <div class="lesson-note"><strong>核心句型</strong><p>{{ unit.grammar }}</p><p>{{ unit.example }}</p></div>
        <h3>走进真实情境</h3><div class="lesson-dialogue"><p v-for="(line, index) in unit.dialogue" :key="index">{{ line }}</p></div>
        <h3>从理解到运用</h3><ol class="practice-tasks"><li v-for="task in unit.practices" :key="task">{{ task }}</li></ol>
      </details>
    </template>
  </section>
</template>

<style scoped>
.generated-lesson { overflow-wrap: anywhere; }
.version-actions { display: flex; align-items: center; flex-wrap: wrap; gap: 12px; padding-block: 12px; }
.version-actions p { width: 100%; }
</style>
