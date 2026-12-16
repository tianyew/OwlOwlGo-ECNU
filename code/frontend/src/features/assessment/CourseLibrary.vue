<script setup lang="ts">
import { computed, ref } from 'vue';
import type { Topic } from '../../shared/api/curriculum';
import type { CourseEdition } from '../../shared/api/planning';
import { lessonApi, type GeneratedLesson } from '../../shared/api/lessons';
import AppIcon from '../../shared/components/AppIcon.vue';
import LessonBody from './LessonBody.vue';

const props = defineProps<{
  topics: Topic[]; editions: CourseEdition[]; completed: Record<string, number[]>;
  disabled: boolean; diagnosed: boolean;
}>();
const emit = defineEmits<{
  resume: [plan: CourseEdition]; create: [topic: string]; refresh: [];
}>();
const selection = ref<Record<string, string>>({});
const cards = computed(() => props.topics.map(topic => {
  const versions = props.editions.filter(item => item.topic_id === topic.id);
  const plan = versions.find(p => p.plan_id === selection.value[topic.id]) ?? versions[0];
  const done = props.completed[topic.id] ?? [];
  const next = plan?.units.find(u => u.unit_id === plan.last_unit_id)
    ?? plan?.units.find(u => !done.includes(topic.units.findIndex(t => t.id === u.unit_id)));
  return { topic, versions, plan, done, next, featured: versions.some(item => item.active) };
}).sort((a, b) => Number(b.featured) - Number(a.featured)));
const reading = ref<GeneratedLesson | null>(null);
const loading = ref(false);
const message = ref('');
const error = ref('');
const owner = ref<CourseEdition>();
const currentId = ref('');
const confirming = ref(false);
const date = (iso: string) => new Date(iso).toLocaleString('zh-CN', { hour12: false });
async function read(plan: CourseEdition, id: string, selected: string | null) {
  if (loading.value) return;
  loading.value = true; error.value = ''; message.value = ''; confirming.value = false;
  try {
    reading.value = await lessonApi.archive(id);
    owner.value = plan; currentId.value = selected ?? '';
    window.scrollTo({ top: 0 });
  } catch (reason) { error.value = reason instanceof Error ? reason.message : '读取失败，请重试。'; }
  finally { loading.value = false; }
}
async function useVersion() {
  const plan = owner.value, lesson = reading.value;
  if (!plan || !lesson?.lesson_id || !currentId.value || loading.value) return;
  loading.value = true; error.value = '';
  try {
    await lessonApi.select(lesson.unit_id, plan.plan_id, plan.version, currentId.value, lesson.lesson_id);
    reading.value = null; message.value = '正文版本已切换，旧版仍可回看。'; emit('refresh');
  } catch (reason) { error.value = reason instanceof Error ? reason.message : '切换失败，请刷新后重试。'; }
  finally { loading.value = false; }
}
</script>

<template>
  <section class="library" aria-label="我的课程" :aria-busy="loading">
    <p v-if="error" class="account-error" role="alert">{{ error }}</p>
    <p v-if="message" role="status">{{ message }}</p>
    <article v-if="reading" class="reader">
      <button class="text-button" :disabled="loading" @click="reading = null">← 返回我的课程</button>
      <h1>{{ reading.title }}</h1>
      <p class="muted">第 {{ owner?.edition }} 版计划 · 正文回看 · 不会改变学习进度</p>
      <div v-if="owner?.active && owner.compatible && currentId && reading.lesson_id !== currentId" class="actions">
        <button v-if="!confirming" class="secondary" @click="confirming = true">使用这版正文</button>
        <template v-else>
          <p>将这版正文用于当前单元？原文和小测成绩会保留。</p>
          <button class="primary" :disabled="loading" @click="useVersion">确认切换正文</button>
          <button class="secondary" :disabled="loading" @click="confirming = false">取消</button>
        </template>
      </div>
      <LessonBody :lesson="reading" />
    </article>
    <template v-else>
      <h1>我的课程</h1>
      <p class="muted">切换方向后，已保存的课程和学习记录仍可在这里找到。</p>
      <div class="course-grid">
        <article v-for="{ topic, versions, plan, done, next, featured } in cards" :key="topic.id"
          class="course" :class="{ active: plan?.active, featured }">
          <header>
            <AppIcon :name="topic.id" /><h2>{{ topic.title }}</h2>
            <span>{{ !plan ? '未创建' : !plan.compatible ? '仅可回看' : plan.active ? '当前学习' : '已保存' }}</span>
          </header>
          <template v-if="plan">
            <label v-if="versions.length > 1">计划版本
              <select @change="selection[topic.id] = ($event.target as HTMLSelectElement).value" :aria-label="topic.title + '计划版本'"
                :value="selection[topic.id] ?? plan.plan_id">
                <option v-for="item in versions" :key="item.plan_id" :value="item.plan_id">
                  第 {{ item.edition }} 版 · {{ new Date(item.accepted_at).toLocaleDateString('zh-CN') }}{{ item.active ? ' · 当前' : '' }}
                </option>
              </select>
            </label>
            <p>{{ plan.goal }} · 每天 {{ plan.daily_minutes }} 分钟</p>
            <div class="meter"><progress :max="topic.units.length" :value="done.length" />
              <span>方向进度 {{ done.length }}/{{ topic.units.length }}</span>
            </div>
            <p v-if="!plan.compatible" class="muted">前测或大纲已变化，原文可以回看。完成前测后可重新规划。</p>
            <p v-else class="muted">{{ next ? '继续 · ' + next.title : '所有单元均已通过，可继续复习' }}</p>
            <div class="actions">
              <button v-if="plan.compatible" class="primary" :disabled="disabled || loading" @click="emit('resume', plan)">
                {{ plan.active ? '继续学习' : '恢复这版课程' }}
              </button>
              <button class="secondary" :disabled="!diagnosed || disabled || loading" @click="emit('create', topic.id)">重新规划</button>
            </div>
            <details :key="plan.plan_id">
              <summary>已保存正文（{{ plan.units.reduce((n, u) => n + u.versions.length, 0) }}）</summary>
              <section v-for="u in plan.units" :key="u.unit_id" class="unit-row">
                <strong>{{ u.title }}</strong>
                <small v-if="!u.versions.length">尚未生成</small>
                <small v-if="u.unlinked_results">有小测成绩未关联正文版本，已保留在单元记录中。</small>
                <button v-for="v in u.versions" :key="v.lesson_id" class="text-button"
                  :disabled="loading" @click="read(plan, v.lesson_id, u.lesson_id)">
                  {{ u.lesson_id === v.lesson_id ? '回看当前正文' : '回看其他版本' }} · {{ date(v.generated_at) }}
                  <span v-if="v.last_score != null"> · 最近小测 {{ v.last_score }} 分</span>
                </button>
              </section>
            </details>
          </template>
          <template v-else>
            <p class="muted">{{ topic.description }}</p>
            <button class="secondary" :disabled="disabled || !diagnosed" @click="emit('create', topic.id)">
              {{ diagnosed ? '创建课程' : '完成前测后创建' }}
            </button>
          </template>
        </article>
      </div>
    </template>
  </section>
</template>

<style scoped>
.library { padding: 28px 0; overflow-wrap: anywhere; container-type: inline-size; }
.library h1 { margin: 0 0 10px; font-size: clamp(26px, 2.4vw, 35px); }
.course-grid { display: grid; gap: 18px; margin-top: 22px; }
.course { display: flex; flex-direction: column; gap: 14px; }
.course p { margin: 0; line-height: 1.6; }
.course > button { align-self: flex-start; margin-top: auto; }
.featured { grid-column: 1 / -1; }
@container (min-width: 680px) {
  .course-grid:not(:has(.featured)) { grid-template-columns: repeat(2, minmax(0,1fr)); }
  .featured { display: grid; grid-template-columns: minmax(0,1fr) auto; column-gap: 32px; }
  .featured > * { grid-column: 1; }
  .featured .actions { grid-column: 2; grid-row: 1 / span 4; align-self: center; }
  .featured details { grid-column: 1 / -1; }
}
@container (min-width: 880px) {
  .course-grid:has(.featured) { grid-template-columns: repeat(3, minmax(0,1fr)); }
}
.course,.reader { min-width: 0; padding: clamp(16px, 2.5vw, 26px); border: 2px solid var(--line); border-radius: 20px; background: white; }
.course.active { border-color: var(--accent-line); box-shadow: 0 4px 0 var(--accent-soft); }
header,.actions,.meter { display:flex; gap: 10px; align-items:center; flex-wrap:wrap; }
header { margin: 0; }
header .app-icon { width: 27px; height: 27px; color: var(--accent); }
header h2 { margin: 0; font-size: 20px; }
header span { margin-left:auto; background:var(--canvas); border-radius: 10px; padding:5px 9px; font-size:13px; }
.active header span { background:var(--accent-soft); color:var(--accent-edge); }
.course label,.meter,small { color:var(--muted); font-size:13px; }
.course select { display:block; width:100%; min-width:0; font-size:14px; margin-top:6px; padding:9px 12px; border:1px solid var(--line); border-radius:10px; background:white; color:inherit; }
.meter progress { flex:1; min-width:70px; height:10px; margin:0; accent-color:var(--accent); }
.actions button { padding: 10px 15px; }
.course details { margin:4px 0 0; padding:14px 0 0; border-top:1px solid var(--line); }
.course summary { cursor:pointer; font-weight:650; padding:0; font-size:14px; color:var(--accent); }
.unit-row { display:grid; justify-items:start; gap:5px; margin-top:14px; }
.reader h1 { margin-top:18px; }
</style>
