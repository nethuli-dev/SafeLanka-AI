from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from app.core.config import get_cors_origins, is_public_deployment, require_public_deployment_settings
from app.core.rate_limit import RateLimitMiddleware, load_rate_limit_settings
from app.api.errors import validation_error_response
from app.api.documents import router as documents_router
from app.api.search import router as search_router
from app.api.ai import router as ai_router
from app.api.ask import router as ask_router


def create_app() -> FastAPI:
    """Build the application from the current environment.

    Settings are validated here, so a misconfiguration stops the server at
    startup. With PUBLIC_DEPLOYMENT=true, the document upload API (no
    authentication yet, roadmap Phase 5H) and the Gemini diagnostic API are not
    registered at all: requests to them get 404 and they are absent from the
    OpenAPI schema.
    """
    public_deployment = is_public_deployment()
    if public_deployment:
        require_public_deployment_settings()
    rate_limits = load_rate_limit_settings(public_deployment)
    cors_origins = get_cors_origins()

    application = FastAPI(
        title="SafeLanka AI API",
        description="Disaster Preparedness and Emergency Knowledge Assistant",
        version="1.0.0"
    )
    application.state.public_deployment = public_deployment
    application.state.rate_limits = rate_limits

    # Validation errors must not repeat the client's question or file.
    application.add_exception_handler(RequestValidationError, validation_error_response)

    # Added first, so CORSMiddleware (added last) wraps it and 429 responses
    # carry CORS headers the browser needs to read them.
    application.add_middleware(RateLimitMiddleware, settings=rate_limits)
    application.add_middleware(
        CORSMiddleware,
        allow_origins=cors_origins,
        # The frontend sends no cookies or HTTP authentication, so credentialed
        # cross-origin requests are not allowed.
        allow_credentials=False,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    if not public_deployment:
        application.include_router(documents_router)
    application.include_router(search_router)
    if not public_deployment:
        application.include_router(ai_router)
    application.include_router(ask_router)

    @application.get("/")
    def home():
        return {
            "message": "Welcome to SafeLanka AI",
            "status": "running"
        }

    @application.get("/health")
    def health_check():
        # Liveness only: the process is running. It checks no dependency
        # (Qdrant, the embedding model or Gemini). A comment, not a docstring,
        # so the OpenAPI schema is unchanged.
        return {
            "status": "healthy",
            "application": "SafeLanka AI"
        }

    return application


app = create_app()
