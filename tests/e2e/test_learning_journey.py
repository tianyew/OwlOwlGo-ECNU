"""Real Chromium, Vue and FastAPI with isolated local test data."""

import json
import os
import socket
import subprocess
import sys
from contextlib import ExitStack
from pathlib import Path
from time import monotonic, sleep
from urllib.error import URLError
from urllib.request import urlopen

import pytest
from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[2]


def wait_ready(url, process):
    deadline = monotonic() + 30
    while monotonic() < deadline:
        assert process.poll() is None, f"Server exited before {url} became ready"
        try:
            with urlopen(url, timeout=1) as response:
                if response.status == 200:
                    return
        except (URLError, TimeoutError):
            sleep(0.2)
    raise AssertionError(f"Server did not become ready: {url}")


def start_server(stack, command, cwd, env, log_path):
    log = stack.enter_context(log_path.open("w", encoding="utf-8"))
    process = subprocess.Popen(command, cwd=cwd, env=env, stdout=log, stderr=subprocess.STDOUT)

    def stop():
        if process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()

    stack.callback(stop)
    return process


@pytest.mark.parametrize("generated_lessons", [False, True])
def test_registration_pretest_plan_and_unit_completion(tmp_path, generated_lessons):
    with socket.socket() as api_socket, socket.socket() as web_socket:
        api_socket.bind(("127.0.0.1", 0))
        web_socket.bind(("127.0.0.1", 0))
        api_port = api_socket.getsockname()[1]
        web_port = web_socket.getsockname()[1]
    api_url = f"http://127.0.0.1:{api_port}"
    url = f"http://127.0.0.1:{web_port}"
    backend = ROOT / "code/backend"
    frontend = ROOT / "code/frontend"
    env = os.environ | {
        "OWL_ACCOUNT_BACKEND": "json", "OWL_ACCOUNT_FILE": str(tmp_path / "accounts.json"),
        "OWL_LEARNING_FILE": str(tmp_path / "learning.json"),
        "OWL_LOG_FILE": str(tmp_path / "app.log"), "OWL_SECURE_COOKIES": "false",
        "OWL_SEED_DEMO_ACCOUNT": "false", "RAG_ENABLED": "false", "DEEPSEEK_API_KEY": "",
        "OWL_LOCAL_POSTTEST_BANK": "", "MONGODB_URI": "",
    }
    catalog = json.loads((backend / "app/domain/content/curriculum.json").read_text("utf-8"))
    answers = [q["answer"] for q in catalog["topics"][0]["units"][0]["quiz"]]
    entrypoint = "app.main:app"
    if generated_lessons:
        # A test-only provider fixture; real Vue, HTTP, auth and lesson persistence paths.
        (tmp_path / "lesson_e2e_app.py").write_text(
            "import json\nfrom unittest.mock import patch\n"
            "from app.main import create_app\n"
            "from tests.integration.test_lessons import lesson_fixture\n"
            "from tests.integration.test_companion import Model, MemoryRepository\n"
            "from tests.integration.test_companion_rag import material\n"
            "from app.schemas.retrieval import RetrievalResult\n"
            "patch('app.services.lessons.DeepSeekClient.complete', "
            "return_value=json.dumps(lesson_fixture())).start()\n"
            "class RagModel(Model):\n"
            "    def complete(self, prompt, evidence):\n"
            "        return {**super().complete(prompt, evidence), 'source_ids': "
            "[hit['chunk_id'] for hit in evidence['retrieved_materials']]}\n"
            "app = create_app(companion_repository=MemoryRepository(), companion_model=RagModel())\n"
            "from unittest.mock import Mock\n"
            "app.state.companion.retrieval = Mock()\n"
            "app.state.companion.retrieval.search.return_value = RetrievalResult("
            "hits=[material()], embedding_key='e2e-embedding-v1')\n",
            encoding="utf-8",
        )
        env["PYTHONPATH"] = str(tmp_path) + os.pathsep + str(backend)
        entrypoint = "lesson_e2e_app:app"
    with ExitStack() as stack:
        api = start_server(stack, [sys.executable, "-m", "uvicorn", entrypoint,
                           "--host", "127.0.0.1", "--port", str(api_port)], backend, env,
                           tmp_path / "backend.log")
        vite_options = {"server": {"host": "127.0.0.1", "port": web_port, "strictPort": True,
                                    "proxy": {"/api": {"target": api_url}}}}
        vite_script = f"import {{createServer}} from 'vite'; await (await createServer({json.dumps(vite_options)})).listen()"
        web = start_server(stack, ["node", "--input-type=module", "-e", vite_script],
                           frontend, env, tmp_path / "frontend.log")
        wait_ready(f"{api_url}/api/v1/learning/curriculum", api)
        wait_ready(url, web)
        playwright = stack.enter_context(sync_playwright())
        browser = playwright.chromium.launch()
        stack.callback(browser.close)
        page = browser.new_page()
        page.set_default_timeout(10000)
        page.goto(url)
        page.get_by_role("button", name="没有账号？去注册").click()
        page.get_by_label("昵称").fill("课堂验收")
        page.get_by_label("账号").fill("classroom_e2e")
        page.get_by_label("密码", exact=True).fill("classroom-test-password")
        page.get_by_label("确认密码").fill("classroom-test-password")
        page.get_by_role("button", name="注册并登录").click()
        page.get_by_role("button", name="我的学习", exact=True).click()
        page.get_by_role("button", name="开始前测").click()
        skip = page.get_by_role("button", name="暂不会，跳过本题")
        next_question = page.get_by_role("button", name="下一题", exact=True)
        for _ in range(30):
            skip.click()
            if not next_question.is_visible():
                break
            next_question.click()
        page.get_by_role("button", name="提交前测").click()
        page.get_by_role("button", name="选择学习方向").click()
        page.locator('[data-topic="travel"]').click()
        page.get_by_label("学习目标").fill("学会旅游问路")
        page.get_by_label("每天分钟").fill("30")
        page.get_by_role("button", name="生成安排").press("Enter")
        page.get_by_role("button", name="接受计划").press("Enter")
        lesson = page.get_by_role("region", name="课程正文")
        if generated_lessons:
            expect(lesson).to_contain_text("AI 生成课程")
            # Reproduce an untouched post-test draft retained while returning to a lesson.
            saved = page.request.get(url + "/api/v1/learning/progress").json()
            saved["state"]["drafts"]["post-travel"] = {
                "content_version": 1, "current": 1, "answers": [],
            }
            update = page.request.put(url + "/api/v1/learning/progress", data={
                "state": saved["state"], "revision": saved["revision"],
            })
            assert update.status == 200
            page.reload()
            page.get_by_role("button", name="我的学习", exact=True).click()
            expect(lesson).to_contain_text("AI 生成课程")
            expect(lesson).to_contain_text("根据前测，本课先辨认地点")
            page.set_viewport_size({"width": 390, "height": 844})
            lesson.scroll_into_view_if_needed()
            page.screenshot(path=str(tmp_path / "generated-lesson-mobile.png"))
            assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
            page.get_by_role("button", name="打开 AI 伴学：小鸮", exact=True).click()
            assistant = page.get_by_role("dialog")
            assistant.get_by_role("button", name="讲讲本课句型", exact=True).click()
            expect(assistant).to_contain_text("参考资料 · 1 条")
            assistant.get_by_text("参考资料 · 1 条").click()
            expect(assistant.get_by_text("礼貌问路教学说明", exact=True)).to_be_visible()
            page.screenshot(path=str(tmp_path / "companion-rag-mobile.png"))
            assistant.get_by_role("button", name="收起 AI 伴学", exact=True).click()
        else:
            expect(lesson).to_contain_text("本课正文生成未成功")
        quiz = page.locator(".practice-quiz")
        expect(quiz.locator(".practice-question")).to_have_count(len(answers))
        for question, answer in zip(quiz.locator(".practice-question").all(), answers, strict=True):
            option = question.get_by_role("radio").nth(answer)
            option.press("Space")
            expect(option).to_be_checked()
        submit = quiz.get_by_role("button", name="提交答案")
        expect(submit).to_be_enabled()
        submit.press("Enter")
        expect(quiz.locator(".quiz-result")).to_contain_text("100 分")
        expect(page.get_by_text("本方向已完成 1 / 5 个单元")).to_be_visible()
        page.reload()
        page.get_by_role("button", name="我的学习", exact=True).click()
        expect(page.get_by_text("本方向已完成 1 / 5 个单元")).to_be_visible()
        if generated_lessons:
            expect(page.get_by_role("region", name="课程正文")).to_contain_text("根据前测，本课先辨认地点")
