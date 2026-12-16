"""Real Chromium, Vue and FastAPI with isolated local test data."""

import json
import os
import socket
import subprocess
import sys
from contextlib import ExitStack
from itertools import pairwise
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


def assert_compact_buttons(group):
    expect(group).to_be_visible()
    # Capture one layout snapshot; async heading focus can scroll between browser calls.
    boxes = group.get_by_role("button").evaluate_all(
        "buttons => buttons.map(button => { const r = button.getBoundingClientRect(); "
        "return { x: r.x, y: r.y, width: r.width, height: r.height }; })"
    )
    assert len(boxes) >= 2
    for left, right in pairwise(boxes):
        assert abs(left["y"] - right["y"]) <= 2
        assert 0 <= right["x"] - (left["x"] + left["width"]) <= 12


def drag_owl(page, *, touch=False):
    launcher = page.locator(".companion-launcher")
    before = launcher.bounding_box()
    x, y = before["x"] + before["width"] / 2, before["y"] + before["height"] / 2
    if touch:
        target_x, target_y = page.viewport_size["width"] - 60, page.viewport_size["height"] - 120
        session = page.context.new_cdp_session(page)
        session.send("Input.dispatchTouchEvent", {"type": "touchStart",
                     "touchPoints": [{"x": x, "y": y}]})
        session.send("Input.dispatchTouchEvent", {"type": "touchMove",
                     "touchPoints": [{"x": target_x, "y": target_y}]})
        session.send("Input.dispatchTouchEvent", {"type": "touchEnd", "touchPoints": []})
        session.detach()
    else:
        page.mouse.move(x, y)
        page.mouse.down()
        page.mouse.move(60, 180, steps=8)
        page.mouse.up()
    expect(page.get_by_role("dialog")).to_have_count(0)
    after = launcher.bounding_box()
    assert abs(after["x"] - before["x"]) + abs(after["y"] - before["y"]) > 20
    assert after["x"] >= 0 and after["y"] >= 0
    assert after["x"] + after["width"] <= page.viewport_size["width"]
    assert after["y"] + after["height"] <= page.viewport_size["height"]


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
        "CONTENT_USERNAMES": "classroom_e2e",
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
            "plan_calls = 0\n"
            "def complete(self, prompt, evidence, **kwargs):\n"
            "    global plan_calls\n"
            "    if 'allowed_unit_ids' in prompt:\n"
            "        plan_calls += 1\n"
            "        if plan_calls <= 2: return '{}'\n"
            "        return json.dumps({'summary': '按本课目标和每天时间循序安排学习。', "
            "'unit_reasons': [{'unit_id': u['unit_id'], 'text': '根据本课目标练习。', "
            "'evidence_ids': [evidence['diagnosis']['diagnosis_id']]} for u in evidence['units'] "
            "if not u.get('already_completed')], 'change_reasons': "
            "[{'change_id': c['change_id'], 'text': c['text']} for c in evidence['diff']]})\n"
            "    return json.dumps(lesson_fixture())\n"
            "patch('app.services.lessons.DeepSeekClient.complete', complete).start()\n"
            "class RagModel(Model):\n"
            "    def complete(self, prompt, evidence):\n"
            "        value = super().complete(prompt, evidence)\n"
            "        if evidence['message'] == '和同学吵架后应该怎么道歉？':\n"
            "            return {**value, 'knowledge_points': [], 'source_ids': [], "
            "'text': '可以先冷静下来，再说：刚才我说话太冲了，对不起。我愿意听听你的想法。'}\n"
            "        if evidence['message'] == '把刚才的道歉改成一条短信':\n"
            "            assert any('对不起' in h['assistant_reply'] "
            "for h in evidence['context']['recent_dialogue'])\n"
            "            return {**value, 'knowledge_points': [], 'source_ids': [], "
            "'text': '刚才我语气不好，对不起，等你愿意时我们再聊聊。'}\n"
            "        if evidence['message'] == '把刚才那个例句再解释一下':\n"
            "            assert evidence['context']['recent_dialogue']\n"
            "            prefs = evidence['context']['teaching_preferences']\n"
            "            assert prefs['explanation_language'] == 'en'\n"
            "        return {**value, 'source_ids': "
            "[hit['chunk_id'] for hit in evidence['retrieved_materials']]}\n"
            "app = create_app(companion_repository=MemoryRepository(), "
            "companion_model=RagModel())\n"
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
        vite_script = (
            "import {createServer} from 'vite'; "
            f"await (await createServer({json.dumps(vite_options)})).listen()"
        )
        web = start_server(stack, ["node", "--input-type=module", "-e", vite_script],
                           frontend, env, tmp_path / "frontend.log")
        wait_ready(f"{api_url}/api/v1/learning/curriculum", api)
        wait_ready(url, web)
        playwright = stack.enter_context(sync_playwright())
        browser = playwright.chromium.launch()
        stack.callback(browser.close)
        page = browser.new_page(has_touch=True)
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
        assert_compact_buttons(page.get_by_role("group", name="账号操作"))
        assert_compact_buttons(page.get_by_role("group", name="候选学习安排操作"))
        if generated_lessons:
            retry = page.get_by_role("button", name="重新生成 AI 说明", exact=True)
            expect(retry).to_be_visible()
            expect(page.get_by_text(
                "AI 说明未通过内容或引用校验，可以重试。", exact=True,
            )).to_be_visible()
            expect(page.locator(".plan-explanation")).to_contain_text("一级阅读证据暂不足")
            retry.click()
            expect(page.get_by_text("AI 生成说明", exact=True)).to_be_visible()
            expect(page.get_by_text(
                "按本课目标和每天时间循序安排学习。", exact=True,
            )).to_be_visible()
            page.screenshot(path=str(tmp_path / "compact-plan-desktop.png"))
            page.get_by_role("group", name="账号操作").scroll_into_view_if_needed()
            page.screenshot(path=str(tmp_path / "compact-account-desktop.png"))
            drag_owl(page)
            page.get_by_role("button", name="隐藏 AI 伴学", exact=True).click()
            expect(page.locator(".companion-launcher")).to_have_count(0)
            expect(page.get_by_role("button", name="显示 AI 伴学", exact=True)).to_be_visible()
        page.get_by_role("button", name="接受计划").press("Enter")
        lesson = page.get_by_role("region", name="课程正文")
        if generated_lessons:
            expect(lesson).to_contain_text("AI 生成课程")
            lesson.get_by_text("重新生成正文", exact=True).click()
            lesson.get_by_text("取消", exact=True).click()
            lesson.get_by_text("重新生成正文", exact=True).click()
            lesson.get_by_text("确认生成新版", exact=True).click()
            expect(lesson).to_contain_text("新正文预览")
            lesson.get_by_text("保留原文", exact=True).click()
            expect(lesson).not_to_contain_text("新正文预览")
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
            # Hiding survives the page reload above and can be reversed without opening chat.
            expect(page.get_by_role("button", name="显示 AI 伴学", exact=True)).to_be_visible()
            page.set_viewport_size({"width": 390, "height": 844})
            page.get_by_role("button", name="显示 AI 伴学", exact=True).click()
            drag_owl(page, touch=True)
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
            assistant.get_by_role("button", name="换个例句", exact=True).click()
            expect(assistant.locator(".companion-message-assistant")).to_have_count(2)
            assistant.get_by_text("对话与记忆设置", exact=True).click()
            memory = assistant.locator(".memory-settings")
            memory.get_by_label("跨次使用讲解偏好").check()
            memory.get_by_label("解释语言").select_option("en")
            memory.get_by_label("显示带调拼音").check()
            save_memory = memory.get_by_role("button", name="保存记忆设置", exact=True)
            save_memory.click()
            expect(save_memory).to_be_enabled()
            assert page.request.get(url + "/api/v1/learning/assistant-memory").json()[
                "settings"]["explanation_language"] == "en"
            assistant.get_by_label("向小鸮提问").fill("把刚才那个例句再解释一下")
            assistant.get_by_role("button", name="发送提问", exact=True).click()
            expect(assistant.locator(".companion-message-assistant")).to_have_count(3)
            assistant.get_by_label("向小鸮提问").fill("和同学吵架后应该怎么道歉？")
            assistant.get_by_role("button", name="发送提问", exact=True).click()
            expect(assistant.locator(".companion-message-assistant")).to_have_count(4)
            expect(assistant.locator(".companion-message-assistant").last).to_contain_text("我愿意听听你的想法")
            expect(assistant.locator(".companion-message-assistant").last.locator(
                ".companion-message-author")).not_to_contain_text("帮助级别")
            expect(assistant.locator(".companion-notice")).to_contain_text("本课重点")
            assistant.get_by_label("向小鸮提问").fill("把刚才的道歉改成一条短信")
            assistant.get_by_role("button", name="发送提问", exact=True).click()
            expect(assistant.locator(".companion-message-assistant")).to_have_count(5)
            expect(assistant.locator(".companion-message-assistant").last).to_contain_text("等你愿意时")
            assistant.get_by_role("button", name="开始新话题", exact=True).click()
            expect(assistant.locator(".companion-message-assistant")).to_have_count(0)
            memory.get_by_role("button", name="清除伴学记忆", exact=True).click()
            memory.get_by_role("button", name="确认清除", exact=True).click()
            expect(memory.get_by_text("暂无保存的偏好或会话摘要。", exact=True)).to_be_visible()
            assert page.request.get(url + "/api/v1/learning/assistant-memory").json()[
                "settings"]["generation"] == 1
            assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
            page.screenshot(path=str(tmp_path / "companion-memory-mobile.png"))
            assistant.get_by_role("button", name="收起 AI 伴学", exact=True).click()
        else:
            expect(lesson).to_contain_text("本课正文生成未成功")
        quiz = page.locator(".practice-quiz")
        expect(quiz.locator(".practice-question")).to_have_count(len(answers))
        if not generated_lessons:
            # A wrong answer must affect the next lesson even when the model is offline.
            for i, question in enumerate(quiz.locator(".practice-question").all()):
                question.locator("label.practice-option").nth(1 - i).click()
            quiz.get_by_role("button", name="提交答案").click()
            expect(quiz).to_contain_text("下一步先练「方位词」")
            page.get_by_role("navigation", name="单元底部分页").get_by_text("下一单元").click()
            focus = page.get_by_label("学习重点", exact=True)
            expect(focus).to_contain_text("书店在邮局左边")
            focus.get_by_text("查看提示或示例").click()
            expect(focus).to_contain_text("邮局在书店右边")
            page.get_by_role("button", name="学习画像", exact=True).click()
            expect(page.get_by_text("各方向最近表现")).to_be_visible()
            page.screenshot(path=str(tmp_path / "profile.png"), full_page=True)
            page.get_by_role("button", name="去复习", exact=True).click()
            review = page.locator(".review-page")
            expect(review.locator(".question-list button")).to_have_count(2)
            expect(review.locator(".answers .hit")).to_contain_text("正确答案")
            companion = page.locator(".record-tools .companion-inline")
            companion.click()
            expect(page.get_by_role("dialog")).to_be_visible()
            page.get_by_role("dialog").get_by_role("button", name="收起 AI 伴学").click()
            expect(page.locator(".companion-launcher")).to_have_count(0)
            page.screenshot(path=str(tmp_path / "review.png"), full_page=True)
            review.get_by_role("button", name="下一题").click()
            expect(review.locator(".step")).to_have_text("2 / 2")
            review.get_by_text("查看原课程").click()
            page.get_by_text("← 返回错题").click()
            expect(review.locator(".step")).to_have_text("2 / 2")
            page.set_viewport_size({"width": 390, "height": 844})
            review.get_by_role("button", name="全部错题").click()
            expect(review.locator(".step")).to_have_text("1 / 2")
            assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
            page.screenshot(path=str(tmp_path / "review-mobile.png"), full_page=True)
            page.set_viewport_size({"width": 1280, "height": 800})
            page.get_by_role("button", name="我的学习", exact=True).click()
            expect(page.locator(".companion-launcher")).to_be_visible()
            page.get_by_role("navigation", name="单元底部分页").get_by_text("上一单元").click()
            quiz.get_by_role("button", name="重新练习").click()
        for question, answer in zip(quiz.locator(".practice-question").all(), answers, strict=True):
            option = question.get_by_role("radio").nth(answer)
            option.press("Space")
            expect(option).to_be_checked()
        submit = quiz.get_by_role("button", name="提交答案")
        expect(submit).to_be_enabled()
        submit.press("Enter")
        expect(quiz.locator(".quiz-result")).to_contain_text("100 分")
        if not generated_lessons:
            expect(focus).not_to_contain_text("方位词")
            page.get_by_role("button", name="学习画像", exact=True).click()
            expect(page.get_by_text("读写前测起点")).to_be_visible()
            expect(page.get_by_text("已改对 2 道 · 待复习 0 道")).to_be_visible()
            page.get_by_role("button", name="我的学习", exact=True).click()
        expect(page.get_by_text("本方向已完成 1 / 5 个单元")).to_be_visible()
        page.reload()
        page.get_by_role("button", name="我的学习", exact=True).click()
        expect(page.get_by_text("本方向已完成 1 / 5 个单元")).to_be_visible()
        if generated_lessons:
            expect(page.get_by_role("region", name="课程正文")).to_contain_text(
                "根据前测，本课先辨认地点"
            )
            page.get_by_role("navigation", name="单元底部分页").get_by_role(
                "button", name="下一单元 →", exact=True,
            ).click()
            page.get_by_role("button", name="打开 AI 伴学：小鸮", exact=True).click()
            assistant = page.get_by_role("dialog")
            expect(assistant).to_contain_text("交通路线与换乘")
            expect(assistant.locator(".companion-message-assistant")).to_have_count(0)
            assistant.get_by_role("button", name="换个例句", exact=True).click()
            expect(assistant.locator(".companion-message-assistant")).to_have_count(1)
            assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
            assistant.get_by_role("button", name="隐藏伴学悬浮形象", exact=True).click()
            page.get_by_role("button", name="学习方向", exact=True).click()
            page.get_by_role("button", name="生成安排", exact=True).click()
            expect(page.get_by_text("这个方向已有课程")).to_be_visible()
            page.get_by_role("button", name="预览新安排", exact=True).click()
            expect(page.get_by_role("group", name="候选学习安排操作")).to_be_visible()
            assert_compact_buttons(page.get_by_role("group", name="候选学习安排操作"))
            assert_compact_buttons(page.get_by_role("group", name="账号操作"))
            assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
            page.screenshot(path=str(tmp_path / "compact-plan-mobile.png"), full_page=True)
            page.get_by_role("button", name="取消", exact=True).click()
            page.get_by_role("button", name="我的课程", exact=True).click()
            library = page.get_by_role("region", name="我的课程")
            travel = library.locator("article.course").filter(has_text="旅游出行")
            expect(travel).to_contain_text("交通路线与换乘")
            travel.locator("summary").click()
            expect(travel).to_contain_text("最近小测 100 分")
            travel.get_by_role("button", name="回看当前正文", exact=False).first.click()
            expect(library).to_contain_text("根据前测，本课先辨认地点")
            library.get_by_text("← 返回我的课程").click()
            travel.locator("summary").click()
            travel.get_by_role("button", name="回看其他版本").click()
            library.get_by_text("使用这版正文", exact=True).click()
            library.get_by_text("确认切换正文", exact=True).click()
            expect(library).to_contain_text("正文版本已切换")
            travel.locator("summary").click()
            expect(travel.get_by_role("button", name="回看其他版本")).to_contain_text("100 分")
            assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
            campus = library.locator("article.course").filter(has_text="校园交流")
            campus.get_by_role("button", name="创建课程").click()
            page.get_by_role("button", name="生成安排", exact=True).click()
            page.get_by_role("button", name="接受计划", exact=True).click()
            page.get_by_role("button", name="确认切换", exact=True).click()
            expect(page.locator(".unit-page-heading")).to_contain_text("校园地点与路线")
            page.get_by_role("button", name="我的课程", exact=True).click()
            page.once("dialog", lambda dialog: dialog.accept())
            travel.get_by_role("button", name="恢复这版课程").click()
            expect(page.locator(".unit-page-heading")).to_contain_text("交通路线与换乘")
            expect(page.get_by_text("本方向已完成 1 / 5 个单元")).to_be_visible()
            page.reload()
            page.get_by_role("button", name="我的学习", exact=True).click()
            expect(page.locator(".unit-page-heading")).to_contain_text("交通路线与换乘")
