<script setup lang="ts">
import type { StudyFocus } from '../../shared/api/learning';
defineProps<{ focus: StudyFocus; preview?: boolean }>();
</script>

<template>
  <aside class="study-focus" aria-label="学习重点">
    <template v-if="focus.review">
      <strong>{{ preview ? '先复习' : '课前补练' }} · {{ focus.review.skill }}</strong>
      <p>在「{{ focus.review.origin }}」中，这个知识点最近一次还没答对。</p>
      <p>{{ focus.review.task }}</p>
      <details v-if="!preview" :key="focus.review.task">
        <summary>查看提示或示例</summary>
        <p>{{ focus.review.hint }}</p>
      </details>
      <small>补练不计分，正式测验中同题答对后会更新。</small>
    </template>
    <template v-else>
      <strong>学习重点</strong>
      <p>{{ focus.guidance }}</p>
    </template>
  </aside>
</template>

<style scoped>
.study-focus { margin: 14px 0; padding: 16px 20px; border-radius: 14px; background: var(--accent-soft); }
.study-focus p { margin: 6px 0; line-height: 1.6; }
.study-focus summary { cursor: pointer; color: var(--accent-edge); font-weight: 600; }
.study-focus small { display: block; margin-top: 8px; color: var(--muted); }
</style>
