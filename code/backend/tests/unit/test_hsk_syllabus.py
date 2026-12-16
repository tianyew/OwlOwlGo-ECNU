import json
from unittest.mock import Mock

import pytest

from app.db.repositories.knowledge import DocumentConflict
from scripts.hsk_syllabus import (
    Syllabus,
    document,
    level_of,
    load_documents,
    table_rows,
    validated,
    vocab_rows,
    word_of,
)


def test_expands_spans_without_losing_empty_columns():
    table = (
        '<table><tr><td rowspan="2">基本信息</td><td>家庭</td><td>成员</td></tr>'
        '<tr><td colspan="2">姓名</td></tr></table>'
    )
    assert list(table_rows(table)) == [["基本信息", "家庭", "成员"], ["基本信息", "姓名", ""]]


def test_glued_words_keep_secondary_levels_and_reject_missing_level():
    text = "序号 等级 词语 拼音 词性1 1 爱 ài 动2 1 八 bā 数44 1（4） 对 duì 形440 疼 téng 形"
    assert [word_of(row) for row in vocab_rows(text)] == [
        ("1", "1", "爱"),
        ("2", "1", "八"),
        ("44", "1", "对"),
        None,
    ]


def test_grouped_levels_and_wrong_edition():
    assert level_of("HSK（七一九級）任务") == "7-9"
    assert level_of("HSK（一级）～（二级）书写字") == "1-2"
    with pytest.raises(ValueError, match="406"):
        Syllabus([])


def example(level="1", public=False):
    chunks = [f"【HSK {level}级｜任务｜PDF 第5页】\n介绍自己"]
    return json.dumps(document("task", level, chunks, 1, "测试许可", public))


def test_no_extrapolated_difficulty_or_implicit_publication():
    doc, _, _ = next(iter(validated([example("7-9")]).values()))
    assert doc.difficulty is None
    assert "hsk_level_7-9" in doc.knowledge_point_ids
    assert (doc.review_status, doc.visibility) == ("draft", "internal")
    with pytest.raises(ValueError, match="重复"):
        validated([example(), example()])
    with pytest.raises(ValueError, match="片段"):
        validated([json.dumps({**json.loads(example()), "chunks": ["invalid"]})])


def test_import_requires_explicit_flags_and_checks_conflicts_before_embedding():
    records = validated([example(public=True), example("2", public=True)])
    repo = Mock()
    embedder = Mock()
    repo.db.rag_documents.find_one.return_value = None
    with pytest.raises(ValueError, match="公开"):
        load_documents(records, repo, embedder, True, False)
    load_documents(records, repo, embedder, False, True)
    repo.db.rag_documents.find_one.side_effect = [
        None,
        {"content_version": 1, "fingerprint": "old"},
    ]
    with pytest.raises(DocumentConflict):
        load_documents(records, repo, embedder, True, True)
    embedder.embed.assert_not_called()
    repo.replace.assert_not_called()


def test_import_preserves_prepared_chunks_and_skips_identical_documents():
    records = validated([example()])
    doc, chunks, fingerprint = next(iter(records.values()))
    repo = Mock()
    embedder = Mock(key="model")
    repo.db.rag_documents.find_one.side_effect = [
        None,
        {"content_version": 1, "fingerprint": fingerprint, "embedding_key": "model"},
    ]
    repo.replace.return_value = ["id"]
    for _ in range(2):
        load_documents(records, repo, embedder, True, False)
    embedder.embed.assert_called_once_with(chunks)
    repo.replace.assert_called_once_with(
        doc, fingerprint, "model", chunks, embedder.embed.return_value
    )
