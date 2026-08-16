from ninja import Query, Router

from apps.reports.schemas import (
    StockMovementsFilter,
    StockMovementsReportOut,
)
from apps.reports.services.stock_movements import (
    generate_stock_movements_report,
)

router = Router(tags=["reports"])


@router.get(
    "/stock-movements",
    response=StockMovementsReportOut,
)
def stock_movements(request, filt: Query[StockMovementsFilter]) -> StockMovementsReportOut:
    return generate_stock_movements_report(filt)
