"""FastAPI application entry point."""

import logging
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from pathlib import Path
from threading import Event, Thread
from time import perf_counter
from uuid import uuid4

from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pymongo.errors import PyMongoError
from sqlalchemy.exc import SQLAlchemyError

from app.api.router import router
from app.core.config import Settings
from app.core.errors import ApiError, api_error_response
from app.core.logging import configure_logging, request_route
from app.core.security import hash_password
from app.db.mongo import ensure_content_indexes, mongo_client, open_content_db
from app.db.repositories.accounts import (
    AccountStorageUnavailable,
    DuplicateUsername,
    JsonAccountRepository,
)
from app.db.repositories.companion import (
    MongoCompanionRepository,
    UnavailableCompanionRepository,
)
from app.db.repositories.content_imports import ImportRepository
from app.db.repositories.knowledge import PostgresKnowledgeRepository
from app.db.repositories.learning import JsonLearningRepository
from app.db.repositories.lessons import LessonRepository
from app.db.repositories.mongo_accounts import MongoAccountRepository
from app.db.repositories.mongo_knowledge import MongoKnowledgeRepository
from app.db.repositories.mongo_learning import MongoLearningRepository
from app.db.repositories.plans import PlanRepository
from app.db.repositories.preferences import PreferenceRepository
from app.db.repositories.questions import QuestionRepository
from app.db.schema import check_schema as check_mongo_schema
from app.db.session import database_engine
from app.db.vector_index import check_vector_index
from app.domain.intervention.content import CurriculumPracticeContent
from app.integrations.embedding.client import CompatibleEmbedder
from app.integrations.llm.companion import CompanionModel
from app.integrations.llm.deepseek import DeepSeekClient
from app.services.agents.assessment import AssessmentAgent
from app.services.agents.dispatcher import AgentDispatcher
from app.services.agents.pretest import WritingFeedbackAgent
from app.services.companion import CompanionService
from app.services.companion_context import guard_learning, learner_context
from app.services.companion_errors import CompanionError
from app.services.companion_memory import CompanionMemory, MemoryPolicy
from app.services.retrieval import IngestionService, RetrievalService

logger = logging.getLogger(__name__)


def create_app(
    data_path: Path | None = None, settings: Settings | None = None, *,
    companion_repository=None, companion_content=None, companion_model=None,
) -> FastAPI:
    settings = settings or Settings()
    configure_logging(settings)
    url = settings.database_url.get_secret_value()
    # An explicit file path is the isolated JSON fixture/local compatibility mode.
    backend = "json" if data_path is not None else settings.owl_account_backend
    if backend == "auto":
        backend = "mongodb" if settings.mongodb_uri.get_secret_value() else "json"
    if settings.rag_enabled:
        if settings.rag_backend == "mongodb" and backend != "mongodb":
            raise ValueError("RAG_ENABLED requires MongoDB accounts and MONGODB_URI")
        if settings.rag_backend == "postgres" and not url:
            raise ValueError("RAG_ENABLED with postgres requires DATABASE_URL")
    engine = (
        database_engine(url)
        if settings.rag_enabled and settings.rag_backend == "postgres" else None
    )
    client = mongo_client(settings) if backend == "mongodb" else None
    mongo_db = client[settings.mongodb_database] if client is not None else None

    lifespan = _application_lifespan(backend, mongo_db, engine, client)

    application = FastAPI(title="OwlOwlGo API", version="0.1.0", lifespan=lifespan)
    application.state.settings = settings
    application.state.account_backend = backend
    _configure_retrieval(application, engine, mongo_db)
    _configure_accounts(application, mongo_db, data_path)
    _configure_content(application, mongo_db, client)
    _configure_assistant(
        application, mongo_db, companion_repository, companion_content, companion_model,
    )
    application.include_router(router)

    _configure_http(application)
    _configure_request_logging(application)

    return application


def _configure_accounts(application, mongo_db, data_path):
    settings = application.state.settings
    if mongo_db is not None:
        application.state.accounts = MongoAccountRepository(
            mongo_db, settings.mongodb_timeout_ms / 1000,
        )
    else:
        application.state.accounts = JsonAccountRepository(data_path or settings.owl_account_file)
    if application.state.account_backend == "json":
        seed_demo_account(application)
    application.state.secure_cookies = settings.owl_secure_cookies
    application.state.learning = (
        MongoLearningRepository(mongo_db) if mongo_db is not None else JsonLearningRepository(
            settings.owl_learning_file
            or (data_path or settings.owl_account_file).with_name("learning.json")
        )
    )


def _configure_retrieval(application, engine, mongo_db):
    settings = application.state.settings
    application.state.retrieval = None
    application.state.ingestion = None
    if not settings.rag_enabled:
        return
    knowledge_repository = (
        MongoKnowledgeRepository(mongo_db, settings.rag_vector_index,
                                 settings.rag_embedding_dimensions,
                                 settings.rag_publication_timeout)
        if settings.rag_backend == "mongodb" else PostgresKnowledgeRepository(engine)
    )
    embedder = CompatibleEmbedder(settings)
    application.state.retrieval = RetrievalService(knowledge_repository, embedder)
    application.state.ingestion = IngestionService(knowledge_repository, embedder)


def _configure_content(application, mongo_db, client):
    if mongo_db is not None:
        application.state.mongo_client = client
        content_db = mongo_db
    else:
        content_client, content_db = open_content_db(None)
        ensure_content_indexes(content_db)
        application.state.mongo_client = content_client
    application.state.content_db = content_db
    application.state.preferences = PreferenceRepository(content_db)
    application.state.plans = PlanRepository(content_db)
    application.state.content_imports = ImportRepository(content_db)
    application.state.questions = QuestionRepository(content_db)
    application.state.lessons = LessonRepository(content_db)
    application.state.content_usernames = [
        name.strip() for name in application.state.settings.content_usernames.split(",")
    ]


def _application_lifespan(backend, mongo_db, engine, client):
    @asynccontextmanager
    async def lifespan(app):
        stop = Event()
        worker = None
        try:
            if mongo_db is not None:
                check_mongo_schema(mongo_db)
                settings = app.state.settings
                if settings.rag_enabled and settings.rag_backend == "mongodb":
                    check_vector_index(mongo_db, settings.rag_vector_index,
                                       settings.rag_embedding_dimensions)
            if backend != "json":
                seed_demo_account(app)
            logger.info("application_started")
            if isinstance(app.state.companion.repo, MongoCompanionRepository):
                worker = Thread(target=app.state.companion.memory.run_worker, args=(stop,),
                                name="assistant-summary-worker", daemon=True)
                worker.start()
            yield
        except Exception:
            logger.exception("application_lifespan_failed")
            raise
        finally:
            stop.set()
            if worker is not None:
                # Joining a bounded database operation must not block the event loop.
                from asyncio import to_thread
                await to_thread(worker.join)
            if engine is not None:
                engine.dispose()
            if client is not None:
                client.close()
            logger.info("application_stopped")

    return lifespan


def _configure_assistant(
    application, mongo_db, companion_repository, companion_content, companion_model,
):
    settings = application.state.settings
    model = DeepSeekClient(settings)
    application.state.agents = AgentDispatcher([AssessmentAgent(model)])
    application.state.writing_feedback = WritingFeedbackAgent(model)
    assistant_repository = companion_repository
    if assistant_repository is None:
        assistant_repository = (
            MongoCompanionRepository(mongo_db) if mongo_db is not None
            else UnavailableCompanionRepository()
        )
    application.state.companion = CompanionService(
        assistant_repository,
        companion_content if companion_content is not None else CurriculumPracticeContent(),
        companion_model if companion_model is not None else CompanionModel(settings),
        lambda user_id: guard_learning(application.state.learning, user_id),
        retrieval=application.state.retrieval,
        memory=CompanionMemory(
            assistant_repository,
            lambda user_id, question: learner_context(
                application.state.learning, application.state.preferences, user_id, question,
            ),
            MemoryPolicy(
                recent_rounds=settings.companion_recent_rounds,
                max_input_tokens=settings.companion_context_tokens,
                summary_tokens=settings.companion_summary_tokens,
                retention_days=settings.companion_memory_days,
                worker_seconds=settings.companion_memory_worker_seconds,
            ),
        ),
    )


def _configure_http(application):
    @application.exception_handler(ApiError)
    async def coded_error(_request, exc: ApiError):
        return api_error_response(exc)

    @application.exception_handler(CompanionError)
    async def companion_error(request, exc):
        return JSONResponse(status_code=exc.status,
                            content={"detail": exc.message, "code": exc.code})

    @application.exception_handler(SQLAlchemyError)
    @application.exception_handler(PyMongoError)
    @application.exception_handler(AccountStorageUnavailable)
    async def database_error(request, exc):
        logger.error(
            "database_error method=%s route=%s", request.method, request_route(request),
            exc_info=(type(exc), exc, exc.__traceback__),
        )
        return JSONResponse(status_code=503, content={"detail": "数据库暂不可用，请稍后重试。"})

    @application.exception_handler(RequestValidationError)
    async def validation_error(request, exc):
        if request.url.path.endswith("/preferences"):
            first = exc.errors()[0]
            field = str(first.get("loc", ["goal"])[-1])
            message = str(first.get("msg", "学习设置不合法。"))
            if message.startswith("Value error, "):
                message = message.removeprefix("Value error, ")
            return JSONResponse(
                status_code=422, content={"detail": message, "code": f"invalid_{field}"}
            )
        if request.url.path.startswith("/api/v1/knowledge/"):
            return JSONResponse(status_code=422, content={"detail": "知识库请求格式不正确。"})
        # Never echo submitted password values in validation errors.
        if request.url.path.startswith(("/api/v1/learning/", "/api/v1/content/")):
            return JSONResponse(
                status_code=422, content={"detail": "学习请求格式不正确，请检查题目与答案后重试。"}
            )
        return JSONResponse(
            status_code=422,
            content={
                "detail": (
                    "请检查账号（3–32 位字母、数字或下划线）、"
                    "密码（注册时 8–128 位，登录时不能为空）和昵称（1–40 位）。"
                )
            },
        )


def _configure_request_logging(application):
    @application.middleware("http")
    async def no_auth_cache(request, call_next):
        started = perf_counter()
        try:
            response = await call_next(request)
        except Exception:
            logger.exception(
                "request_failed method=%s route=%s status=500 duration_ms=%.2f",
                request.method, request_route(request), (perf_counter() - started) * 1000,
            )
            raise
        log = logger.error if response.status_code >= 500 else logger.info
        log(
            "request_completed method=%s route=%s status=%s duration_ms=%.2f",
            request.method, request_route(request), response.status_code,
            (perf_counter() - started) * 1000,
        )
        if request.url.path.startswith("/api/v1/"):
            response.headers["Cache-Control"] = "no-store"
        return response


def seed_demo_account(application):
    # Seed once for the local demo; never reset an existing account on restart.
    if application.state.settings.owl_seed_demo_account:
        repo = application.state.accounts
        if repo.find_user("admin") is None:
            try:
                repo.create_user(
                    {
                        "_id": str(uuid4()),
                        "username": "admin",
                        "display_name": "演示账号",
                        "password_hash": hash_password("admin"),
                        "created_at": datetime.now(UTC).isoformat(),
                        "schema_version": 1,
                    }
                )
            except DuplicateUsername:
                pass  # Another worker already created the same default account.


app = create_app()
