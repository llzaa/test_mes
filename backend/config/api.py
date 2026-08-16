from functools import partial

from django.core.exceptions import ValidationError as DjangoValidationError
from ninja import NinjaAPI
from ninja.security import django_auth

from apps.bom.api import router as bom_router
from apps.bom.api_import import router as bom_import_router
from apps.catalog.api import router as catalog_router
from apps.common.exception_handlers import handle_django_validation_error
from apps.core.api import router as core_router
from apps.deficits.api import router as deficits_router
from apps.inventory.api import router as inventory_router
from apps.reports.api import router as reports_router
from apps.warehouse.api import router as warehouse_router
from apps.workorders.api import router as workorders_router

api = NinjaAPI(
    title="API виробничої системи",
    version="0.1.0",
    docs_url="/docs",
    openapi_url="/openapi.json",
    auth=django_auth,
)
# Bind api as first arg — Ninja calls handler(request, exc); partial fills in api.
api.add_exception_handler(DjangoValidationError, partial(handle_django_validation_error, api))
# Auth and health endpoints are public — override auth per-endpoint with auth=None
api.add_router("", core_router)
api.add_router("", bom_router)
api.add_router("", bom_import_router)
api.add_router("/catalog", catalog_router)
api.add_router("", inventory_router)
api.add_router("", deficits_router)
api.add_router("", workorders_router)
api.add_router("", warehouse_router)
api.add_router("/reports", reports_router)
