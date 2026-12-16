"""Atomic submissions, derived progress and replayable learner evidence."""

import json
from copy import deepcopy
from datetime import UTC, datetime
from uuid import uuid4

from app.db.json_store import JsonFileStore
from app.domain.content.catalog import (
    CONTENT_VERSION,
    TOPIC_IDS,
    get_quiz,
    grade,
    grade_quiz,
    validate_answers,
)
from app.domain.learner.evidence import fingerprint
from app.domain.learner.pretest import grade as grade_pretest
from app.domain.learner.pretest import new_blueprint, public_attempt, public_report, validate_draft
from app.domain.learner.profile import formal_records, latest_by_source
from app.domain.learner.study_focus import learning_profile
from app.integrations.llm.prompts.assessment import PROMPT_VERSION
from app.schemas.learning import LearningState


class ProgressConflict(Exception):
    pass


class UnitSubmissionConflict(Exception):
    pass


def latest_results(record):
    results = {}
    for result in record.get("submissions", {}).values():
        if result["kind"] == "assessment" and result.get("epoch", 0) != record["assessment_epoch"]:
            continue
        results[result["quiz_id"]] = result
    return results


def current_pretest(record):
    return record.get("pretests", {}).get(record.get("pretest_id"))


def pretest_result(record):
    attempt = current_pretest(record)
    return attempt["result"] if attempt else None


def analysis_source(record):
    assessment = latest_results(record).get("assessment", {})
    identity = f"{assessment.get('submission_id')}:{record['assessment_epoch']}"
    return f"{identity}:{fingerprint(record['state'], PROMPT_VERSION)}"


def _migrate_assessment_draft(state, quiz):
    questions = get_quiz("assessment")["questions"]
    current = quiz.get("current", 0)
    if type(current) is not int or not 0 <= current < len(questions):
        return
    choices = {
        q["id"]: answer for q, answer in zip(questions, quiz.get("answers", []), strict=False)
    }
    if quiz.get("selected") is not None:
        choices[questions[current]["id"]] = quiz["selected"]
    try:
        validate_answers("assessment", choices, complete=False)
    except ValueError:
        return
    state.setdefault("drafts", {}).setdefault(
        "assessment",
        {
            "content_version": 1,
            "current": current,
            "answers": [
                {"question_id": key, "selected_index": value} for key, value in choices.items()
            ],
        },
    )


def _migrate_assessment_result(record, quiz):
    questions = get_quiz("assessment")["questions"]
    answers = quiz.get("answers", [])
    if len(answers) != len(questions):
        return
    try:
        result = grade(
            "assessment", {q["id"]: answer for q, answer in zip(questions, answers, strict=True)},
        )
    except ValueError:
        return
    result.update(
        submission_id="legacy-assessment", epoch=0,
        created_at=record.get("updated_at"), provenance="legacy_answers",
    )
    record["submissions"]["legacy-assessment"] = result


def _validate_submission_replay(old, result, epoch):
    if any(old.get(key) != value for key, value in result.items()):
        raise UnitSubmissionConflict("同一次提交不能更改测验或答案，请重新练习。")
    if result["kind"] == "assessment" and old["epoch"] != epoch:
        raise UnitSubmissionConflict("这次前测已结束，请重新加载测验。")


def _validate_submission_context(record, result):
    active = latest_results(record)
    diagnosed = "assessment" in active or pretest_result(record) is not None
    if result["kind"] == "assessment":
        if diagnosed or current_pretest(record):
            raise ValueError("本次前测已经提交，请使用重新测评入口开始新一轮。")
    elif not diagnosed or record["state"]["topic"] != result["topic"]:
        raise ValueError("请先完成前测并确认当前测验对应的学习方向。")


class LearningRepository:
    """Shared grading and history rules; adapters own the atomic storage boundary."""
    atomic_quiz_submission = False

    @staticmethod
    def migrate(record):
        if record.get("authority_version") == 2:
            return
        state = record["state"]
        record["legacy_progress"] = deepcopy(state)
        record["authority_version"] = 2
        record["assessment_epoch"] = 0
        submissions = record.setdefault("submissions", {})
        quiz = state.get("quiz", {})
        if state.get("content_version") == 1:
            if quiz.get("stage") == "quiz":
                _migrate_assessment_draft(state, quiz)
            elif quiz.get("stage") == "result":
                _migrate_assessment_result(record, quiz)
        for submission_id, old in record.pop("unit_submissions", {}).items():
            if old.get("content_version") != CONTENT_VERSION:
                continue
            result = grade(
                "unit-travel-0",
                {item["question_id"]: item["selected_index"] for item in old["items"]},
            )
            result.update(
                submission_id=submission_id,
                epoch=0,
                created_at=old["created_at"],
                provenance="pilot",
            )
            submissions[submission_id] = result

    @staticmethod
    def normalize(record):
        state = record["state"]
        results = latest_results(record)
        completed = {topic: set() for topic in TOPIC_IDS}
        for result in record["submissions"].values():
            if result["kind"] == "unit" and result["passed"]:
                completed[result["topic"]].add(result["unit_index"])
        state["completed"] = {topic: sorted(indices) for topic, indices in completed.items()}
        state["checks"] = {}
        state["posttests"] = {}
        state.setdefault("drafts", {})
        assessment = results.get("assessment")
        if assessment:
            answers = [item["selected_index"] for item in assessment["items"]]
            state["quiz"] = {
                "stage": "result",
                "current": 7,
                "selected": answers[-1],
                "submitted": True,
                "answers": answers,
            }
        else:
            state["quiz"] = LearningState().quiz.model_dump()
            if not pretest_result(record):
                state.update(stage="assessment", topic=None, onboarding_complete=False)
            record["analysis"] = None
        for result in results.values():
            attempt = {
                "answers": [item["selected_index"] for item in result["items"]],
                "submitted": True,
            }
            if result["kind"] == "unit":
                state["checks"][f"{result['topic']}:{result['unit_index']}"] = attempt
            elif result["kind"] == "posttest":
                state["posttests"][result["topic"]] = attempt
        return record

    @staticmethod
    def empty():
        return {
            "authority_version": 2,
            "assessment_epoch": 0,
            "submissions": {},
            "revision": 0,
            "state": LearningState().model_dump(),
            "updated_at": None,
            "analysis": None,
        }

    def get(self, user_id):
        raise NotImplementedError

    def _update(self, user_id, operation):
        raise NotImplementedError

    @staticmethod
    def review_source(record, submission_id, source):
        latest = latest_by_source(formal_records(record["submissions"])).get(source)
        if not latest or latest[0]["submission_id"] != submission_id or latest[1]["is_correct"]:
            return None
        return latest

    def save_variant(self, user_id, variant):
        def update(record):
            if not self.review_source(
                record, variant["submission_id"], variant["source_question_id"]
            ):
                return None
            return record.setdefault("variants", {}).setdefault(variant["id"], variant)

        return self._update(user_id, update)

    def answer_variant(self, user_id, variant_id, index):
        def update(record):
            variant = record.get("variants", {}).get(variant_id)
            if variant is None:
                return None
            result = variant.get("result")
            if result is not None:
                if result["selected_index"] != index:
                    raise UnitSubmissionConflict("这道变式题已作答，不能修改第一次答案。")
            else:
                if not self.review_source(
                    record, variant["submission_id"], variant["source_question_id"]
                ):
                    raise UnitSubmissionConflict("原题作答已经更新，请刷新错题列表。")
                variant["result"] = {
                    "selected_index": index,
                    "correct_index": variant["answer"],
                    "is_correct": index == variant["answer"],
                    "explanation": variant["explanation"],
                    "answered_at": datetime.now(UTC).isoformat(),
                }
            return variant, self.without_unit_history(record)["profile"]

        return self._update(user_id, update)

    def save(self, user_id, state, revision):
        def update(record):
            if record["revision"] != revision:
                raise ProgressConflict
            record.update({
                "revision": revision + 1,
                "state": deepcopy(state),
                "updated_at": datetime.now(UTC).isoformat(),
            })
            self.normalize(record)
            return record

        return self._update(user_id, update)

    def submit_quiz(
        self, user_id, quiz_id, submission_id, version, answers, revision, quiz_snapshot=None,
        lesson_id=None,
    ):
        expected = (quiz_snapshot or {}).get("content_version", CONTENT_VERSION)
        if version != expected:
            raise UnitSubmissionConflict("题目版本已更新，请重新加载测验。")
        graded = grade_quiz(quiz_snapshot, answers) if quiz_snapshot else grade(quiz_id, answers)
        if quiz_snapshot and quiz_snapshot.get("lesson_id"):
            graded.update(
                lesson_id=lesson_id, attempt_id=quiz_snapshot["attempt_id"],
                question_source=quiz_snapshot["question_source"],
            )

        def update(record):
            result = deepcopy(graded)
            submissions = record["submissions"]
            if submission_id in submissions:
                old = submissions[submission_id]
                _validate_submission_replay(old, result, record["assessment_epoch"])
                return {"result": old, "progress": record}
            if record["revision"] != revision:
                raise ProgressConflict
            state = record["state"]
            _validate_submission_context(record, result)
            if lesson_id:
                result["lesson_id"] = lesson_id
            result.update(
                submission_id=submission_id,
                epoch=record["assessment_epoch"],
                created_at=datetime.now(UTC).isoformat(),
                provenance="server",
            )
            previous_fingerprint = fingerprint(state, PROMPT_VERSION)
            submissions[submission_id] = result
            state["drafts"].pop(quiz_id, None)
            self.normalize(record)
            if fingerprint(state, PROMPT_VERSION) != previous_fingerprint:
                record["analysis"] = None
            record["revision"] += 1
            record["updated_at"] = result["created_at"]
            return {"result": result, "progress": record}

        return self._update(user_id, update)

    def submit_unit(self, user_id, submission_id, version, answers, revision):
        return self.submit_quiz(user_id, "unit-travel-0", submission_id, version, answers, revision)

    def reset_assessment(self, user_id, revision):
        def update(record):
            if record["revision"] != revision:
                raise ProgressConflict
            record["assessment_epoch"] += 1
            attempt_id = record.pop("pretest_id", None)
            if attempt_id and record["pretests"][attempt_id]["result"] is None:
                del record["pretests"][attempt_id]
            record["state"]["drafts"].pop("assessment", None)
            record["analysis"] = None
            self.normalize(record)
            record["revision"] += 1
            record["updated_at"] = datetime.now(UTC).isoformat()
            return record

        return self._update(user_id, update)

    def public_progress(self, user_id):
        return self.without_unit_history(self.get(user_id))

    @staticmethod
    def without_unit_history(record):
        results = latest_results(record)
        completed = record["state"]["completed"]
        attempt = current_pretest(record)
        summary = None
        if attempt:
            result = attempt["result"]
            summary = {
                "id": attempt["id"],
                "answered": len(attempt["answers"]),
                "total": len(attempt["blueprint"]["questions"]),
                "completed": result is not None,
                "reading_level": result["reading"]["level"] if result else None,
            }
        return deepcopy(
            {
                **{key: record[key] for key in ("revision", "state", "updated_at", "analysis")},
                "results": results,
                "pretest": summary,
                "profile": learning_profile(
                    record["submissions"], pretest_result(record), record.get("variants")
                ),
                "topic_completion": {
                    topic: len(completed.get(topic, [])) == 5
                    and any(
                        result["kind"] == "posttest"
                        and result["topic"] == topic
                        and result["passed"]
                        for result in record["submissions"].values()
                    )
                    for topic in TOPIC_IDS
                },
            }
        )

    def start_pretest(self, user_id):
        def update(record):
            attempt = current_pretest(record)
            if attempt:
                return public_attempt(attempt)
            if "assessment" in latest_results(record):
                raise UnitSubmissionConflict("请从已完成的前测报告开始重新测评。")
            attempt = {
                "id": str(uuid4()),
                "blueprint": new_blueprint(),
                "revision": 0,
                "current": 0,
                "answers": {},
                "result": None,
            }
            record.setdefault("pretests", {})[attempt["id"]] = attempt
            record["pretest_id"] = attempt["id"]
            return public_attempt(attempt)

        return self._update(user_id, update)

    @staticmethod
    def require_pretest(record, attempt_id):
        attempt = current_pretest(record)
        if attempt is None or attempt["id"] != attempt_id:
            raise KeyError("当前前测试卷不存在。")
        return attempt

    def save_pretest(self, user_id, attempt_id, revision, current, answers):
        def update(record):
            attempt = self.require_pretest(record, attempt_id)
            if attempt["result"] is not None:
                raise UnitSubmissionConflict("试卷已提交，请查看诊断报告。")
            validate_draft(attempt["blueprint"]["questions"], current, answers)
            if attempt["current"] == current and attempt["answers"] == answers:
                if revision in (attempt["revision"], attempt["revision"] - 1):
                    return public_attempt(attempt)
            if attempt["revision"] != revision:
                raise ProgressConflict("另一页面更新了答题草稿，请重新加载。")
            attempt.update(current=current, answers=answers, revision=revision + 1)
            return public_attempt(attempt)

        return self._update(user_id, update)

    def submit_pretest(self, user_id, attempt_id, revision):
        def update(record):
            attempt = self.require_pretest(record, attempt_id)
            if attempt["revision"] != revision:
                raise ProgressConflict("答题进度已变化，请重新加载并检查作答。")
            if attempt["result"] is None:
                questions = attempt["blueprint"]["questions"]
                if len(attempt["answers"]) != len(questions):
                    raise ValueError("请作答或明确跳过每道题，再提交。")
                result = grade_pretest(attempt["blueprint"], attempt["answers"])
                now = datetime.now(UTC).isoformat()
                result.update(id=attempt_id, created_at=now)
                attempt["result"] = result
                record["revision"] += 1
                record["updated_at"] = now
                self.normalize(record)
            return {
                "attempt": public_attempt(attempt),
                "progress": self.without_unit_history(record),
            }

        return self._update(user_id, update)

    def pretest_history(self, user_id):
        record = self.get(user_id)
        entries = [
            {key: result[key] for key in ("id", "created_at", "version", "scope")}
            for attempt in record.get("pretests", {}).values()
            if (result := attempt["result"])
        ]
        entries.extend(
            {
                "id": result["submission_id"],
                "created_at": result["created_at"],
                "version": "phonetics-original",
                "scope": "拼音与声调文字辨识",
            }
            for result in record["submissions"].values()
            if result["kind"] == "assessment"
        )
        return sorted(entries, key=lambda item: item["created_at"] or "", reverse=True)

    def get_pretest_report(self, user_id, attempt_id):
        record = self.get(user_id)
        attempt = record.get("pretests", {}).get(attempt_id)
        if attempt and attempt["result"] is not None:
            return {"result": public_report(attempt["result"]), "legacy": None}
        legacy = record["submissions"].get(attempt_id)
        if legacy and legacy["kind"] == "assessment":
            return {"result": None, "legacy": legacy}
        raise KeyError("前测报告不存在。")

    def save_pretest_feedback(self, user_id, attempt_id, feedback):
        def update(record):
            attempt = current_pretest(record)
            if not attempt or attempt["id"] != attempt_id or attempt["result"] is None:
                raise ProgressConflict("这份测评已经归档，请从历次前测查看。")
            result = attempt["result"]
            if result["feedback"] is None:
                result["feedback"] = feedback
            return result

        return self._update(user_id, update)

    def claim_diagnosis(self, user_id, attempt_id):
        """Reserve one model call, without holding a transaction during inference."""
        def update(record):
            attempt = self.require_pretest(record, attempt_id)
            report = attempt["result"]
            if report is None:
                raise ProgressConflict("请先提交前测。")
            if report.get("diagnosis"):
                return report, None
            now = datetime.now(UTC).timestamp()
            if attempt.get("diagnosis_job", {}).get("expires", 0) > now:
                raise ProgressConflict("综合诊断正在生成，请稍后再查看。")
            token = str(uuid4())
            attempt["diagnosis_job"] = {"token": token, "expires": now + 180}
            return report, token

        return self._update(user_id, update)

    def finish_diagnosis(self, user_id, attempt_id, token, diagnosis):
        def update(record):
            attempt = self.require_pretest(record, attempt_id)
            if attempt.get("diagnosis_job", {}).get("token") != token:
                raise ProgressConflict("诊断请求已更新，请重新打开报告。")
            del attempt["diagnosis_job"]
            if diagnosis is not None:
                attempt["result"]["diagnosis"] = diagnosis
            return attempt["result"]

        return self._update(user_id, update)

    def save_analysis(self, user_id, source, analysis):
        def update(record):
            if "assessment" not in latest_results(record) or analysis_source(record) != source:
                raise ProgressConflict
            record["analysis"] = analysis
            return analysis

        return self._update(user_id, update)



class JsonLearningRepository(LearningRepository, JsonFileStore):
    """Legacy file adapter, retained for offline fixtures and explicit data import."""

    def _read(self):
        if not self.path.exists():
            return {"schema_version": 1, "progress": {}}
        data = json.loads(self.path.read_text(encoding="utf-8"))
        if data.get("schema_version") != 1 or not isinstance(data.get("progress"), dict):
            raise ValueError("Invalid learning file")
        for record in data["progress"].values():
            state = record["state"]
            state.setdefault("onboarding_complete", state.get("stage") == "plan")
            self.migrate(record)
            self.normalize(record)
            if (
                record.get("analysis")
                and record["analysis"].get("prompt_version") != PROMPT_VERSION
            ):
                record["analysis"] = None
        return data

    def get(self, user_id):
        with self.lock:
            return self._read()["progress"].get(user_id, self.normalize(self.empty()))

    def _update(self, user_id, operation):
        with self.lock:
            data = self._read()
            record = data["progress"].get(user_id, self.normalize(self.empty()))
            result = operation(record)
            data["progress"][user_id] = record
            self._write(data)
            return result
