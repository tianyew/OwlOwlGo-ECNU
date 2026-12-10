<script setup lang="ts">
import { onBeforeUnmount, ref } from 'vue';
import { companionApi, type MemoryList, type MemorySettings } from '../../shared/api/companion';

defineProps<{ disabled: boolean }>();
const emit = defineEmits<{ changed: [] }>();
const saved = ref<MemoryList>();
const draft = ref<MemorySettings>();
const busy = ref(false);
const error = ref('');
const confirmClear = ref(false);
let disposed = false;
onBeforeUnmount(() => { disposed = true; });
async function load() {
  const value = await companionApi.memory();
  if (!disposed) { saved.value = value; draft.value = { ...value.settings }; }
}
async function toggle(event: Event) {
  if (!(event.target as HTMLDetailsElement).open || busy.value) return;
  await run(load);
}
async function run(action: () => Promise<void>) {
  busy.value = true; error.value = '';
  try { await action(); }
  catch (reason) {
    if (!disposed) error.value = reason instanceof Error ? reason.message : '记忆操作未完成，请重试。';
  } finally { if (!disposed) busy.value = false; }
}
async function save() {
  if (!draft.value) return;
  await run(async () => {
    await companionApi.saveMemory(draft.value!);
    await load();
    if (!disposed) emit('changed');
  });
}
async function forget(id?: string) {
  await run(async () => {
    await companionApi.forgetMemory(id);
    await load();
    if (!disposed) { confirmClear.value = false; emit('changed'); }
  });
}
const names: Record<string, string> = {
  explanation_language: '解释语言', show_pinyin: '显示带调拼音', more_examples: '多给例句',
};
function display(value: string | boolean | undefined) {
  return typeof value === 'boolean' ? (value ? '是' : '否') : value === 'en' ? '英文' : '中文';
}
</script>

<template>
  <details class="memory-settings" @toggle="toggle">
    <summary>对话与记忆设置</summary>
    <p>当前对话会续接。保存讲解偏好后，可在下次伴学时继续使用；学习目标和成绩仍来自学习档案。</p>
    <p v-if="busy" role="status">正在更新记忆…</p>
    <form v-if="draft" @submit.prevent="save">
      <fieldset :disabled="busy || disabled">
        <legend>讲解偏好</legend>
        <label><input v-model="draft.enabled" type="checkbox" />跨次使用讲解偏好</label>
        <label>解释语言<select v-model="draft.explanation_language"><option value="zh">中文</option><option value="en">英文</option></select></label>
        <label><input v-model="draft.show_pinyin" type="checkbox" />显示带调拼音</label>
        <label><input v-model="draft.more_examples" type="checkbox" />多给例句</label>
        <button type="submit">保存记忆设置</button>
      </fieldset>
    </form>
    <template v-if="saved">
      <p v-if="!saved.items.length">暂无保存的偏好或会话摘要。</p>
      <ul v-else>
        <li v-for="item in saved.items" :key="item.id">
          <span v-if="item.kind === 'preference'">{{ names[item.id] }}：{{ display(item.value) }}</span>
          <details v-else>
            <summary>{{ item.unit_id }} · 会话摘录 {{ item.entry_count }} 条</summary>
            <p>练习题：{{ item.question_id }}。摘录用于续接对话，不代表能力结论。</p>
            <p v-for="entry in item.entries" :key="entry.event_id">你：{{ entry.user_excerpt || '教学操作' }}<br />小鸮：{{ entry.assistant_excerpt }}</p>
          </details>
          <button type="button" :disabled="busy || disabled" @click="forget(item.id)">删除此条</button>
        </li>
      </ul>
      <p>清除后不再把旧对话用于回复；原聊天记录、学习目标和成绩保留。</p>
      <button v-if="!confirmClear" type="button" :disabled="busy || disabled" @click="confirmClear = true">清除伴学记忆</button>
      <template v-else><button type="button" :disabled="busy || disabled" @click="forget()">确认清除</button><button type="button" :disabled="busy" @click="confirmClear = false">取消</button></template>
    </template>
    <p v-if="error" role="alert">{{ error }} <button type="button" :disabled="busy || disabled" @click="run(load)">重新读取记忆</button></p>
  </details>
</template>

<style scoped>
.memory-settings { margin-bottom: 14px; padding: 10px; border: 1px solid #dbe3ed; border-radius: 12px; font-size: 12px; line-height: 1.7; }
summary { cursor: pointer; color: #2568a8; }
fieldset { border: 0; padding: 0; } label { display: flex; gap: 6px; align-items: center; margin: 8px 0; }
select, button { padding: 5px 8px; border: 1px solid #cfe1f3; border-radius: 7px; background: #f4f9ff; color: #2568a8; }
button { margin: 4px; } button:disabled { opacity: .55; } ul { padding-left: 18px; } p { overflow-wrap: anywhere; }
</style>
