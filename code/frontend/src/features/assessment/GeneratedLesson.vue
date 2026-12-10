<script setup lang="ts">
import { onBeforeUnmount, ref, watch } from 'vue';
import type { Unit } from '../../shared/api/curriculum';
import { lessonApi, type GeneratedLesson } from '../../shared/api/lessons';
import { newRequestId } from '../../shared/api/planning';

const props = defineProps<{ unit: Unit; planId?: string; signedIn: boolean }>();
const state = ref<GeneratedLesson | null>(null);
const loading = ref(false);
const error = ref('');
const unknownResult = ref(false);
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
  cancel(); polls = 0; state.value = null; error.value = ''; loading.value = false;
  unknownResult.value = false;
  void load(true);
}, { immediate: true });
</script>

<template>
  <section class="generated-lesson" aria-label="课程正文" :aria-busy="loading">
    <p v-if="loading" role="status">{{ state?.status === 'running' ? '课程正在生成，正在确认结果…' : '正在读取或生成本课正文，首次生成需要一些时间…' }}</p>
    <div v-if="error" role="alert"><p>{{ error }}</p><button class="secondary" :disabled="loading" @click="load(false)">重新读取结果</button></div>
    <template v-if="state?.status === 'ready' && state.content">
      <p class="muted">AI 生成课程 · {{ state.model }} · {{ state.generated_at ? new Date(state.generated_at).toLocaleString() : '' }} · 已保存</p>
      <p>{{ state.content.overview }}</p>
      <h3>这一课，你可以做到</h3><p>{{ unit.goal }}</p>
      <h3>词汇与拼音</h3>
      <dl class="lesson-vocabulary"><div v-for="word in state.content.vocabulary" :key="word.word"><dt><strong>{{ word.word }}</strong> <span lang="zh-Latn">{{ word.pinyin }}</span></dt><dd>{{ word.meaning }}</dd></div></dl>
      <div class="lesson-note"><h3>核心句型</h3><p>{{ state.content.grammar.explanation }}</p>
        <div v-for="example in state.content.grammar.examples" :key="example.text" class="bilingual-block"><p>{{ example.text }}</p><p class="muted" lang="zh-Latn">{{ example.pinyin }}</p><p lang="en">{{ example.translation }}</p></div>
      </div>
      <h3>读一段本课短文</h3><div class="bilingual-block"><p>{{ state.content.passage.text }}</p><p class="muted" lang="zh-Latn">{{ state.content.passage.pinyin }}</p><p lang="en">{{ state.content.passage.translation }}</p></div>
      <h3>走进真实情境</h3><div class="generated-dialogue"><div v-for="(line, index) in state.content.dialogue" :key="index" class="bilingual-block"><p><strong>{{ line.speaker }}：</strong>{{ line.text }}</p><p class="muted" lang="zh-Latn">{{ line.pinyin }}</p><p lang="en">{{ line.translation }}</p></div></div>
      <h3>从理解到运用</h3><p class="muted">以下为自练，参考答案展开后可核对，不计正式成绩。</p>
      <ol class="practice-tasks"><li v-for="(exercise, index) in state.content.exercises" :key="index"><p>{{ exercise.instruction }}</p><details><summary>查看参考答案与解析</summary><p>{{ exercise.reference_answer }}</p><p>{{ exercise.explanation }}</p></details></li></ol>
      <h3>学完自查</h3><ul><li v-for="item in state.content.self_check" :key="item">{{ item }}</li></ul>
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
.lesson-vocabulary { display: grid; grid-template-columns: repeat(auto-fit, minmax(180px, 1fr)); gap: 1rem; }
.lesson-vocabulary dd { margin: .4rem 0 0; }
.bilingual-block { margin: 1rem 0; }
.bilingual-block p { margin: .35rem 0; white-space: pre-line; }
.generated-dialogue .bilingual-block { padding: 1rem; border: 1px solid #dce5ef; border-radius: 16px; background: #f7f9fc; }
.practice-tasks details { margin-bottom: 1rem; }
</style>
