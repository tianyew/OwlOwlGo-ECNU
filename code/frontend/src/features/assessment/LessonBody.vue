<script setup lang="ts">
import { computed } from 'vue';
import type { GeneratedLesson } from '../../shared/api/lessons';
import AppIcon from '../../shared/components/AppIcon.vue';
const props = defineProps<{ lesson: GeneratedLesson }>();
const content = computed(() => props.lesson.content);
const pages = computed(() => [...new Set(props.lesson.retrieval?.sources.map(s => s.page))]);
</script>

<template>
  <div v-if="content" class="lesson-body">
      <p class="muted">AI 生成课程 · {{ lesson.model }} · {{ lesson.generated_at ? new Date(lesson.generated_at).toLocaleString() : '' }} · 已保存</p>
      <p>{{ content.overview }}</p>
      <details v-if="pages.length" class="lesson-references">
        <summary><AppIcon name="book" /> 备课参考 · HSK {{ lesson.retrieval?.difficulty }} 级大纲</summary>
        <p>《中文水平考试（HSK）考试大纲》 · 2025 年 11 月版</p>
        <ul><li v-for="page in pages" :key="page">{{ page }}</li></ul>
      </details>
      <p v-else-if="lesson.retrieval?.status === 'unavailable'" class="muted">备课时知识库暂不可用，本课依据单元大纲生成。</p>
      <h3>这一课，你可以做到</h3><p>{{ lesson.goal }}</p>
      <h3>词汇与拼音</h3>
      <dl class="lesson-vocabulary"><div v-for="word in content.vocabulary" :key="word.word"><dt><strong>{{ word.word }}</strong> <span lang="zh-Latn">{{ word.pinyin }}</span></dt><dd>{{ word.meaning }}</dd></div></dl>
      <div class="lesson-note"><h3>核心句型</h3><p>{{ content.grammar.explanation }}</p>
        <div v-for="example in content.grammar.examples" :key="example.text" class="bilingual-block"><p>{{ example.text }}</p><p class="muted" lang="zh-Latn">{{ example.pinyin }}</p><p lang="en">{{ example.translation }}</p></div>
      </div>
      <h3>读一段本课短文</h3><div class="bilingual-block"><p>{{ content.passage.text }}</p><p class="muted" lang="zh-Latn">{{ content.passage.pinyin }}</p><p lang="en">{{ content.passage.translation }}</p></div>
      <h3>走进真实情境</h3><div class="generated-dialogue"><div v-for="(line, index) in content.dialogue" :key="index" class="bilingual-block"><p><strong>{{ line.speaker }}：</strong>{{ line.text }}</p><p class="muted" lang="zh-Latn">{{ line.pinyin }}</p><p lang="en">{{ line.translation }}</p></div></div>
      <h3>从理解到运用</h3><p class="muted">以下为自练，参考答案展开后可核对，不计正式成绩。</p>
      <ol class="practice-tasks"><li v-for="(exercise, index) in content.exercises" :key="index"><p>{{ exercise.instruction }}</p><details><summary>查看参考答案与解析</summary><p>{{ exercise.reference_answer }}</p><p>{{ exercise.explanation }}</p></details></li></ol>
      <h3>学完自查</h3><ul><li v-for="item in content.self_check" :key="item">{{ item }}</li></ul>
  </div>
</template>

<style scoped>
.lesson-body { overflow-wrap: anywhere; }
.lesson-references { background: #eef6ff; color: #254b71; border-radius: 14px; padding: 12px 16px; font-size: .92rem; }
.lesson-references summary { cursor: pointer; font-weight: 650; }
.lesson-references svg { width: 18px; height: 18px; vertical-align: middle; }
.lesson-references ul { padding-left: 1em; margin-bottom: 0; }
.lesson-vocabulary { display: grid; grid-template-columns: repeat(auto-fit, minmax(180px, 1fr)); gap: 1rem; }
.lesson-vocabulary dd { margin: .4rem 0 0; }
.bilingual-block { margin: 1rem 0; }
.bilingual-block p { margin: .35rem 0; white-space: pre-line; }
.generated-dialogue .bilingual-block { padding: 1rem; border: 1px solid #dce5ef; border-radius: 16px; background: #f7f9fc; }
.practice-tasks details { margin-bottom: 1rem; }
</style>
