# Vue 交互回归

在 `code/frontend` 运行 `npm test` 执行 Vitest，`npm run build` 额外检查 TypeScript 与打包。单文件示例为 `npm test -- tests/generated-lesson.test.ts`。

| 交互 | 测试 |
| --- | --- |
| 身份与账户 | [认证 API](auth-api.test.ts) · [登录注册](auth.test.ts) |
| 诊断与旅程 | [读写前测](pretest.test.ts) · [拼音兼容](phonetics.test.ts) · [学习路径](journey.test.ts) |
| 课程与记录 | [正文](generated-lesson.test.ts) · [进度](progress.test.ts) · [正式测验](server-unit.test.ts) |
| 反馈 | [伴学](companion.test.ts) · [变式练习](variant.test.ts) |

组件测试使用测试夹具。真实浏览器、Vite 和 FastAPI 的联动见[根目录端到端测试](../../../tests/e2e/README.md)。
