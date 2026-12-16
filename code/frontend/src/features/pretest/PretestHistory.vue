<script setup lang="ts">
import { onMounted, ref } from 'vue';
import type { QuizResult } from '../../shared/api/learning';
import { pretestApi, type HistoryReport } from '../../shared/api/pretest';
import AppIcon from '../../shared/components/AppIcon.vue';
import ReadingWritingReport from './ReadingWritingReport.vue';

const props = defineProps<{ currentId?: string; legacy?: QuizResult }>();
const emit = defineEmits<{ back: [] }>();
const entries = ref<Awaited<ReturnType<typeof pretestApi.history>>>([]);
const active = ref<HistoryReport>();
const historical = ref(false);
const loading = ref(true);
const error = ref('');

async function select(id: string, history: boolean) {
  loading.value = true;
  error.value = '';
  try {
    active.value = await pretestApi.report(id);
    historical.value = history;
  } catch (reason) {
    error.value = (reason as Error).message;
  } finally {
    loading.value = false;
  }
}

async function load() {
  loading.value = true;
  error.value = '';
  try {
    entries.value = await pretestApi.history();
    if (props.currentId) await select(props.currentId, false);
    else if (props.legacy) active.value = { legacy: props.legacy, result: null };
  } catch (reason) {
    error.value = (reason as Error).message;
  } finally {
    loading.value = false;
  }
}

function dateLabel(value: string | null) {
  return value ? new Date(value).toLocaleString('zh-CN', { dateStyle: 'medium', timeStyle: 'short' }) : '日期未记录';
}
onMounted(load);
</script>

<template>
  <section class="journey-panel pretest-panel">
    <button class="text-button" @click="emit('back')">← 返回首页</button>
    <h1 class="record-heading">{{ active ? historical ? '历史前测报告' : '本次前测报告' : '前测记录' }}</h1>
    <p v-if="loading" role="status">正在加载前测记录…</p>
    <template v-else-if="active">
      <ReadingWritingReport v-if="active.result" :key="active.result.id" :report="active.result" :can-analyze="!historical" />
      <template v-else-if="active.legacy">
        <p>拼音与声调文字辨识 · {{ dateLabel(active.legacy.created_at) }}</p>
        <p>答对 {{ active.legacy.correct }} / {{ active.legacy.total }} 题，得分 {{ active.legacy.score }} / 100。</p>
        <details v-for="item in active.legacy.items" :key="item.question_id" class="context-help">
          <summary>{{ item.prompt }}</summary>
          <p>你的答案 {{ item.options[item.selected_index] }}</p><p>{{ item.explanation }}</p>
        </details>
        <slot v-if="!historical" name="legacy-analysis" />
      </template>
    </template>
    <p v-if="error" role="alert">{{ error }} <button class="secondary" @click="load">重新加载</button></p>
    <section class="record-box record-history">
      <h2 class="record-title"><AppIcon name="calendar" />历次前测</h2>
      <p v-if="!loading && !entries.length" class="record-copy">这里会显示已经提交的前测报告。</p>
      <ul>
        <li v-for="entry in entries" :key="entry.id">
          <button class="record-link" :disabled="loading"
            :aria-current="entry.id === (active?.result?.id ?? active?.legacy?.submission_id) || undefined"
            @click="select(entry.id, entry.id !== currentId && entry.id !== legacy?.submission_id)">
            <span class="record-emblem"><AppIcon name="book" /></span>
            <span class="row-copy"><strong>{{ dateLabel(entry.created_at) }}</strong><small>{{ entry.scope }}</small></span>
            <AppIcon name="arrow" />
          </button>
        </li>
      </ul>
    </section>
  </section>
</template>
